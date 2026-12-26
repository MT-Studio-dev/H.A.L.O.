"""LibreHardwareMonitor 0.9.5 and later: no WMI any more, only its own web server."""

import asyncio
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from agent import integrations
from agent.sensors import hardware


def node(text, *children, value=""):
    # The shape of GenerateJsonForNode in version 0.9.6.
    return {"id": 0, "Text": text, "Min": value, "Value": value, "Children": children}


def pc(*chips):
    top = node("Sensor", node("MY-PC", *chips), value="Value")
    return json.loads(json.dumps(top))


INTEL = pc(
    node(
        "Intel Core i7-1255U",
        node(
            "Temperatures",
            node("P-Core #1", value="51.0 °C"),
            node("CPU Package", value="54,0 °C"),
            node("P-Core #1 Distance to TjMax", value="46.0 °C"),
        ),
        node("Clocks", node("P-Core #1", value="3400.0 MHz")),
        node("Load", node("CPU Core Max", value="80.0 %")),
    ),
    node(
        "Intel(R) Iris(R) Xe Graphics",
        node("Load", node("D3D 3D", value="17.5 %"), node("D3D Copy", value="1.0 %")),
        node("Powers", node("GPU Power", value="2.1 W")),
    ),
)
RYZEN = pc(
    node(
        "AMD Ryzen 7 7700X",
        node("Temperatures", node("Core (Tctl/Tdie)", value="63.4 °C")),
    ),
    node("Nuvoton NCT6799D", node("Fans", node("CPU Fan", value="1184 RPM"))),
    node(
        "AMD Radeon RX 7600",
        node("Temperatures", node("GPU Core", value="47.0 °C")),
        node("Load", node("GPU Core", value="9.0 %"), node("D3D 3D", value="8.0 %")),
        node("Clocks", node("GPU Core", value="2400.0 MHz")),
        node("Powers", node("GPU Package", value="31.0 W")),
    ),
)


def test_intel_and_amd_names():
    assert hardware(INTEL) == {"cpuTemp": 54, "gpu": 17.5}
    found = hardware(RYZEN)
    assert found.pop("fans") == [{"name": "CPU Fan", "rpm": 1184}]
    assert found.pop("gpu") in (8, 9)
    assert found == {"cpuTemp": 63.4, "gpuTemp": 47, "gpuClock": 2400, "gpuPower": 31}


@pytest.fixture
def libre(monkeypatch):
    class Page(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(RYZEN).encode())

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/data.json"
    monkeypatch.setattr(integrations, "LIBRE", url)
    # Version 0.9.5 removed what this asks for.
    monkeypatch.setattr(integrations, "local_hardware", lambda _: {})
    yield server
    server.server_close()


def follow(providers, done):
    async def run():
        links = integrations.Integrations({})
        links.providers = frozenset(providers)
        job = asyncio.create_task(links.run())
        async with asyncio.timeout(10):
            while not done(links):
                await asyncio.sleep(0.02)
        job.cancel()
        await asyncio.gather(job, return_exceptions=True)
        return links

    return asyncio.run(run())


def test_a_strange_answer_does_not_hold_up_the_server():
    sensor = {"Text": "Core", "Value": "1" + " " * 1600 + "!", "Type": "Temperature"}
    start = time.perf_counter()
    assert hardware({"Children": [sensor]}).get("cpuTemp") is None
    assert time.perf_counter() - start < 1


def test_its_web_server_is_found_without_any_setting(libre):
    links = follow(["librehardwaremonitor.exe"], lambda links: links.hw.get("local"))
    assert links.hw["local"]["cpuTemp"] == 63.4 and links.hint == ""
    libre.shutdown()


def test_the_missing_step_is_named(libre):
    libre.shutdown()
    libre.server_close()
    links = follow(["librehardwaremonitor.exe"], lambda links: links.hint)
    assert "Remote Web Server" in links.hint
    # Nothing is asked and nothing is said when it does not run.
    assert follow([], lambda links: "local" in links.hw).hint == ""
