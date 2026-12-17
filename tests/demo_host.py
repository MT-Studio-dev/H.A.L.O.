"""Isolated browser test server with simulated control handlers."""

import tempfile
from pathlib import Path

from agent import weather, windows
from agent.host import Store, create_server

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        store = Store(Path(folder))
        store.cfg.update(
            name="Studio PC",
            weather=[12.97, 77.59],
            weather_name="Bengaluru",
            weather_region="Karnataka, India",
        )
        from tests.test_weather import forecast_sample

        async def city(name):
            return [
                {
                    "name": "Mumbai",
                    "region": "Maharashtra, India",
                    "lat": 19.08,
                    "lon": 72.88,
                }
            ]

        weather.fetch = forecast_sample
        weather.search = city
        windows.command = lambda *args: None
        windows.audio = lambda: {"volume": 42, "muted": False, "mic": False}

        async def quiet():
            return None

        windows.now_playing = quiet

        def redeem(code, name):
            if code == "12345678":
                return store.add(name, ["control", "power", "integrations"])

        store.redeem = redeem
        server, _, _ = create_server(store, "127.0.0.1", 18765)
        server.run()
