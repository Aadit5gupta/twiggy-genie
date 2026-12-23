import asyncio
from datetime import datetime, timezone

import httpx

from backend.commerce import Commerce
from backend.database import Database, metadata
from backend.models import WeatherHint
from backend.weather import CityForecasts, MIN_REQUEST_INTERVAL


def test_weather_cache_survives_restart_and_unavailable_cities_do_not_call_weather(tmp_path):
    clock = [1_800_000_000.0]
    calls = []
    database = Database(f"sqlite:///{tmp_path / 'weather.sqlite3'}")
    metadata.create_all(database.engine)

    def forecast(request):
        calls.append(request)
        if len(calls) > 1:
            return httpx.Response(503)
        return httpx.Response(200, headers={"Last-Modified": "Fri, 15 Jan 2027 08:00:00 GMT"}, json={
            "properties": {"timeseries": [{
                "time": datetime.fromtimestamp(clock[0], timezone.utc).isoformat(),
                "data": {"instant": {"details": {"air_temperature": 31}},
                         "next_1_hours": {"summary": {"symbol_code": "rain"}}},
            }]},
        })

    async def check():
        async with httpx.AsyncClient(transport=httpx.MockTransport(forecast)) as http:
            first = CityForecasts(http, database, clock=lambda: clock[0])
            assert await first.get("Outside catalogue") is None
            assert (await first.get("Mumbai")).condition == "rain"
            assert calls[0].url.params.get("lat") == "19.076"
            assert "TwiggyGenie" in calls[0].headers["User-Agent"]
            restarted = CityForecasts(http, database, clock=lambda: clock[0])
            assert (await restarted.get("Mumbai")).condition == "rain"
            assert len(calls) == 1
            clock[0] += MIN_REQUEST_INTERVAL
            assert await restarted.get("Mumbai") is None
            assert calls[1].headers["If-Modified-Since"] == "Fri, 15 Jan 2027 08:00:00 GMT"
            assert await restarted.get("Mumbai") is None
            assert len(calls) == 2

    asyncio.run(check())


def test_hot_forecast_reorders_existing_candidates_without_changing_their_contents(monkeypatch):
    shop = Commerce(None)
    restaurants = [
        {"city": "Mumbai", "matching_dishes": [{"name": "Dal"}]},
        {"city": "Mumbai", "matching_dishes": [{"name": "Biryani"}, {"name": "Cucumber Salad"}]},
    ]
    monkeypatch.setattr(shop, "search", lambda user, filters: {"restaurants": restaurants})
    hint = WeatherHint(city="Mumbai", condition="hot", degrees_c=32, forecast_at="2026-12-23T08:00:00Z")
    result = shop.recommend_now("fixture-user", hint)
    assert [dish["name"] for dish in result["restaurants"][0]["matching_dishes"]] == ["Cucumber Salad", "Biryani"]
    assert result["weather"] == hint
