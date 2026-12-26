"""Neighbourhood forecasts. No location permissions or precise phone position needed."""

import asyncio
import time
from collections import OrderedDict

import httpx
from pydantic import BaseModel, ConfigDict, Field

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
AIR_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
SEARCH_URL = "https://geocoding-api.open-meteo.com/v1/search"


class Coordinates(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class CitySearch(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=2, max_length=80)


async def search(name):
    async with httpx.AsyncClient(timeout=5, trust_env=False) as http:
        res = await http.get(
            SEARCH_URL, params={"name": name, "count": 7, "language": "en"}
        )
        results = res.raise_for_status().json().get("results", [])
        return [
            {
                "name": item["name"],
                "region": ", ".join(
                    dict.fromkeys(
                        item[k] for k in ("admin2", "admin1", "country") if item.get(k)
                    )
                ),
                "lat": item["latitude"],
                "lon": item["longitude"],
            }
            for item in results
        ]


def shape(data, air):
    """Use the provider's local timestamps, including for the first upcoming hour."""
    c, hours, days = data["current"], data["hourly"], data["daily"]
    if c["temperature_2m"] is None:
        raise ValueError("Missing temperature")
    upcoming = [
        {
            "time": t,
            "temp": hours["temperature_2m"][i],
            "rain": hours["precipitation_probability"][i],
            "code": hours["weather_code"][i],
            "day": bool(hours["is_day"][i]),
        }
        for i, t in enumerate(hours["time"])
        if t > c["time"]
    ][:6]
    daily = [
        {
            "date": t,
            "min": days["temperature_2m_min"][i],
            "max": days["temperature_2m_max"][i],
            "code": days["weather_code"][i],
            "rain": days["precipitation_probability_max"][i],
            "sunrise": days["sunrise"][i],
            "sunset": days["sunset"][i],
        }
        for i, t in enumerate(days["time"])
    ]
    if not daily:
        raise ValueError("Missing forecast")
    return {
        "now": c["temperature_2m"],
        "feels": c["apparent_temperature"],
        "code": c["weather_code"],
        "day": bool(c["is_day"]),
        "humidity": c["relative_humidity_2m"],
        "wind": c["wind_speed_10m"],
        "time": c["time"],
        "zone": data["timezone"],
        "hours": upcoming,
        "daily": daily,
        "air": air,
        "fetched": int(time.time() * 1000),
    }


async def fetch(location):
    # About a kilometer. Open-Meteo does not need to know the house.
    params = {
        "latitude": round(location.lat, 2),
        "longitude": round(location.lon, 2),
        "timezone": "auto",
    }
    async with httpx.AsyncClient(timeout=4.5, trust_env=False) as http:

        async def air_quality():
            try:
                res = await http.get(
                    AIR_URL, params={**params, "current": "us_aqi,pm2_5"}
                )
                a = res.raise_for_status().json()["current"]
                return {"aqi": a["us_aqi"], "pm": a["pm2_5"], "time": a["time"]}
            except (httpx.HTTPError, ValueError, KeyError, TypeError):
                return None

        forecast = http.get(
            FORECAST_URL,
            params={
                **params,
                "forecast_days": 5,
                "current": "temperature_2m,apparent_temperature,weather_code,relative_humidity_2m,wind_speed_10m,is_day",
                "hourly": "precipitation_probability,temperature_2m,weather_code,is_day",
                "daily": "temperature_2m_max,temperature_2m_min,weather_code,precipitation_probability_max,sunrise,sunset",
            },
        )
        result, air = await asyncio.gather(forecast, air_quality())
        return shape(result.raise_for_status().json(), air)


class Forecasts:
    def __init__(self):
        self.cache = OrderedDict()
        self.inflight = {}

    async def get(self, location):
        key = (location.lat, location.lon)
        previous = self.cache.get(key)
        if previous and time.time() * 1000 - previous["fetched"] < 900_000:
            return previous
        if key not in self.inflight:
            self.inflight[key] = asyncio.create_task(
                self.refresh(key, location, previous)
            )
        return await asyncio.shield(self.inflight[key])

    async def refresh(self, key, location, previous):
        try:
            data = await asyncio.wait_for(fetch(location), 7)
            self.cache[key] = data
            self.cache.move_to_end(key)
            if len(self.cache) > 24:
                self.cache.popitem(last=False)
            return data
        except (
            httpx.HTTPError,
            KeyError,
            ValueError,
            IndexError,
            TypeError,
            TimeoutError,
        ):
            if previous and time.time() * 1000 - previous["fetched"] < 3_600_000:
                return {**previous, "stale": True}
            return None
        finally:
            self.inflight.pop(key, None)
