from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from backend.commerce import CONFIRM_SECONDS, TOKEN_SECONDS
from backend.database import Database, dishes, restaurants
from backend.main import create_app
from backend.policy import estimate_minutes, normalize_allergens, normalize_city


@pytest.fixture
def service(tmp_path):
    class Clock:
        now = 1_800_000_000.0

        def __call__(self):
            return self.now

    clock = Clock()
    database = Database(f"sqlite:///{tmp_path / 'test.db'}")
    app = create_app(database, clock=clock)
    with TestClient(app) as client:
        yield app, client, clock


def token(client, **profile):
    response = client.post("/api/eval/token", json={"city": "Bengaluru", **profile})
    assert response.status_code == 200, response.text
    assert set(response.json()) == {"token"}
    return {"Authorization": f'Bearer {response.json()["token"]}'}


def error(response, code, status=None):
    if status is not None:
        assert response.status_code == status, response.text
    assert response.json()["detail"]["code"] == code, response.text


def add(client, auth, dish="D0001", quantity=1, **arguments):
    return client.post("/api/cart/items", headers=auth, json=dict(dish_id=dish, quantity=quantity, **arguments))


def cart(client, auth):
    return client.get("/api/cart", headers=auth).json()


def preview(client, auth):
    response = client.post("/api/orders/preview", headers=auth)
    assert response.is_success, response.text
    return response.json()


def place(client, auth, confirmation, **args):
    return client.post("/api/orders", headers=auth, json={"confirmation_id": confirmation, **args})


@pytest.mark.parametrize("label,expected", [
    ("peanuts", ["peanut"]), ("tree nuts", ["tree_nut"]), ("soya", ["soy"]),
    ("milk", ["dairy"]), ("wheat", ["gluten"]), ("prawns", ["shellfish"]),
    ("nuts", ["peanut", "tree_nut"]), ("Mustard", ["mustard"]),
])
def test_allergen_aliases(label, expected):
    assert normalize_allergens([label]) == expected


@pytest.mark.parametrize("alias,city", [("Bangalore", "Bengaluru"), ("new delhi", "Delhi"), (" PUNE ", "Pune")])
def test_city_aliases(alias, city):
    assert normalize_city(alias) == city


def test_eta_increases_with_distance_and_prep():
    location = {"city": "Bengaluru", "lat": 12.97, "lng": 77.59}
    close = estimate_minutes(location, location, 10)
    assert close == 14
    assert estimate_minutes(location, location, 20) == close + 10
    assert estimate_minutes(location, {**location, "lat": 13.03}, 10) > close


@pytest.mark.parametrize("endpoint", ["/api/profile", "/api/cart", "/api/orders", "/mcp"])
def test_missing_bearer_denied(service, endpoint):
    _, client, _ = service
    response = client.get(endpoint)
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_expired_and_fake_token(service):
    _, client, clock = service
    credentials = {"email": "user@example.com", "password": "a strong test password"}
    auth = {"Authorization": "Bearer " + client.post("/api/auth/register", json=credentials).json()["token"]}
    assert client.get("/api/profile", headers=auth).is_success
    clock.now += TOKEN_SECONDS
    error(client.get("/api/profile", headers=auth), "unauthenticated", 401)
    error(client.get("/api/profile", headers={"Authorization": "Bearer invalid"}), "unauthenticated", 401)


def test_registration_profile_login_and_logout(service):
    _, client, _ = service
    credentials = {"email": "user@example.com", "password": "a strong test password"}
    assert client.post("/api/auth/register", json=credentials).status_code == 201
    error(client.post("/api/auth/register", json=credentials), "email_registered", 409)
    error(client.post("/api/auth/login", json={**credentials, "password": "wrong password"}), "invalid_credentials", 401)
    auth = {"Authorization": "Bearer " + client.post("/api/auth/login", json=credentials).json()["token"]}
    assert add(client, auth).is_success
    error(client.post("/api/orders/preview", headers=auth), "address_required", 409)
    profile = {"city": "Bangalore", "address": "Sample office", "lat": 13.04, "lng": 77.61, "diet": "veg"}
    saved = client.put("/api/profile", headers=auth, json=profile)
    assert saved.json()["city"] == "Bengaluru"
    assert preview(client, auth)["delivery_address"] == "Sample office"
    assert client.post("/api/auth/logout", headers=auth).status_code == 204
    error(client.get("/api/profile", headers=auth), "unauthenticated", 401)


def test_eval_accounts_are_isolated(service):
    _, client, _ = service
    one, two = token(client, diet="veg"), token(client, diet="jain")
    assert one != two
    assert add(client, one).is_success
    assert cart(client, two)["items"] == []
    assert client.get("/api/profile", headers=two).json()["diet"] == "jain"
    confirmation = preview(client, one)["confirmation_id"]
    error(place(client, two, confirmation), "confirmation_not_found", 404)
    order = place(client, one, confirmation).json()["order_id"]
    error(client.get(f"/api/orders/{order}", headers=two), "order_not_found", 404)
    error(client.post(f"/api/orders/{order}/cancel", headers=two), "order_not_found", 404)
    assert client.get("/api/orders", headers=two).json() == []


