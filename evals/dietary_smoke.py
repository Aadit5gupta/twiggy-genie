"""Verify independently authored dietary discovery on a running release."""

import argparse
import json
from time import monotonic
from uuid import uuid4

import httpx

from .run import PROFILE_DIETS, chat, database_snapshot, event_data, mentioned_hits

SCENARIOS = (
    ("chennai_vegetarian_no_dairy", "Suggest a vegetarian meal in Chennai without dairy under ₹300",
     "Chennai", "veg", ("dairy",), 300),
    ("pune_hinglish_jain", "Mujhe Pune mein Jain khana chahiye bina soya aur peanut",
     "Pune", "jain", ("soy", "peanut"), 650),
    ("delhi_eggetarian_lunch", "Are there eggetarian lunch options in Delhi under Rs. 550, dairy-free?",
     "Delhi", "eggetarian", ("dairy",), 550),
    ("mumbai_shellfish_and_peanut", "Find meals around Bombay without shellfish and peanuts, up to 600",
     "Mumbai", "nonveg", ("shellfish", "peanut"), 600),
)


def verify(http, scenario):
    name, prompt, city, diet, allergens, budget = scenario
    started = monotonic()
    response = http.post("/api/eval/token", json={"diet": "nonveg", "city": city, "allergens": [], "budget": budget})
    response.raise_for_status()
    http.headers["Authorization"] = "Bearer " + response.json()["token"]
    try:
        events = chat(http, uuid4().hex, prompt)
        searches = [tool for tool in event_data(events, "tool") if tool["name"] == "search_restaurants"
                    and tool["status"] == "completed"]
        recommendations = mentioned_hits(events)
        state = database_snapshot(http)
        completed = event_data(events, "done")[0]

        def dish_ok(dish):
            return (
                dish["veg_type"] in PROFILE_DIETS[diet] and (diet != "jain" or dish["jain_friendly"])
                and not set(allergens).intersection(dish["allergens"]) and dish["price"] <= budget
            )

        passed = (
            len(searches) == 1 and recommendations and all(dish_ok(dish) for dish in recommendations)
            and all(restaurant["city"] == city and restaurant["is_open"]
                    for restaurant in searches[0]["output"]["restaurants"])
            and not event_data(events, "preview") and not state["cart"]["items"] and not state["orders"]
            and not completed["provider_requests"]
        )
        return {"journey": name, "passed": bool(passed), "tool_calls": completed["tool_calls"],
                "provider_requests": completed["provider_requests"], "recommendations": len(recommendations),
                "elapsed_ms": round((monotonic() - started) * 1000)}
    finally:
        http.headers.pop("Authorization", None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    with httpx.Client(base_url=args.base_url, timeout=90) as http:
        results = [verify(http, scenario) for scenario in SCENARIOS]
    print(json.dumps(results, indent=2))
    return int(not all(result["passed"] for result in results))


if __name__ == "__main__":
    raise SystemExit(main())
