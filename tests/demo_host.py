"""Isolated browser test server with simulated control handlers."""

import json
import re
import tempfile
from pathlib import Path

from agent import telemetry, weather, windows
from agent.host import Store, create_server

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        store = Store(Path(folder))
        store.cfg.update(
            name="Studio PC",
            services={
                "Dock health": "http://127.0.0.1:18765/",
                "Protected demo": "http://127.0.0.1:18765/api/v1/status",
            },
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
        telemetry.read_gpu = lambda: {
            "gpu": 23,
            "gpuName": "Demo GPU",
            "vram": 1280,
            "vramTotal": 4096,
            "gpuTemp": 46,
            "gpuClock": 1680,
            "gpuPower": 31,
            "cpuTemp": 61,
            "cpuTempSource": "NVIDIA FrameView",
            "fans": [{"name": "CPU fan", "rpm": 2200}],
            "fanSource": "ASUS WMI",
        }
        windows.outputs = lambda: {"speakers": "Demo speakers"}
        windows.applications = lambda _cfg: {"Notepad": "demo"}
        windows.command = lambda *args: None
        windows.audio = lambda: {"volume": 42, "muted": False, "mic": False}

        async def quiet():
            return None

        windows.now_playing = quiet

        def redeem(code, name):
            if code == "12345678":
                return store.add(name, ["control", "power", "integrations"])

        # Both mobile suites connect from the same loopback address. Allow one
        # test pairing per browser context without changing the global cap.
        rate = store.rate
        store.rate = lambda key, limit, interval: rate(
            key, 30 if key == "pair:127.0.0.1" else limit, interval
        )
        store.redeem = redeem

        # Only the isolated test store reads these local instructions. Exercise
        # the same write as the Windows editor through real status and live data.
        lookup = store.device

        def device(token):
            current = lookup(token)
            if current and re.fullmatch(r"Access-[0-9a-f]{12}", current["name"]):
                path = Path("test-results") / (current["name"] + ".txt")
                if path.is_file():
                    access = {"monitor": [], "weather": ["control", "integrations"]}
                    requested = access.get(path.read_text(encoding="ascii"))
                    if requested is not None and current["grants"] != requested:
                        store.update_grants(
                            current["id"], requested, json.dumps(current["grants"])
                        )
                        return lookup(token)
            return current

        store.device = device
        server, _, _ = create_server(store, "127.0.0.1", 18765)
        server.run()