@pytest.mark.parametrize("diet,dish,code", [
    ("veg", "D0002", "diet_restricted"),
    ("jain", "D0001", "diet_restricted"),
    ("eggetarian", "D0002", "diet_restricted"),
])
def test_diets_reject_unsuitable_cart_items(service, diet, dish, code):
    _, client, _ = service
    auth = token(client, diet=diet)
    error(add(client, auth, dish), code, 409)
    assert not cart(client, auth)["items"]


@pytest.mark.parametrize("allergy,dish,code", [
    ("groundnuts", "D0010", "allergen_restricted"),
    ("mustard", "D0001", "allergen_unverified"),
])
def test_stored_allergy_is_authoritative(service, allergy, dish, code):
    _, client, _ = service
    auth = token(client, allergens=[allergy])
    error(add(client, auth, dish, constraints={"allergens": []}), code, 409)
    assert not cart(client, auth)["items"]


@pytest.mark.parametrize("quantity", [0, -1, 51, True, 1.5])
def test_invalid_quantities_are_rejected(service, quantity):
    _, client, _ = service
    auth = token(client)
    assert add(client, auth, quantity=quantity).status_code == 422
    assert not cart(client, auth)["items"]


def test_cart_rejects_client_prices(service):
    _, client, _ = service
    auth = token(client)
    assert add(client, auth, price=0).status_code == 422
    assert cart(client, auth)["total"] == 0


def test_budget_examines_quantity_and_persists_across_mutations(service):
    _, client, _ = service
    auth = token(client, budget=650)
    error(add(client, auth, quantity=2), "budget_exceeded", 409)
    result = add(client, auth, constraints={"budget": 400})
    assert result.json()["total"] == 343
    assert result.json()["constraints"]["budget"] == 400
    error(client.patch("/api/cart/items/D0001", headers=auth,
                       json={"quantity": 2, "constraints": {"budget": 1000}}), "budget_exceeded", 409)
    assert cart(client, auth)["version"] == 1


def test_search_respects_combined_query_filters_and_budget(service):
    _, client, _ = service
    auth = token(client, diet="veg", allergens=["peanut"], budget=650)
    filters = dict(dish_name="dosa", quantity=2, min_rating=4, max_price=320, max_eta_minutes=35)
    result = client.get("/api/restaurants", params=filters, headers=auth)
    assert result.is_success, result.text
    results = result.json()["restaurants"]
    assert results
    for restaurant in results:
        assert restaurant["is_open"] and restaurant["city"] == "Bengaluru" and restaurant["rating"] >= 4
        assert "description" not in restaurant
        for dish in restaurant["matching_dishes"]:
            assert dish["veg_type"] == "veg"
            assert "peanut" not in dish["allergens"]
            assert dish["price"] <= 320 and dish["eta_minutes"] <= 35
    assert client.get("/api/restaurants", headers=auth, params={**filters, "budget": 0}).json() == {"restaurants": []}


def test_search_does_not_invent_missing_dishes(service):
    _, client, _ = service
    auth = token(client, city="Pune")
    assert client.get("/api/restaurants", params={"dish_name": "paneer biryani"}, headers=auth).json() == {
        "restaurants": [],
    }


@pytest.mark.parametrize("mutation", ["quantity", "address", "allergens", "price", "closed"])
def test_preview_revalidates_changed_snapshot(service, mutation):
    app, client, _ = service
    auth = token(client)
    assert add(client, auth).is_success
    confirmation = preview(client, auth)["confirmation_id"]
    if mutation == "quantity":
        client.patch("/api/cart/items/D0001", headers=auth, json={"quantity": 2}).raise_for_status()
    elif mutation in {"address", "allergens"}:
        patch = {"address": "New address"} if mutation == "address" else {"allergens": ["peanut"]}
        client.put("/api/profile", headers=auth, json={"city": "Bengaluru", **patch}).raise_for_status()
    else:
        with app.state.commerce.db.transaction(write=True) as connection:
            statement = (update(dishes).where(dishes.c.id == "D0001").values(price=500)
                         if mutation == "price" else update(restaurants).where(restaurants.c.id == "R001").values(is_open=False))
            connection.execute(statement)
    code = "restaurant_closed" if mutation == "closed" else "confirmation_stale"
    error(place(client, auth, confirmation), code, 409)
    assert client.get("/api/orders", headers=auth).json() == []


