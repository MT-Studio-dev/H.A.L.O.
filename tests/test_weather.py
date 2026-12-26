import asyncio

import httpx

from agent import weather


async def forecast_sample(location):
    hours = [f"2026-12-13T{n:02d}:00" for n in range(24)]
    days = [f"2026-12-{n}" for n in range(13, 18)]
    return weather.shape(
        {
            "current": {
                "time": "2026-12-13T12:30",
                "temperature_2m": 26,
                "apparent_temperature": 26.4,
                "weather_code": 1,
                "relative_humidity_2m": 52,
                "wind_speed_10m": 9,
                "is_day": 1,
            },
            "timezone": "Asia/Kolkata",
            "hourly": {
                "time": hours,
                "temperature_2m": [18, 18, 17, 17, 17, 17, 17, 18, 20, 22, 24, 25]
                + [26, 27, 27, 27, 26, 25, 23, 22, 21, 20, 19, 19],
                "precipitation_probability": [5] * 14 + [10, 20, 35, 30] + [10] * 6,
                "is_day": [1] * 24,
                "weather_code": [1] * 14 + [2, 3, 61, 61, 3] + [1] * 5,
            },
            "daily": {
                "time": days,
                "temperature_2m_min": [17, 17, 18, 18, 16],
                "temperature_2m_max": [27, 28, 26, 24, 27],
                "weather_code": [1, 2, 3, 61, 0],
                "precipitation_probability_max": [35, 5, 20, 80, 0],
                "sunrise": [t + "T06:32" for t in days],
                "sunset": [t + "T17:55" for t in days],
            },
        },
        {"aqi": 94, "pm": 28, "time": "2026-12-13T12:00"},
    )


def test_concurrent_cache_and_outage(monkeypatch):
    calls = []

    async def sample(location):
        calls.append(location)
        if len(calls) > 1:
            raise httpx.ReadTimeout("no internet")
        return await forecast_sample(location)

    monkeypatch.setattr(weather, "fetch", sample)
    cache = weather.Forecasts()
    location = weather.Coordinates(lat=12.97, lon=77.59)

    async def verify():
        a, b = await asyncio.gather(cache.get(location), cache.get(location))
        assert a == b and len(calls) == 1
        assert a["hours"][0]["time"].endswith("13:00") and len(a["hours"]) == 6
        assert len(a["daily"]) == 5
        assert await cache.get(location) == a
        a["fetched"] -= 901_000
        assert (await cache.get(location))["stale"]
        a["fetched"] -= 3_600_000
        assert await cache.get(location) is None

    asyncio.run(verify())
