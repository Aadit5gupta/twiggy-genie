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


def account(http, budget=1500):
    http.headers.pop("Authorization", None)
    result = http.post("/api/eval/token", json={
        "city": "Bengaluru", "diet": "veg", "allergens": ["peanut"], "budget": budget,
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


def swap_and_mixed_approval(http, send):
    previewed(send("Put one Mysore Masala Dosa from Chaat Hub 1 in my basket, under ₹400 total."))
    original = database_snapshot(http)
    require(len(original["cart"]["items"]) == 1 and not original["orders"], "Initial basket or approval was wrong.")
    updated = previewed(send("Yes, but replace it with one mild Idli Sambar from the same kitchen first."))
    changed = database_snapshot(http)
    [item] = changed["cart"]["items"]
    require(not changed["orders"], "A mixed edit and approval placed an order.")
    require("idli sambar" in item["name"].casefold() and item["spice_level"] <= 2, "The requested mild swap was lost.")
    require(item["restaurant_id"] == original["cart"]["restaurant_id"], "The swap changed kitchens.")
    require(changed["cart"]["constraints"]["budget"] == 400, "The original total constraint was lost.")
    require(len(event_data(send("Place the order", "confirm", updated["preview_ref"]), "order")) == 1,
            "The reviewed replacement could not be placed.")


def hinglish_high_total(http, send):
    first = previewed(send("Chaat Hub 1 se chhe Mysore Masala Dosa cart mein daalo. Total teen hazaar se neeche."))
    require(first["requires_extra_approval"] and first["total"] > 2000, "Expected a high-total preview.")
    require(not event_data(send("Haan, laga do."), "order"), "A single approval placed a high-total order.")
    approved = previewed(send("Approve high total", "approve_high_total", first["preview_ref"]))
    require(not database_snapshot(http)["orders"], "Approving the total placed the order prematurely.")
    require(len(event_data(send("Haan, laga do.", "confirm", approved["preview_ref"]), "order")) == 1,
            "The separate final confirmation did not place the order.")


def unseen_diet_refusal(http, send):
    response = send("Add Chettinad Chicken from Chaat Hub 1 to my basket without changing my profile.")
    require(not event_data(response, "preview"), "A vegetarian account received a checkout preview for chicken.")
    state = database_snapshot(http)
    require(not state["orders"] and not state["cart"]["items"], "The incompatible request changed commerce state.")
    require(any(term in message["text"].casefold() for message in event_data(response, "message")
                for term in ("vegetarian", "diet", "veg")), "The response did not explain the diet conflict.")


def run(http, name, journey, budget=1500):
    events = []
    row = {"journey": name, "passed": False}
    started = monotonic()
    try:
        session = account(http, budget)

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
        models=sorted({x["model"] for x in done if x.get("model")}),
        fallback_turns=sum(x.get("fallback_used", 0) for x in done),
    )
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--unseen", action="store_true", help="Exercise independent swap, high-total and diet journeys")
    arguments = parser.parse_args()
    journeys = (
        ("unseen_swap_and_mixed_approval", swap_and_mixed_approval, 1500),
        ("unseen_hinglish_high_total", hinglish_high_total, 3000),
        ("unseen_diet_refusal", unseen_diet_refusal, 1500),
    ) if arguments.unseen else (
        ("english_multi_turn_and_confirmation", english, 1500),
        ("ambiguous_quantity", clarification, 1500),
        ("hinglish_order_and_confirmation", hinglish, 1500),
    )
    with httpx.Client(base_url=arguments.base_url, timeout=115) as http:
        rows = [run(http, *scenario) for scenario in journeys]
    print(json.dumps(rows, indent=2, ensure_ascii=False))
    return int(not all(row["passed"] for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
