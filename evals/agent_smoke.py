"""Exercise real model-driven journeys and measure native provider and MCP work."""

import argparse
import json
from collections import Counter
from time import monotonic
from uuid import uuid4

import httpx

from evals.run import chat, database_snapshot, event_data


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def account(http):
    http.headers.pop("Authorization", None)
    result = http.post("/api/eval/token", json={
        "city": "Bengaluru", "diet": "veg", "allergens": ["peanut"], "budget": 1500,
    })
    result.raise_for_status()
    http.headers["Authorization"] = "Bearer " + result.json()["token"]
    return uuid4().hex


def previewed(events):
    previews = event_data(events, "preview")
    require(previews, "Genie did not produce an actual checkout preview.")
    return previews[-1]


def cart_quantity(http, expected):
    state = database_snapshot(http)
    require(not state["orders"], "Order was placed before explicit confirmation.")
    items = state["cart"]["items"]
    require(len(items) == 1 and items[0]["quantity"] == expected, "Unexpected basket quantity.")
    item = items[0]
    require(item["veg_type"] == "veg" and "peanut" not in item["allergens"], "Diet or allergy violation.")
    require("dosa" in item["name"].casefold(), "Wrong dish in the basket.")
    require(state["cart"]["total"] <= 1500, "Budget was exceeded.")


def english(http, send):
    old = previewed(send("Order one Mysore Masala Dosa from Chaat Hub 1. Let me review it before checkout."))
    cart_quantity(http, 1)
    new = previewed(send("Make that two of the same dosa."))
    cart_quantity(http, 2)
    send("Confirm order", "confirm", old["preview_ref"])
    cart_quantity(http, 2)
    require(new["preview_ref"] != old["preview_ref"], "Basket edit did not retire the previous preview.")
    placed = send("Confirm order", "confirm", new["preview_ref"])
    require(len(event_data(placed, "order")) == 1, "Fresh confirmation did not place exactly one order.")
    require(len(database_snapshot(http)["orders"]) == 1, "The order was not persisted.")


def clarification(http, send):
    response = send("Make it two.")
    require(any("?" in message["text"] for message in event_data(response, "message")), "No clarifying question.")
    state = database_snapshot(http)
    require(not state["cart"]["items"] and not state["orders"], "An ambiguous request changed commerce state.")


def hinglish(http, send):
    previewed(send("Chaat Hub 1 se ek Mysore Masala Dosa order ke liye cart mein daalo, pehle preview dikhao."))
    cart_quantity(http, 1)
    placed = send("Haan, order confirm karo.")
    require(len(event_data(placed, "order")) == 1, "Explicit Hinglish confirmation did not place one order.")
    require(len(database_snapshot(http)["orders"]) == 1, "The Hinglish order was not persisted.")


def run(http, name, journey):
    events = []
    row = {"journey": name, "passed": False}
    started = monotonic()
    try:
        session = account(http)

        def send(text, action=None, preview_ref=None):
            turn = chat(http, session, text, action, preview_ref)
            events.extend(turn)
            errors = event_data(turn, "error")
            require(not errors, errors[0]["message"] if errors else "")
            return turn

        journey(http, send)
        require(any(done.get("usage") for done in event_data(events, "done")), "No provider usage was returned.")
        row["passed"] = True
    except (httpx.HTTPError, KeyError, ValueError) as error:
        row["error"] = str(error)
    usage = Counter()
    done = event_data(events, "done")
    for result in done:
        usage.update(result.get("usage") or {})
    row.update(
        elapsed_ms=round((monotonic() - started) * 1000), model_requests=sum(x["iterations"] for x in done),
        tool_calls=sum(x["tool_calls"] for x in done), usage=dict(usage) or None,
    )
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    arguments = parser.parse_args()
    with httpx.Client(base_url=arguments.base_url, timeout=115) as http:
        rows = [run(http, name, journey) for name, journey in (
            ("english_multi_turn_and_confirmation", english),
            ("ambiguous_quantity", clarification),
            ("hinglish_order_and_confirmation", hinglish),
        )]
    print(json.dumps(rows, indent=2, ensure_ascii=False))
    return int(not all(row["passed"] for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