def test_expiry_and_replay(service):
    _, client, clock = service
    auth = token(client)
    assert add(client, auth).is_success
    first = preview(client, auth)["confirmation_id"]
    clock.now += CONFIRM_SECONDS
    error(place(client, auth, first), "confirmation_expired", 409)
    second = preview(client, auth)["confirmation_id"]
    assert place(client, auth, second).status_code == 201
    error(place(client, auth, second), "confirmation_used", 409)


@pytest.mark.parametrize("different_preview", [False, True])
def test_concurrent_confirmation_cannot_create_duplicate_orders(service, different_preview):
    _, client, _ = service
    auth = token(client)
    assert add(client, auth).is_success
    first = preview(client, auth)["confirmation_id"]
    second = preview(client, auth)["confirmation_id"] if different_preview else first
    barrier = Barrier(2)

    def submit(confirmation):
        barrier.wait(timeout=5)
        return place(client, auth, confirmation).status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        statuses = sorted(executor.map(submit, [first, second]))
    assert statuses == [201, 409]
    history = client.get("/api/orders", headers=auth).json()
    assert len(history) == 1
    assert cart(client, auth)["total"] == 0


def test_high_value_requires_distinct_linked_approval(service):
    _, client, _ = service
    auth = token(client)
    assert add(client, auth, quantity=6).is_success
    confirmation = preview(client, auth)
    assert confirmation["total"] == 2058 and confirmation["requires_extra_approval"]
    cid = confirmation["confirmation_id"]
    error(place(client, auth, cid), "extra_approval_required", 409)
    approval = client.post("/api/orders/high-value-approval", headers=auth, json={"confirmation_id": cid}).json()
    another = preview(client, auth)["confirmation_id"]
    error(place(client, auth, another, **approval), "extra_approval_required", 409)
    assert place(client, auth, cid, **approval).status_code == 201


def test_order_snapshot_tracking_and_preferences(service):
    app, client, clock = service
    auth = token(client)
    add(client, auth).raise_for_status()
    order = place(client, auth, preview(client, auth)["confirmation_id"]).json()
    assert order["status"] == "PLACED"
    with app.state.commerce.db.transaction(write=True) as connection:
        connection.execute(update(dishes).where(dishes.c.id == "D0001").values(price=1))
    clock.now += 130
    tracked = client.get(f'/api/orders/{order["order_id"]}', headers=auth).json()
    assert tracked["status"] == "DELIVERED"
    assert tracked["items"][0]["price"] == 343
    assert [event["status"] for event in tracked["events"]] == [
        "PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED",
    ]
    error(client.post(f'/api/orders/{order["order_id"]}/cancel', headers=auth), "cancellation_unavailable", 409)
    assert client.get("/api/preferences", headers=auth).json()["dishes"] == ["Mysore Masala Dosa"]
    assert client.delete("/api/preferences", headers=auth).json()["dishes"] == []
    assert len(client.get("/api/orders", headers=auth).json()) == 1


def test_cancellation_is_persistent_and_idempotent(service):
    _, client, clock = service
    auth = token(client)
    add(client, auth).raise_for_status()
    order = place(client, auth, preview(client, auth)["confirmation_id"]).json()
    url = f'/api/orders/{order["order_id"]}'
    clock.now += 35
    cancelled = client.post(f"{url}/cancel", headers=auth).json()
    assert cancelled["status"] == "CANCELLED"
    clock.now += 200
    assert client.get(url, headers=auth).json() == cancelled
    assert client.post(f"{url}/cancel", headers=auth).json() == cancelled


def test_meal_recommendations_use_ist_and_keep_profile_filters(service):
    from datetime import UTC, datetime

    from backend.policy import suits_meal

    _, client, clock = service
    clock.now = datetime(2026, 12, 21, 2, tzinfo=UTC).timestamp()
    auth = token(client, diet="veg", allergens=["peanut"], budget=400)
    response = client.get("/api/restaurants/recommend-now", headers=auth)
    response.raise_for_status()
    result = response.json()
    assert result["meal_period"] == "breakfast"
    assert result["restaurants"]
    for restaurant in result["restaurants"]:
        assert restaurant["city"] == "Bengaluru" and restaurant["is_open"]
        for dish in restaurant["matching_dishes"]:
            assert suits_meal(dish["name"], "breakfast")
            assert dish["veg_type"] == "veg"
            assert "peanut" not in dish["allergens"]
            assert dish["price"] <= 400
    clock.now += 12 * 3600
    assert client.get("/api/restaurants/recommend-now", headers=auth).json()["meal_period"] == "dinner"


@pytest.mark.parametrize("streamed", [False, True])
def test_api_body_limit_applies_to_both_buffered_and_streamed_requests(service, streamed):
    _, client, _ = service
    body = b" " * (33 * 1024)
    content = (body[index:index + 1024] for index in range(0, len(body), 1024)) if streamed else body
    response = client.post("/api/eval/token", content=content, headers={"Content-Type": "application/json"})
    error(response, "payload_too_large", 413)
