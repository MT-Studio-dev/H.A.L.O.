import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import httpx
import pytest

from agent.devices import Broker, Home, mqtt_settings
from agent.integrations import Integrations


def config():
    return {
        "host": "127.0.0.1",
        "sensors": {
            "Room": {
                "topic": "desk/env",
                "field": "temp",
                "unit": "°C",
                "stale_after": 5,
            },
            "Desk": "desk/status",
        },
        "actions": {"Light on": {"topic": "desk/set", "payload": "ON"}},
    }


def test_reading_freshness_retained_invalid_and_disconnect(monkeypatch):
    clock = [100]
    monkeypatch.setattr("agent.devices.time.monotonic", lambda: clock[0])
    broker = Broker(config())

    def room():
        return broker.snapshot()["sensors"]["Room"]

    broker.state("Connected")
    assert room()["state"] == "Waiting"
    broker.receive("desk/env", b'{"temp":19}', True)
    assert room()["state"] == "Retained" and room()["value"] is None
    for payload in (
        b"x" * 4097,
        b"{}",
        b'{"temp":[]}',
        b'{"temp":NaN}',
        b'{"temp":null}',
        b"\xff",
    ):
        broker.receive("desk/env", payload)
        assert room()["state"] == "Invalid data"
    broker.receive("desk/status", b"ready")
    broker.receive("desk/env", b'{"temp":0,"token":"hidden"}')
    assert room()["value"] == "0" and room()["unit"] == "°C" and room()["age"] == 0
    clock[0] += 5
    assert room()["state"] == "Stale" and room()["value"] is None
    assert broker.snapshot()["sensors"]["Desk"]["value"] == "ready"
    assert "hidden" not in str(broker.snapshot())
    broker.state("Offline")
    assert room()["state"] == "Offline" and not broker.readings
    broker.state("Connected")
    assert room()["state"] == "Waiting"


def test_invalid_configuration_cannot_stop_other_adapters():
    for invalid in ["desk/+", "desk/#", "", None]:
        cfg = config()
        cfg["sensors"]["Desk"] = invalid
        with pytest.raises(TypeError if invalid is None else ValueError):
            mqtt_settings(cfg)
    links = Integrations({"mqtt": "bad", "home_assistant": {"entities": False}})
    assert links.snapshot()["mqttStatus"] == "Check settings"
    assert links.snapshot()["homeError"]
    assert links.home.controls() == [] and links.mqtt.actions == {}


def test_real_mqtt_client_loopback_only_fixed_actions_and_no_replay():
    # A small loopback fixture speaks the subset used here by the actual Paho client.
    async def packet(reader):
        head = (await reader.readexactly(1))[0]
        size = 0
        for n in range(4):
            b = (await reader.readexactly(1))[0]
            size += (b & 127) << (n * 7)
            if b < 128:
                return head, await reader.readexactly(size)
        raise AssertionError("Bad packet")

    async def run():
        ready = asyncio.Event()
        received = []
        connections = []
        writers = []

        async def serve(reader, writer):
            writers.append(writer)
            try:
                assert (await packet(reader))[0] == 16
                connections.append(True)
                writer.write(b"\x20\x02\x00\x00")
                topics = set()
                for _ in range(2):
                    head, body = await packet(reader)
                    assert head == 0x82
                    topics.add(body[4:-1])
                    writer.write(b"\x90\x03" + body[:2] + b"\x00")
                assert topics == {b"desk/status", b"desk/env"}
                body = b'\x00\x08desk/env{"temp":21.7,"private":"not shared"}'
                writer.write(bytes([0x30, len(body)]) + body)
                await writer.drain()
                if len(connections) == 2:
                    ready.set()
                    received.append(await packet(reader))
                else:
                    received.append(await packet(reader))
            except asyncio.IncompleteReadError:
                pass
            finally:
                writer.close()

        async def until(f):
            async with asyncio.timeout(10):
                while not f():
                    await asyncio.sleep(0.02)

        server = await asyncio.start_server(serve, "127.0.0.1", 0)
        cfg = config()
        cfg["port"] = server.sockets[0].getsockname()[1]
        bridge = Broker(cfg)
        async with server:
            try:
                bridge.start()
                await until(
                    lambda: bridge.snapshot()["sensors"]["Room"]["value"] == "21.7"
                )
                with pytest.raises(KeyError):
                    await bridge.publish("desk/set")
                await bridge.publish("Light on")
                await until(lambda: bridge.status == "Offline")
                assert bridge.snapshot()["sensors"]["Room"]["value"] is None
                with pytest.raises(RuntimeError):
                    await bridge.publish("Light on")
                await asyncio.wait_for(ready.wait(), 10)
                await asyncio.sleep(0.12)
                assert received == [(0x30, b"\x00\x08desk/setON")]
                assert "private" not in str(bridge.snapshot())
            finally:
                await asyncio.to_thread(bridge.stop)
                for writer in writers:
                    writer.close()
            await asyncio.sleep(0.04)
            assert len(received) == 1 or received[1][0] == 0xE0

    asyncio.run(run())


def test_home_state_toggle_refresh_unavailable_and_readonly():
    calls = []

    class Route(BaseHTTPRequestHandler):
        state = "off"

        def do_GET(self):
            assert self.headers["Authorization"] == "Bearer test-only"
            if self.path.endswith("/sensor.unavailable"):
                self.send_error(503)
                return
            body = json.dumps(
                {"state": Route.state, "attributes": {"private": "do not publish"}}
            ).encode()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            assert self.path == "/api/services/homeassistant/toggle"
            calls.append(
                json.loads(self.rfile.read(int(self.headers["content-length"])))
            )
            Route.state = "on"
            self.send_response(200)
            self.end_headers()

        def log_message(self, *args):
            return

    async def run(url):
        home = Home(
            {
                "url": url,
                "token": "test-only",
                "entities": {"Desk": "light.desk", "Reading": "sensor.unavailable"},
            }
        )
        assert home.controls() == ["Desk"]
        async with httpx.AsyncClient(trust_env=False) as client:
            await asyncio.gather(*(home.refresh(client, n) for n in home.entities))
            assert home.states == {"Desk": "off", "Reading": None}
            await home.toggle("Desk")
            assert home.states["Desk"] == "on"
            for bad in ["Reading", "light.desk"]:
                with pytest.raises(ValueError):
                    await home.toggle(bad)
            Route.state = "unavailable"
            await home.refresh(client, "Desk")
            with pytest.raises(ValueError):
                await home.toggle("Desk")
        assert calls == [{"entity_id": "light.desk"}]

    with HTTPServer(("127.0.0.1", 0), Route) as http:
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        try:
            asyncio.run(run(f"http://127.0.0.1:{http.server_port}"))
        finally:
            http.shutdown()
            thread.join(3)
