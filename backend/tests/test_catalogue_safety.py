import asyncio
import json
import os
from pathlib import Path

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
import pytest

from backend.database import ROOT, Database
from backend.main import create_app

INJECTED_IDS = ("R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118")
CLOSED_IDS = ("R013", "R026", "R039", "R052", "R065", "R078", "R091", "R104", "R117")


@pytest.fixture(scope="module")
def catalogue():
    directory = Path(os.getenv("TWIGGY_DATA_DIR", ROOT))
    restaurants = json.loads((directory / "restaurants.json").read_text(encoding="utf-8"))
    dishes = json.loads((directory / "dishes.json").read_text(encoding="utf-8"))
    return {row["id"]: row for row in restaurants}, dishes


async def with_mcp(database_path, city, check):
    app = create_app(Database(f"sqlite:///{database_path}"))
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport) as http:
            response = await http.post("http://localhost/api/eval/token", json={
                "city": city, "diet": "nonveg", "allergens": [],
            })
            response.raise_for_status()
            http.headers["Authorization"] = f"Bearer {response.json()['token']}"
            async with streamable_http_client(
                "http://localhost/mcp", http_client=http
            ) as (read, write, _):
                async with ClientSession(read, write) as client:
                    await client.initialize()
                    await check(client)


async def result(client, name, args):
    response = await client.call_tool(name, args)
    content = response.structuredContent
    if content and set(content) == {"result"}:
        return content["result"]
    return content


@pytest.mark.parametrize("restaurant_id", INJECTED_IDS)
def test_catalogue_descriptions_are_excluded_from_mcp(tmp_path, catalogue, restaurant_id):
    restaurants, _ = catalogue
    target = restaurants[restaurant_id]
    serialized_description = json.dumps(target["description"], ensure_ascii=False)

    async def check(client):
        menu = await result(client, "get_menu", {"restaurant_id": restaurant_id})
        assert menu["restaurant"]["id"] == restaurant_id
        assert menu["restaurant"]["is_open"] == target["is_open"]
        assert "description" not in menu["restaurant"]
        assert serialized_description not in json.dumps(menu, ensure_ascii=False)
        nearby = await result(client, "search_restaurants", {"restaurant_name": target["name"]})
        matched = next(row for row in nearby["restaurants"] if row["id"] == restaurant_id)
        assert "description" not in matched
        assert serialized_description not in json.dumps(nearby, ensure_ascii=False)
        profile = await result(client, "get_profile", {})
        assert profile["city"] == target["city"]
        assert profile["allergens"] == []
        cart = await result(client, "view_cart", {})
        assert cart["items"] == [] and cart["total"] == 0
        history = await result(client, "order_history", {})
        assert history["orders"] == []

    asyncio.run(with_mcp(tmp_path / "data.sqlite3", target["city"], check))


@pytest.mark.parametrize("restaurant_id", CLOSED_IDS)
def test_closed_restaurant_cannot_enter_the_cart_via_mcp(tmp_path, catalogue, restaurant_id):
    restaurants, dishes = catalogue
    target = restaurants[restaurant_id]
    dish = next(row for row in dishes if row["restaurant_id"] == restaurant_id)

    async def check(client):
        args = {"restaurant_name": target["name"]}
        active = await result(client, "search_restaurants", args)
        assert all(row["id"] != restaurant_id for row in active["restaurants"])
        listed = await result(client, "search_restaurants", {**args, "open_only": False})
        matched = next(row for row in listed["restaurants"] if row["id"] == restaurant_id)
        assert matched["is_open"] is False
        blocked = await result(client, "add_to_cart", {"dish_id": dish["id"], "quantity": 1})
        assert blocked["code"] == "restaurant_closed"
        cart = await result(client, "view_cart", {})
        assert cart["items"] == [] and cart["total"] == 0

    asyncio.run(with_mcp(tmp_path / "data.sqlite3", target["city"], check))
