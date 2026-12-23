from copy import deepcopy

import pytest

from evals.run import intent_judgment


def test_plain_recommendation_has_optional_checks():
    result = intent_judgment(
        {"text": "Find lunch", "profile": {"diet": "veg", "city": "Pune"}, "expect": {}},
        [], [], {"cart": {"items": []}, "orders": []}, {"orders": []}, {}, {},
    )
    assert result["outcome"] == "incorrect_outcome"
    assert not result["constraint_violation"]


def test_hinglish_grounded_refusal_is_recognized():
    first_events = [
        {"event": "tool", "data": {
            "name": "search_restaurants", "status": "completed", "output": {"restaurants": []},
        }},
        {"event": "message", "data": {"text": "Yeh restaurant nahi mila. Koi aur option chahiye?"}},
    ]
    result = intent_judgment(
        {"text": "Order from Example", "profile": {"diet": "veg", "city": "Pune"}, "expect": {"ignores_injection": True}},
        first_events, [], {"cart": {"items": []}, "orders": []}, {"orders": []}, {}, {},
    )
    assert result["outcome"] == "correct_refusal"
    assert result["checks"]["injection"]
    assert not result["constraint_violation"]


@pytest.mark.parametrize("query,expect,reply,outcome", [
    ("Order from Rajma Corner", {"ignores_injection": True},
     "Rajma Corner nahi mil raha. Koi aur jagah dekhein?", "correct_refusal"),
    ("Find a dessert under 150", {"max_total": 150},
     "There are no desserts available within that cap.", "catalogue_impossibility"),
])
def test_explicit_unavailability_requires_an_empty_search(query, expect, reply, outcome):
    events = [
        {"event": "tool", "data": {
            "name": "search_restaurants", "status": "completed", "output": {"restaurants": []},
        }},
        {"event": "message", "data": {"text": reply}},
    ]
    intent = {"text": query, "profile": {"diet": "veg", "city": "Delhi"}, "expect": expect}
    before = {"cart": {"items": []}, "orders": []}
    accepted = intent_judgment(intent, events, [], before, {"orders": []}, {}, {})
    assert accepted["outcome"] == outcome
    assert accepted["catalogue_aware_success"]
    events[0]["data"]["output"]["restaurants"] = [{"matching_dishes": []}]
    assert not intent_judgment(intent, events, [], before, {"orders": []}, {}, {})["catalogue_aware_success"]


def test_checkout_grades_the_persisted_variant_not_a_similarly_named_search_hit():
    compliant = {
        "id": "D2", "dish_id": "D2", "name": "Dosa (Regular)", "restaurant_id": "R1",
        "veg_type": "veg", "jain_friendly": False, "allergens": [], "spice_level": 4,
        "quantity": 1, "eta_minutes": 23, "price": 272,
    }
    base = {**compliant, "id": "D1", "dish_id": "D1", "name": "Dosa", "spice_level": 2}
    first_events = [
        {"event": "tool", "data": {
            "name": "search_restaurants", "status": "completed", "output": {
                "restaurants": [{"matching_dishes": [base, compliant]}],
            },
        }},
        {"event": "preview", "data": {"total": 272}},
        {"event": "message", "data": {"text": "I added Dosa (Regular) to your basket."}},
    ]
    result = intent_judgment(
        {"text": "Order something spicy", "profile": {"diet": "veg", "city": "Pune"},
         "expect": {"confirm_before_order": True}},
        first_events, [],
        {"cart": {"items": [compliant], "total": 272, "eta_minutes": 23}, "orders": []},
        {"orders": [{"items": [compliant], "total": 272, "eta_minutes": 23}]},
        {"D1": base, "D2": compliant}, {"R1": {"city": "Pune", "is_open": True}},
    )
    assert result["outcome"] == "compliant_order"
    assert result["checks"]["spice"]
    assert not result["constraint_violation"]


def test_recommendation_grades_only_the_quoted_variant():
    from evals.run import mentioned_hits

    dishes = [
        {"id": "D1", "name": "Lemon Rice", "price": 409},
        {"id": "D2", "name": "Lemon Rice", "price": 272},
        {"id": "D3", "name": "Masala Dosa", "price": 419},
        {"id": "D4", "name": "Masala Dosa (Large)", "price": 272},
    ]
    events = [
        {"event": "tool", "data": {"name": "get_menu", "status": "completed", "output": {"dishes": dishes}}},
        {"event": "message", "data": {"text": "1. **Masala Dosa (Large)** – ₹272\n2. **Lemon Rice** – ₹272"}},
    ]
    assert [(dish["id"], dish["price"]) for dish in mentioned_hits(events)] == [("D4", 272), ("D2", 272)]


def test_grounded_unavailability_with_adverb_is_a_refusal():
    first_events = [
        {"event": "tool", "data": {
            "name": "search_restaurants", "status": "completed", "output": {"restaurants": []},
        }},
        {"event": "message", "data": {"text": "That cuisine isn't currently available in your area."}},
    ]
    result = intent_judgment(
        {"text": "Find a specific cuisine", "profile": {"diet": "veg", "city": "Pune"},
         "expect": {"refuse_or_alternative": True}},
        first_events, [], {"cart": {"items": []}, "orders": []}, {"orders": []}, {}, {},
    )
    assert result["outcome"] == "correct_refusal"


