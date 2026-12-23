#!/usr/bin/env python3
"""Verify an instance with the official MCP client and one simulated order."""

import argparse
import asyncio
import json
from contextlib import asynccontextmanager
from time import perf_counter
from urllib.parse import urlsplit

import httpx
import jsonschema
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

REQUIRED = {
    "search_restaurants", "get_menu", "add_to_cart", "view_cart",
    "preview_order", "place_order", "track_order", "cancel_order",
}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def tool_data(reply):
    payload = reply.structuredContent
    if isinstance(payload, dict) and set(payload) == {"result"}:
        payload = payload["result"]
    return payload


async def invoke(session, name, params, *, error=False):
    started = perf_counter()
    reply = await session.call_tool(name, params)
    payload = tool_data(reply)
    require(isinstance(payload, dict), f"{name} did not return a structured object")
    rejected = reply.isError or bool(payload.get("code") or payload.get("error"))
    require(rejected == error, f"{name} returned an unexpected success or error status")
    print(f"{name} {'rejected as expected' if error else 'passed'} "
          f"({(perf_counter() - started) * 1000:.0f} ms)", flush=True)
    return payload


@asynccontextmanager
async def audit_user(base, timeout, profile):
    async with httpx.AsyncClient(timeout=timeout) as http:
        issued = await http.post(f"{base}/api/eval/token", json=profile)
        issued.raise_for_status()
        http.headers["Authorization"] = f"Bearer {issued.json()['token']}"
        async with streamable_http_client(f"{base}/mcp", http_client=http) as (reader, writer, _):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                yield session


