"""PC-configured devices. Publish only display labels, sensor values and availability."""

import asyncio
import json
import math
import re
import threading
import time

import httpx

from .workspace import workspace_settings


def labels(items):
    if (
        not isinstance(items, dict)
        or len(items) > 64
        or any(
            not isinstance(name, str)
            or not 1 <= len(name.strip()) <= 52
            or not name.isprintable()
            for name in items
        )
    ):
        raise ValueError("Use up to 64 unique device names of 1–52 characters.")
    return items


def topic(value):
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= 256
        or not value.isprintable()
        or any(c in value for c in "#+")
    ):
        raise ValueError("Use an exact MQTT topic without wildcards.")
    return value


def mqtt_settings(cfg):
    if (
        not isinstance(cfg, dict)
        or not isinstance(cfg.get("host"), str)
        or not cfg["host"].strip()
        or any(c in cfg["host"] for c in "/@ \t\r\n")
    ):
        raise ValueError("Enter the broker host without a URL.")
    port = cfg.get("port", 8883 if cfg.get("tls") else 1883)
    if (
        type(port) is not int
        or not 1 <= port <= 65535
        or type(cfg.get("tls", False)) is not bool
    ):
        raise ValueError("Check the MQTT port and TLS setting.")
    if any(not isinstance(cfg.get(k, ""), str) for k in ("user", "password")):
        raise ValueError("Check MQTT credentials.")
    sensors = {}
    for name, raw in labels(cfg.get("sensors", {})).items():
        value = {"topic": raw} if isinstance(raw, str) else raw
        if not isinstance(value, dict):
            raise TypeError("Check the MQTT sensor settings.")
        field = value.get("field", "")
        unit = value.get("unit", "")
        age = value.get("stale_after", 90)
        if (
            not isinstance(field, str)
            or len(field) > 80
            or not isinstance(unit, str)
            or len(unit) > 14
            or type(age) is not int
            or not 5 <= age <= 86400
        ):
            raise ValueError(
                "Check sensor field, unit and stale_after (5–86400 seconds)."
            )
        sensors[name] = (topic(value.get("topic")), field, unit, age)
    actions = {}
    for name, raw in labels(cfg.get("actions", {})).items():
        if (
            not isinstance(raw, dict)
            or not isinstance(raw.get("payload"), str)
            or len(raw["payload"].encode()) > 1024
        ):
            raise ValueError("Use a fixed MQTT text payload up to 1024 bytes.")
        actions[name] = (topic(raw.get("topic")), raw["payload"])
    return sensors, actions, port


def sensor_value(payload, field):
    if len(payload) > 4096:
        return None
    try:
        value = payload.decode().strip()
        if field:
            value = json.loads(value)[field]
        if type(value) not in (bool, int, float, str) or (
            isinstance(value, float) and not math.isfinite(value)
        ):
            return None
        value = str(value).strip()
        return value if 0 < len(value) <= 128 and value.isprintable() else None
    except (ValueError, LookupError, TypeError, RecursionError):
        return None


