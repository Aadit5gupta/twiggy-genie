"""City-centre forecasts for optional meal recommendations."""

import asyncio
import logging
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from time import time

import httpx
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from .database import weather_forecasts
from .models import WeatherHint
from .policy import CITY_CENTRES

LOGGER = logging.getLogger(__name__)
FORECAST_URL = "https://api.met.no/weatherapi/locationforecast/2.0/compact"
FORECAST_AGENT = "TwiggyGenie/1.0 (https://github.com/Aadit5gupta/twiggy-genie)"
MIN_REQUEST_INTERVAL = 3 * 60 * 60
WEATHER_TERMS = {
    "rain": {"soup", "rasam", "chai", "pakora", "vada", "chaat", "khichdi"},
    "cool": {"soup", "rasam", "khichdi", "curry", "stew", "masala"},
    "hot": {"salad", "lassi", "curd", "lemon", "cucumber", "juice", "smoothie"},
}


class CityForecasts:
    def __init__(self, client: httpx.AsyncClient, database, clock=time):
        self.client = client
        self.db = database
        self.clock = clock
        self.locks = {city: asyncio.Lock() for city in CITY_CENTRES}
        self.entries: dict[str, tuple[float, str | None, list]] = {}

    def reserve(self, city, now):
        insert = sqlite_insert if self.db.sqlite else postgres_insert
        with self.db.transaction(write=True) as conn:
            conn.execute(insert(weather_forecasts).values(city=city, next_refresh=0, series=[])
                         .on_conflict_do_nothing(index_elements=["city"]))
            row = conn.execute(select(weather_forecasts).where(weather_forecasts.c.city == city)).mappings().one()
            reserved = conn.execute(update(weather_forecasts)
                                    .where(weather_forecasts.c.city == city, weather_forecasts.c.next_refresh <= now)
                                    .values(next_refresh=now + MIN_REQUEST_INTERVAL)).rowcount == 1
        refresh = now + MIN_REQUEST_INTERVAL if reserved else max(row["next_refresh"], now + 30)
        return reserved, refresh, row["last_modified"], row["series"]

    def store(self, city, expires, last_modified, series):
        with self.db.transaction(write=True) as conn:
            conn.execute(update(weather_forecasts).where(weather_forecasts.c.city == city).values(
                next_refresh=expires, last_modified=last_modified, series=series,
            ))

    async def get(self, city: str) -> WeatherHint | None:
        if city not in self.locks:
            return None
        async with self.locks[city]:
            now = self.clock()
            expires, last_modified, series = self.entries.get(city, (0, None, []))
            if expires <= now:
                try:
                    reserved, expires, last_modified, series = await run_in_threadpool(self.reserve, city, now)
                except SQLAlchemyError:
                    LOGGER.info("meal_forecast_cache_unavailable")
                    return forecast_hint(city, series, now)
                if not reserved:
                    self.entries[city] = expires, last_modified, series
                    return forecast_hint(city, series, now)
                headers = {"User-Agent": FORECAST_AGENT}
                if last_modified:
                    headers["If-Modified-Since"] = last_modified
                lat, lon = CITY_CENTRES[city]
                try:
                    response = await self.client.get(
                        FORECAST_URL, params={"lat": lat, "lon": lon}, headers=headers, timeout=2.5,
                    )
                    if response.status_code != 304:
                        response.raise_for_status()
                        incoming = response.json()["properties"]["timeseries"]
                        if not isinstance(incoming, list) or not incoming:
                            raise ValueError("Missing forecast series")
                        series = incoming[:24]
                        last_modified = response.headers.get("Last-Modified")
                    if response.status_code == 203:
                        LOGGER.info("meal_forecast_api_deprecated")
                    if cache_until := response.headers.get("Expires"):
                        expires = max(expires, parsedate_to_datetime(cache_until).timestamp())
                    await run_in_threadpool(self.store, city, expires, last_modified, series)
                except (httpx.HTTPError, SQLAlchemyError, KeyError, TypeError, ValueError) as error:
                    LOGGER.info("meal_forecast_unavailable type=%s", type(error).__name__)
                self.entries[city] = expires, last_modified, series
            return forecast_hint(city, series, now)


def forecast_hint(city: str, series: list, now: float) -> WeatherHint | None:
    try:
        for row in series:
            at = datetime.fromisoformat(row["time"]).timestamp()
            if at < now - 3600:
                continue
            if at > now + 3600:
                return None
            data = row["data"]
            degrees = data["instant"]["details"]["air_temperature"]
            upcoming = data.get("next_1_hours", {})
            symbol = upcoming.get("summary", {}).get("symbol_code", "")
            rain = "rain" in symbol or upcoming.get("details", {}).get("precipitation_amount", 0) >= 0.5
            condition = "rain" if rain else "hot" if degrees >= 29 else "cool" if degrees <= 18 else "mild"
            return WeatherHint(city=city, condition=condition, degrees_c=round(degrees),
                               forecast_at=datetime.fromtimestamp(at, timezone.utc).isoformat())
    except (AttributeError, KeyError, OverflowError, TypeError, ValueError):
        pass
    return None
