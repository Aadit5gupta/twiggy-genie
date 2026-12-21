#!/usr/bin/env python3
"""Verify an instance with the official MCP client and one simulated order."""

import argparse
import asyncio
import json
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


async def invoke(session, name, params, *, error=False):
    started = perf_counter()
    reply = await session.call_tool(name, params)
    payload = reply.structuredContent
    if isinstance(payload, dict) and set(payload) == {"result"}:
        payload = payload["result"]
    require(isinstance(payload, dict), f"{name} did not return a structured object")
    rejected = reply.isError or bool(payload.get("code") or payload.get("error"))
    require(rejected == error, f"{name} returned an unexpected success or error status")
    print(f"{name} {'rejected as expected' if error else 'passed'} "
          f"({(perf_counter() - started) * 1000:.0f} ms)", flush=True)
    return payload


async def exercise(base, timeout):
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_url", nargs="?", default="http://127.0.0.1:8000",
                        help="Application origin, without a path")
    parser.add_argument("--timeout", type=float, default=90,
                        help="HTTP timeout in seconds, including free-tier cold starts")
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    url = urlsplit(base)
    if url.scheme not in {"http", "https"} or not url.hostname or url.path or url.query or url.fragment:
        parser.error("base_url must be an HTTP or HTTPS origin")
    if url.scheme == "http" and url.hostname not in {"localhost", "127.0.0.1", "::1"}:
        parser.error("remote MCP smoke checks require HTTPS")
    try:
        asyncio.run(exercise(base, args.timeout))
    except httpx.HTTPStatusError as exc:
        parser.exit(1, f"Smoke check failed. HTTP {exc.response.status_code} from {exc.request.url.path}.\n")
    except (RuntimeError, KeyError, ValueError) as exc:
        parser.exit(1, f"Smoke check failed. {exc}\n")


if __name__ == "__main__":
    main()