class Broker:
    def __init__(self, cfg):
        self.cfg = cfg
        self.client = None
        self.lock = threading.Lock()
        self.readings = {}
        self.status = "Connecting"
        self.sensors = {}
        self.actions = {}
        try:
            self.sensors, self.actions, self.port = mqtt_settings(cfg)
        except (ValueError, TypeError):
            self.status = "Check settings"

    def state(self, status):
        with self.lock:
            self.status = status
            self.readings.clear()

    def start(self):
        if self.status == "Check settings":
            return
        import paho.mqtt.client as mqtt

        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        if self.cfg.get("user"):
            client.username_pw_set(self.cfg["user"], self.cfg.get("password"))
        if self.cfg.get("tls"):
            client.tls_set()

        def connected(c, _userdata, _flags, code, _properties):
            if code.is_failure:
                self.state("Offline")
                return
            self.state("Connected")
            for name in dict.fromkeys(s[0] for s in self.sensors.values()):
                c.subscribe(name)

        def subscribed(_c, _userdata, _mid, codes, _props):
            if any(code.is_failure for code in codes):
                self.state("Subscription denied")

        client.on_connect = connected
        client.on_subscribe = subscribed
        client.on_disconnect = lambda *_args: self.state("Offline")
        client.on_connect_fail = lambda *_args: self.state("Offline")
        client.on_message = lambda _c, _data, msg: self.receive(
            msg.topic, msg.payload, msg.retain
        )
        client.reconnect_delay_set(min_delay=1, max_delay=30)
        client.connect_async(self.cfg["host"], self.port, keepalive=20)
        self.client = client
        client.loop_start()

    def receive(self, name, payload, retained=False):
        for key, (channel, field, _, _) in self.sensors.items():
            if channel != name:
                continue
            value = sensor_value(payload, field)
            with self.lock:
                self.readings[key] = (value, time.monotonic(), retained)

    def snapshot(self):
        with self.lock:
            available = self.status in ("Connected", "Subscription denied")
            now = time.monotonic()
            result = {}
            for name, (_, _, unit, limit) in self.sensors.items():
                sample = self.readings.get(name)
                state = "Waiting" if available else "Offline"
                age = None
                value = None
                if sample and available:
                    raw, when, retained = sample
                    age = max(0, int(now - when))
                    if raw is None:
                        state = "Invalid data"
                    elif retained:
                        state = "Retained"
                    elif age >= limit:
                        state = "Stale"
                    else:
                        state = "Live"
                        value = raw
                result[name] = {
                    "value": value,
                    "unit": unit,
                    "age": age,
                    "state": state,
                }
            return {"mqttStatus": self.status, "sensors": result}

    async def publish(self, name):
        channel, payload = self.actions[name]
        client = self.client
        if not client or not client.is_connected() or self.status != "Connected":
            raise RuntimeError()
        result = client.publish(channel, payload, qos=0, retain=False)
        if result.rc != 0:
            raise RuntimeError()
        await asyncio.to_thread(result.wait_for_publish, 2)
        if not result.is_published():
            raise RuntimeError()

    def stop(self):
        if self.client:
            self.client.disconnect()
            self.client.loop_stop()
        self.state("Offline")


def home_settings(cfg):
    if (
        not isinstance(cfg, dict)
        or not isinstance(cfg.get("url"), str)
        or not isinstance(cfg.get("token"), str)
        or not cfg["token"].strip()
        or "?" in cfg["url"]
    ):
        raise ValueError("Enter the Home Assistant base URL and token.")
    workspace_settings({"Home Assistant": cfg["url"]}, "")
    entities = labels(cfg.get("entities", {}))
    if any(
        not isinstance(v, str) or not re.fullmatch(r"[a-z0-9_]+\.[a-z0-9_]+", v)
        for v in entities.values()
    ):
        raise ValueError("Use Home Assistant entity IDs such as light.desk.")
    return entities


class Home:
    def __init__(self, cfg):
        self.states = {}
        self.entities = {}
        self.locked = set()
        self.versions = {}
        self.status = None
        try:
            self.entities = home_settings(cfg)
        except ValueError:
            self.status = "Check settings"
            return
        self.url = cfg["url"].strip().rstrip("/")
        self.headers = {"Authorization": "Bearer " + cfg["token"]}
        self.states = dict.fromkeys(self.entities)

    def controls(self):
        return [
            n
            for n, v in self.entities.items()
            if v.split(".")[0] in ("switch", "light", "fan", "input_boolean")
        ]

    async def refresh(self, http, name):
        version = self.versions.get(name, 0)
        state = None
        try:
            async with asyncio.timeout(5):
                r = await http.get(
                    self.url + "/api/states/" + self.entities[name],
                    headers=self.headers,
                    follow_redirects=False,
                )
                raw = r.raise_for_status().json()["state"]
                if (
                    isinstance(raw, str)
                    and raw.isprintable()
                    and 1 <= len(raw) <= 128
                    and raw not in ("unknown", "unavailable")
                ):
                    state = raw
        except (
            httpx.HTTPError,
            TimeoutError,
            KeyError,
            TypeError,
            ValueError,
            RecursionError,
        ):
            state = None
        if self.versions.get(name, 0) == version:
            self.states[name] = state

    async def watch(self, http, name):
        while True:
            if name not in self.locked:
                await self.refresh(http, name)
            await asyncio.sleep(10)

    async def toggle(self, name):
        if (
            name not in self.controls()
            or name in self.locked
            or self.states[name] not in ("on", "off")
        ):
            raise ValueError()
        self.locked.add(name)
        self.versions[name] = self.versions.get(name, 0) + 1
        self.states[name] = None
        try:
            async with httpx.AsyncClient(timeout=3, trust_env=False) as http:
                async with asyncio.timeout(4):
                    response = await http.post(
                        self.url + "/api/services/homeassistant/toggle",
                        json={"entity_id": self.entities[name]},
                        headers=self.headers,
                        follow_redirects=False,
                    )
                    response.raise_for_status()
                await self.refresh(http, name)
        finally:
            self.locked.discard(name)