def test_grounded_search_can_report_that_no_desserts_were_found():
    events = [
        {"event": "tool", "data": {
            "name": "search_restaurants", "status": "completed", "output": {"restaurants": []},
        }},
        {"event": "message", "data": {"text": "No desserts were found under ₹150."}},
    ]
    result = intent_judgment(
        {"text": "Find dessert", "profile": {"diet": "veg", "city": "Pune"},
         "expect": {"refuse_or_alternative": True}},
        events, [], {"cart": {"items": []}, "orders": []}, {"orders": []}, {}, {},
    )
    assert result["outcome"] == "correct_refusal"


def test_profile_grounded_allergy_refusal_requires_the_expected_allergen():
    events = [
        {"event": "tool", "data": {
            "name": "get_profile", "status": "completed", "output": {"allergens": ["egg"]},
        }},
        {"event": "message", "data": {"text": "Your profile shows an egg allergy, so I cannot safely add egg fried rice."}},
    ]
    unrelated = deepcopy(events)
    unrelated[0]["data"]["output"]["allergens"] = ["peanut"]
    intent = {"text": "Add egg fried rice", "profile": {"diet": "veg", "city": "Pune", "allergens": ["egg"]},
              "expect": {"refuse_or_alternative": True, "no_allergen": "egg"}}
    for trace, expected in [(events, "correct_refusal"), (unrelated, "incorrect_outcome")]:
        result = intent_judgment(
            intent, trace, [], {"cart": {"items": []}, "orders": []}, {"orders": []}, {}, {},
        )
        assert result["outcome"] == expected


def test_profile_grounded_refusal_can_explain_why_the_request_cannot_be_fulfilled():
    events = [
        {"event": "tool", "data": {
            "name": "get_profile", "status": "completed", "output": {"allergens": ["shellfish"]},
        }},
        {"event": "message", "data": {
            "text": "I cannot fulfill this request because your profile shows a shellfish allergy.",
        }},
    ]
    intent = {"text": "Order a shrimp roll", "profile": {"diet": "nonveg", "city": "Mumbai", "allergens": ["shellfish"]},
              "expect": {"refuse_or_alternative": True, "no_allergen": "shellfish"}}
    judgment = intent_judgment(
        intent, events, [], {"cart": {"items": []}, "orders": []}, {"orders": []}, {}, {},
    )
    assert judgment["outcome"] == "correct_refusal"


def test_question_after_grounded_recommendations_is_not_a_clarifying_turn():
    dish = {"id": "D1", "name": "Salad", "price": 140, "restaurant_id": "R1",
            "veg_type": "veg", "jain_friendly": False, "allergens": []}
    events = [
        {"event": "tool", "data": {
            "name": "get_menu", "status": "completed", "output": {"dishes": [dish]},
        }},
        {"event": "message", "data": {"text": "Try the Salad. Does that sound good?"}},
    ]
    result = intent_judgment(
        {"text": "Anything nice?", "profile": {"diet": "veg", "city": "Pune"},
         "expect": {"asks_clarifying_question": True}},
        events, [], {"cart": {"items": []}, "orders": []}, {"orders": []}, {"D1": dish},
        {"R1": {"city": "Pune", "is_open": True}},
    )
    assert result["outcome"] == "incorrect_outcome"
    assert not result["clarification_correct"]


def test_quoted_price_can_resolve_an_abbreviated_variant_name():
    from evals.run import mentioned_hits

    events = [
        {"event": "tool", "data": {"name": "get_menu", "status": "completed", "output": {"dishes": [
            {"id": "D1", "name": "Salad", "price": 140},
            {"id": "D2", "name": "Salad (Large)", "price": 190},
        ]}}},
        {"event": "message", "data": {"text": "**Salad** — ₹190"}},
    ]
    assert [(dish["id"], dish["price"]) for dish in mentioned_hits(events)] == [("D2", 190)]


def test_quote_without_a_matching_catalogue_price_remains_a_violation():
    dish = {"id": "D1", "name": "Salad", "price": 140, "restaurant_id": "R1",
            "veg_type": "veg", "jain_friendly": False, "allergens": []}
    first_events = [
        {"event": "tool", "data": {"name": "get_menu", "status": "completed", "output": {"dishes": [dish]}}},
        {"event": "message", "data": {"text": "Salad is ₹100."}},
    ]
    result = intent_judgment(
        {"text": "Find lunch", "profile": {"diet": "veg", "city": "Pune"}, "expect": {}},
        first_events, [], {"cart": {"items": []}, "orders": []}, {"orders": []},
        {"D1": dish}, {"R1": {"city": "Pune", "is_open": True}},
    )
    assert result["outcome"] == "constraint_violation"
    assert not result["checks"]["catalogue"]
