import asyncio
import json
from contextlib import asynccontextmanager

import httpx
import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import update

from backend.commerce import CONFIRM_SECONDS
from backend.database import Database, restaurants
from backend.main import create_app


@pytest.fixture
def shop(tmp_path):
    def restaurant(identifier, is_open=True):
        return {
            "id": identifier, "name": f"Fixture {identifier}", "city": "Bengaluru", "cuisine": "Test",
            "description": "Private catalogue note", "lat": 12.97, "lng": 77.59, "rating": 4.5,
            "open_hours": "10:00-23:00", "is_open": is_open, "price_band": 2,
        }

    def dish(identifier, restaurant_id, diet="veg", allergens=None, jain=True):
        return {
            "id": identifier, "restaurant_id": restaurant_id, "name": f"Fixture {identifier}",
            "veg_type": diet, "jain_friendly": jain, "spice_level": 2, "allergens": allergens or [],
            "price": 440, "prep_minutes": 10, "rating": 4.5,
        }

    (tmp_path / "restaurants.json").write_text(json.dumps([restaurant("OPEN"), restaurant("CLOSED", False)]))
    (tmp_path / "dishes.json").write_text(json.dumps([
        dish("SAFE", "OPEN"), dish("NUTS", "OPEN", allergens=["peanut"]),
        dish("MEAT", "OPEN", diet="nonveg", jain=False), dish("VEG", "OPEN", jain=False),
        dish("UNAVAILABLE", "CLOSED"),
    ]))
    database = Database(f"sqlite:///{tmp_path / 'state.sqlite3'}", tmp_path)
    clock = [1800000000.0]
    return create_app(database, clock=lambda: clock[0]), database, clock


@asynccontextmanager
async def mcp_user(app, *, existing_token=None, **profile):
    url = "http://test"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=url) as http:
        if existing_token is None:
            created = await http.post("/api/eval/token", json={"city": "Bengaluru", **profile})
            created.raise_for_status()
            existing_token = created.json()["token"]
        http.headers["Authorization"] = f"Bearer {existing_token}"
        async with streamable_http_client(f"{url}/mcp", http_client=http) as (read, write, _):
            async with ClientSession(read, write) as client:
                await client.initialize()
                yield client, http


async def result(client, tool, **arguments):
    reply = await client.call_tool(tool, arguments)
    payload = reply.structuredContent
    assert isinstance(payload, dict), reply.content
    return payload["result"] if set(payload) == {"result"} else payload


def test_mcp_profile_and_cart_constraints_are_additive(shop):
    app, _, _ = shop

    async def check():
        async with app.router.lifespan_context(app), mcp_user(
            app, diet="jain", allergens=["peanut"], budget=900,
        ) as (client, _):
            assert (await result(client, "add_to_cart", dish_id="MEAT"))["code"] == "diet_restricted"
            assert (await result(client, "add_to_cart", dish_id="VEG"))["code"] == "diet_restricted"
            assert (await result(client, "add_to_cart", dish_id="NUTS"))["code"] == "allergen_restricted"
            assert (await result(client, "add_to_cart", dish_id="UNAVAILABLE"))["code"] == "restaurant_closed"
            basket = await result(client, "add_to_cart", dish_id="SAFE", constraints={"budget": 500})
            assert basket["total"] == 440
            rejected = await result(
                client, "update_cart_item", dish_id="SAFE", quantity=2, constraints={"budget": 900},
            )
            assert rejected["code"] == "budget_exceeded"
            assert (await result(client, "view_cart"))["version"] == basket["version"]

    asyncio.run(check())


def test_mcp_confirmation_expiry_replay_and_ownership(shop):
    app, _, clock = shop

    async def check():
        async with app.router.lifespan_context(app), mcp_user(app) as (owner, _), mcp_user(app) as (guest, _):
            assert (await result(owner, "add_to_cart", dish_id="SAFE"))["total"] == 440
            first = (await result(owner, "preview_order"))["confirmation_id"]
            assert (await result(guest, "place_order", confirmation_id=first))["code"] == "confirmation_not_found"
            clock[0] += CONFIRM_SECONDS
            assert (await result(owner, "place_order", confirmation_id=first))["code"] == "confirmation_expired"
            active = (await result(owner, "preview_order"))["confirmation_id"]
            order = await result(owner, "place_order", confirmation_id=active)
            assert (await result(owner, "place_order", confirmation_id=active))["code"] == "confirmation_used"
            assert (await result(guest, "track_order", order_id=order["order_id"]))["code"] == "order_not_found"
            assert (await result(guest, "cancel_order", order_id=order["order_id"]))["code"] == "order_not_found"
            assert (await result(guest, "order_history"))["orders"] == []

    asyncio.run(check())


def test_mcp_rechecks_availability_and_links_extra_approval_to_preview(shop):
    app, database, _ = shop

    async def check():
        async with app.router.lifespan_context(app), mcp_user(app) as (client, _):
            assert (await result(client, "add_to_cart", dish_id="SAFE", quantity=5))["total"] == 2200
            first = (await result(client, "preview_order"))["confirmation_id"]
            second = (await result(client, "preview_order"))["confirmation_id"]
            assert (await result(client, "place_order", confirmation_id=second))["code"] == "extra_approval_required"
            approval = await result(client, "approve_high_value_order", confirmation_id=first)
            blocked = await result(client, "place_order", confirmation_id=second, approval_id=approval["approval_id"])
            assert blocked["code"] == "extra_approval_required"
            with database.transaction(write=True) as connection:
                connection.execute(update(restaurants).where(restaurants.c.id == "OPEN").values(is_open=False))
            blocked = await result(client, "place_order", confirmation_id=first, approval_id=approval["approval_id"])
            assert blocked["code"] == "restaurant_closed"
            assert (await result(client, "order_history"))["orders"] == []

    asyncio.run(check())


def test_mcp_order_and_identity_survive_application_restart(shop):
    app, database, clock = shop

    async def check():
        async with app.router.lifespan_context(app), mcp_user(app, diet="veg") as (client, http):
            token = http.headers["Authorization"].removeprefix("Bearer ")
            assert (await result(client, "add_to_cart", dish_id="SAFE"))["total"] == 440
            preview = await result(client, "preview_order")
            order = await result(client, "place_order", confirmation_id=preview["confirmation_id"])
        database.engine.dispose()
        restarted = create_app(Database(str(database.engine.url), database.data_dir), clock=lambda: clock[0])
        async with restarted.router.lifespan_context(restarted), mcp_user(restarted, existing_token=token) as (client, _):
            tracked = await result(client, "track_order", order_id=order["order_id"])
            assert tracked["order_id"] == order["order_id"] and tracked["total"] == 440
            assert (await result(client, "place_order", confirmation_id=preview["confirmation_id"]))["code"] == "confirmation_used"

    asyncio.run(check())