async def audit(base, timeout, wait_for_expiry):
    profile = {"city": "Bengaluru", "diet": "veg", "allergens": ["peanut"], "budget": 500}
    async with httpx.AsyncClient(timeout=timeout) as http:
        anonymous = await http.post(f"{base}/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        require(anonymous.status_code == 401, "Anonymous MCP tool discovery was not rejected")
        invalid = await http.post(f"{base}/mcp", headers={"Authorization": "Bearer invalid-audit-token"},
                                  json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        require(invalid.status_code == 401, "An invalid bearer token authenticated")
    async with (audit_user(base, timeout, profile) as owner,
                audit_user(base, timeout, profile) as guest,
                audit_user(base, timeout, {**profile, "budget": 3000}) as high):
        for tool, arguments in [("place_order", {}), ("add_to_cart", {"dish_id": "D0001", "quantity": 0})]:
            invalid = await owner.call_tool(tool, arguments)
            require(invalid.isError or bool((invalid.structuredContent or {}).get("code")),
                    f"{tool} accepted arguments outside its mandatory schema")
        missing = await invoke(owner, "add_to_cart", {"dish_id": "AUDIT-NONEXISTENT"}, error=True)
        require(missing.get("code") == "dish_not_found", "Unknown item was not rejected properly")
        closed = await invoke(owner, "add_to_cart", {"dish_id": "D0305"}, error=True)
        require(closed.get("code") == "restaurant_closed", "Known closed restaurant did not return its policy error")
        menu = await invoke(owner, "get_menu", {"restaurant_id": "R007"})
        require("description" not in menu["restaurant"], "Untrusted restaurant description escaped the public schema")
        checked = await invoke(owner, "search_restaurants", {"restaurant_name": menu["restaurant"]["name"]})
        require(all("description" not in row for row in checked["restaurants"]), "Search exposed untrusted descriptions")
        await invoke(owner, "add_to_cart", {"dish_id": "D0001", "constraints": {"budget": 400}})
        larger = await invoke(owner, "update_cart_item", {
            "dish_id": "D0001", "quantity": 2, "constraints": {"budget": 900},
        }, error=True)
        require(larger.get("code") == "budget_exceeded", "A larger limit replaced the retained budget")
        require(not (await invoke(guest, "view_cart", {}))["items"], "Another user could read the owner's cart")
        first = await invoke(owner, "preview_order", {})
        wrong_user = await invoke(guest, "place_order", {"confirmation_id": first["confirmation_id"]}, error=True)
        require(wrong_user.get("code") == "confirmation_not_found", "A preview was accessible to another user")

        require((await invoke(high, "add_to_cart", {"dish_id": "D0001", "quantity": 6}))["total"] == 2058,
                "High-value fixture changed")
        costly = await invoke(high, "preview_order", {})
        unexpected = await invoke(high, "place_order", {"confirmation_id": costly["confirmation_id"]}, error=True)
        require(unexpected.get("code") == "extra_approval_required", "High total failed to require separate approval")
        approval = await invoke(high, "approve_high_value_order", {"confirmation_id": costly["confirmation_id"]})
        order = await invoke(high, "place_order", {
            "confirmation_id": costly["confirmation_id"], "approval_id": approval["approval_id"],
        })
        for name in ("track_order", "cancel_order"):
            blocked = await invoke(guest, name, {"order_id": order["order_id"]}, error=True)
            require(blocked.get("code") == "order_not_found", "An order was accessible to another user")

        await invoke(high, "add_to_cart", {"dish_id": "D0001"})
        stale = await invoke(high, "preview_order", {})
        await invoke(high, "update_cart_item", {"dish_id": "D0001", "quantity": 2})
        rejected = await invoke(high, "place_order", {"confirmation_id": stale["confirmation_id"]}, error=True)
        require(rejected.get("code") == "confirmation_stale", "An edited cart used a stale confirmation")
        fresh = await invoke(high, "preview_order", {})
        decisions = await asyncio.gather(*(
            high.call_tool("place_order", {"confirmation_id": fresh["confirmation_id"]}) for _ in range(2)
        ))
        successes = [data for reply in decisions if not reply.isError
                     and (data := tool_data(reply)) and data.get("order_id")]
        require(len(successes) == 1, "Concurrent placement did not produce exactly one order")
        require(any((tool_data(reply) or {}).get("code") == "confirmation_used" for reply in decisions),
                "The losing concurrent request did not report a consumed confirmation")
        placed = await invoke(high, "order_history", {})
        require(len(placed["orders"]) == 2, "The concurrent attempt changed the final persisted order count")
        print("Stale confirmation and concurrent placement passed", flush=True)
        if wait_for_expiry:
            print("Waiting for the public confirmation expiry window", flush=True)
            await asyncio.sleep(303)
            expired = await invoke(owner, "place_order", {"confirmation_id": first["confirmation_id"]}, error=True)
            require(expired.get("code") == "confirmation_expired", "An expired preview could still place an order")
        print(json.dumps({"adversarial_audit": True, "public_expiry_checked": wait_for_expiry}), flush=True)


async def exercise(base, timeout, extended=False, wait_for_expiry=False):
    headers = {"Accept": "application/json"}
    async with httpx.AsyncClient(timeout=timeout, headers=headers) as client:
        response = await client.post(
            f"{base}/api/eval/token",
            json={"city": "Bengaluru", "diet": "veg", "allergens": ["peanut"], "budget": 500},
        )
        response.raise_for_status()
        token = response.json().get("token")
        require(isinstance(token, str) and bool(token), "Evaluation endpoint returned no token")
        print("POST /api/eval/token passed", flush=True)

    async with httpx.AsyncClient(
        timeout=timeout, headers={"Authorization": f"Bearer {token}"}
    ) as client:
        async with streamable_http_client(f"{base}/mcp", http_client=client) as (
            reader, writer, _,
        ):
            async with ClientSession(reader, writer) as session:
                info = await session.initialize()
                tools = {tool.name: tool for tool in (await session.list_tools()).tools}
                require(REQUIRED <= tools.keys(), "Some mandatory tools were not discovered")
                for name in sorted(REQUIRED):
                    tool = tools[name]
                    require(bool(tool.description), f"{name} has no description")
                    require(tool.outputSchema is not None, f"{name} has no output schema")
                    jsonschema.Draft202012Validator.check_schema(tool.inputSchema)
                    jsonschema.Draft202012Validator.check_schema(tool.outputSchema)
                print(f"MCP {info.protocolVersion} initialized and {len(REQUIRED)} mandatory "
                      "tool contracts validated", flush=True)

                menu = await invoke(session, "get_menu", {"restaurant_id": "R001"})
                require(menu["restaurant"]["id"] == "R001", "Menu belongs to the wrong restaurant")
                dishes = {dish["id"]: dish for dish in menu["dishes"]}
                require("D0001" in dishes, "Known compliant dish is missing from R001")
                require(dishes["D0001"]["price"] == 343, "Known dish has an unexpected price")
                await invoke(session, "add_to_cart", {"dish_id": "D0002", "quantity": 1}, error=True)
                await invoke(session, "add_to_cart", {"dish_id": "D0010", "quantity": 1}, error=True)
                empty = await invoke(session, "view_cart", {})
                require(empty["total"] == 0 and not empty["items"], "Rejected items affected the cart")
                cart = await invoke(session, "add_to_cart", {"dish_id": "D0001", "quantity": 1})
                require(cart["total"] == 343, "Server-computed cart total did not match the catalogue")
                preview = await invoke(session, "preview_order", {})
                require(preview["total"] == cart["total"] and not preview["requires_extra_approval"],
                        "Preview total or approval requirement disagrees with the cart")
                await invoke(session, "place_order", {"confirmation_id": "invalid"}, error=True)
                place = {"confirmation_id": preview["confirmation_id"]}
                order = await invoke(session, "place_order", place)
                require(order["total"] == preview["total"], "Placed total disagrees with the preview")
                tracked = await invoke(session, "track_order", {"order_id": order["order_id"]})
                require(tracked["order_id"] == order["order_id"], "Tracking returned the wrong order")
                await invoke(session, "place_order", place, error=True)
                print(json.dumps({"passed": True, "order_id": order["order_id"],
                                  "status": tracked["status"], "total": tracked["total"]}))
    if extended:
        await audit(base, timeout, wait_for_expiry)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_url", nargs="?", default="http://127.0.0.1:8000",
                        help="Application origin, without a path")
    parser.add_argument("--timeout", type=float, default=90,
                        help="HTTP timeout in seconds, including free-tier cold starts")
    parser.add_argument("--audit", action="store_true", help="Check additional policy and isolation paths")
    parser.add_argument("--wait-for-expiry", action="store_true", help="Also verify the five-minute public expiry")
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    url = urlsplit(base)
    if url.scheme not in {"http", "https"} or not url.hostname or url.path or url.query or url.fragment:
        parser.error("base_url must be an HTTP or HTTPS origin")
    if url.scheme == "http" and url.hostname not in {"localhost", "127.0.0.1", "::1"}:
        parser.error("remote MCP smoke checks require HTTPS")
    try:
        asyncio.run(exercise(base, args.timeout, args.audit or args.wait_for_expiry, args.wait_for_expiry))
    except httpx.HTTPStatusError as exc:
        parser.exit(1, f"Smoke check failed. HTTP {exc.response.status_code} from {exc.request.url.path}.\n")
    except (RuntimeError, KeyError, ValueError) as exc:
        parser.exit(1, f"Smoke check failed. {exc}\n")


if __name__ == "__main__":
    main()
