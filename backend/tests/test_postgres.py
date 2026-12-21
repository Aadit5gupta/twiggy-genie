import json
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from backend.commerce import Commerce
from backend.database import Database
from backend.models import EvalProfile
from backend.policy import CommerceError


@pytest.fixture
def pg_commerce(tmp_path):
    url = os.getenv("PG_TEST_URL")
    if not url:
        pytest.skip("Set PG_TEST_URL to an isolated PostgreSQL test database.")
    url = make_url(url)
    if url.database != "twiggy_test":
        pytest.fail("PG_TEST_URL must point to the isolated twiggy_test database.")
    schema = f"test_{uuid4().hex}"
    control = create_engine(url)
    with control.begin() as connection:
        connection.exec_driver_sql(f"CREATE SCHEMA {schema}")
    (tmp_path / "restaurants.json").write_text(json.dumps([{
        "id": "RTEST", "name": "Fixture restaurant", "city": "Bengaluru", "cuisine": "Test",
        "description": "", "lat": 12.97, "lng": 77.59, "rating": 4.5,
        "open_hours": "10:00-23:00", "is_open": True, "price_band": 1,
    }]), encoding="utf-8")
    (tmp_path / "dishes.json").write_text(json.dumps([{
        "id": "DTEST", "restaurant_id": "RTEST", "name": "Fixture dish", "veg_type": "veg",
        "jain_friendly": True, "spice_level": 0, "allergens": [], "price": 200,
        "prep_minutes": 10, "rating": 4.5,
    }]), encoding="utf-8")
    database = Database(url.update_query_dict({"options": f"-csearch_path={schema}"}).render_as_string(
        hide_password=False,
    ), tmp_path)
    try:
        database.initialize()
        database.initialize()
        yield Commerce(database)
    finally:
        database.engine.dispose()
        with control.begin() as connection:
            connection.exec_driver_sql(f"DROP SCHEMA {schema} CASCADE")
        control.dispose()


def test_postgres_concurrent_placement_creates_only_one_order(pg_commerce):
    commerce = pg_commerce
    user = commerce.authenticate(commerce.eval_token(EvalProfile(city="Bengaluru"))["token"])
    basket = commerce.mutate(user, "add", "DTEST", 1)
    assert basket["total"] == 200
    preview = commerce.preview(user)
    gate = Barrier(2)

    def submit(_):
        gate.wait(timeout=5)
        try:
            return commerce.place(user, preview["confirmation_id"])["status"]
        except CommerceError as error:
            return error.code

    with ThreadPoolExecutor(max_workers=2) as executor:
        assert sorted(executor.map(submit, range(2))) == ["PLACED", "confirmation_used"]
    assert len(commerce.history(user)) == 1
    assert commerce.cart(user)["items"] == []
