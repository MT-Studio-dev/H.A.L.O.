"""No URLs, broker topics, commands or credentials are supplied by the phone."""

import asyncio
import logging
import re
import time
from urllib.parse import quote

import httpx
from wakeonlan import send_magic_packet

from .weather import Coordinates, Forecasts

log = logging.getLogger(__name__)


def hardware(node, branch="", result=None):
    if result is None:
        result = {"fans": []}
    label = node.get("Text", "")
    branch = branch + "/" + label.lower()
    match = re.search(r"-?\d+(?:[.,]\d+)?", str(node.get("Value", "")))
    if match:
        number = float(match[0].replace(",", "."))
        if "temperatures" in branch and (
            "cpu package" in branch or "cpu core" in branch or "tctl" in branch
        ):
            result["cpuTemp"] = max(number, result.get("cpuTemp", 0))
        elif "temperatures" in branch and "gpu core" in branch:
            result["gpuTemp"] = number
        elif "/fans/" in branch:
            result["fans"].append({"name": label, "rpm": number})
        elif "load" in branch and ("gpu core" in branch or "gpu d3d 3d" in branch):
            result["gpu"] = number
        elif "frame rate" in branch or label.lower() == "fps":
            result["fps"] = number
    for child in node.get("Children", []):
        hardware(child, branch, result)
    return result


def obs(cfg, action):
    import obsws_python as obsws

    client = obsws.ReqClient(
        host=cfg.get("host", "127.0.0.1"),
        port=cfg.get("port", 4455),
        password=cfg["password"],
        timeout=3,
    )
    try:
        if action == "status":
            return {
                "recording": client.get_record_status().output_active,
                "streaming": client.get_stream_status().output_active,
            }
        {
            "recordStart": client.start_record,
            "recordStop": client.stop_record,
            "streamStart": client.start_stream,
            "streamStop": client.stop_stream,
        }[action]()
    finally:
        client.disconnect()


class Integrations:
    def __init__(self, cfg):
        self.cfg = cfg
        self.data = {"services": {}, "sensors": {}, "home": {}}
        self.hw = {}
        self.forecasts = Forecasts()
        self.place = None
        if cfg.get("weather"):
            try:
                lat, lon = cfg["weather"]
                point = Coordinates(lat=lat, lon=lon)
                self.place = {
                    **point.model_dump(),
                    "name": cfg.get("weather_name") or "Home",
                    "region": cfg.get("weather_region", ""),
                }
            except (TypeError, ValueError):
                self.data["weather"] = None
        self.mqtt = None
        self.ping = None

    def setup_mqtt(self):
        import paho.mqtt.client as mqtt

        cfg = self.cfg["mqtt"]
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        if cfg.get("user"):
            client.username_pw_set(cfg["user"], cfg["password"])
        if cfg.get("tls"):
            client.tls_set()

        def connected(c, _userdata, _flags, code, _properties):
            if not code.is_failure:
                for topic in cfg.get("sensors", {}).values():
                    c.subscribe(topic)

        def message(c, userdata, msg):
            for name, topic in cfg.get("sensors", {}).items():
                if topic == msg.topic:
                    self.data["sensors"][name] = {
                        "value": msg.payload[:128].decode(errors="replace"),
                        "stamp": int(time.time() * 1000),
                    }

        client.on_connect, client.on_message = connected, message
        client.connect_async(cfg["host"], cfg.get("port", 1883))
        client.loop_start()
        self.mqtt = client

    async def run(self):
        cfg = self.cfg
        if cfg.get("mqtt"):
            try:
                self.setup_mqtt()
            except (
                ImportError,
                LookupError,
                OSError,
                RuntimeError,
                TypeError,
                ValueError,
            ) as exc:
                log.warning("MQTT unavailable (%s)", type(exc).__name__)
                self.data["mqttError"] = True
        try:
            async with httpx.AsyncClient(timeout=3, trust_env=False) as http:

                async def poll(key, target, fn, period):
                    while True:
                        try:
                            target[key] = await asyncio.wait_for(fn(), 6)
                        except Exception as exc:  # noqa: BLE001 - isolate third-party adapters and omit secret URLs
                            log.debug(
                                "Service update unavailable (%s)", type(exc).__name__
                            )
                            target[key] = None
                        await asyncio.sleep(period)

                async def health(url):
                    t = time.monotonic()
                    async with http.stream("GET", url) as response:
                        return {
                            "ms": round((time.monotonic() - t) * 1000),
                            "code": response.status_code,
                        }

                async def weather():
                    # Keep the compact summary for paired displays still running v0.1.
                    result = await self.forecasts.get(
                        Coordinates(lat=self.place["lat"], lon=self.place["lon"])
                    )
                    if not result or result.get("stale"):
                        return None
                    days = result["daily"][:3]
                    return {
                        "now": result["now"],
                        "days": {
                            "time": [d["date"] for d in days],
                            "temperature_2m_max": [d["max"] for d in days],
                            "temperature_2m_min": [d["min"] for d in days],
                        },
                    }

                async def github():
                    repo = cfg["github"]
                    headers = (
                        {"Authorization": "Bearer " + cfg["github_token"]}
                        if cfg.get("github_token")
                        else {}
                    )
                    base = "https://api.github.com/repos/" + quote(repo, safe="/")
                    res = (
                        (await http.get(base, headers=headers))
                        .raise_for_status()
                        .json()
                    )
                    events = (
                        (await http.get(base + "/events?per_page=4", headers=headers))
                        .raise_for_status()
                        .json()
                    )
                    return {
                        "name": repo,
                        "issues": res["open_issues_count"],
                        "stars": res["stargazers_count"],
                        "events": [
                            e["actor"]["login"]
                            + " · "
                            + e["type"].removesuffix("Event")
                            for e in events
                        ],
                    }

                async def sensors():
                    response = await http.get(cfg["hardware_url"])
                    return hardware(response.raise_for_status().json())

                async def latency():
                    start = time.monotonic()
                    _, writer = await asyncio.open_connection(*cfg["ping_host"])
                    writer.close()
                    return round((time.monotonic() - start) * 1000, 1)

                async def home(entity):
                    ha = cfg["home_assistant"]
                    r = await http.get(
                        ha["url"].rstrip("/") + "/api/states/" + quote(entity),
                        headers={"Authorization": "Bearer " + ha["token"]},
                    )
                    return r.raise_for_status().json()["state"]

                jobs = [
                    poll(n, self.data["services"], lambda url=url: health(url), 15)
                    for n, url in cfg.get("services", {}).items()
                ]
                for key, func, delay in [
                    ("github", github, 300),
                    ("obs", lambda: asyncio.to_thread(obs, cfg["obs"], "status"), 10),
                ]:
                    if cfg.get(key):
                        jobs.append(poll(key, self.data, func, delay))
                if self.place:
                    jobs.append(poll("weather", self.data, weather, 300))
                if cfg.get("hardware_url"):
                    jobs.append(poll("values", self.hw, sensors, 3))
                if cfg.get("ping_host"):
                    jobs.append(poll("ping", self.hw, latency, 10))
                if cfg.get("home_assistant"):
                    for name, entity in cfg["home_assistant"]["entities"].items():
                        jobs.append(
                            poll(name, self.data["home"], lambda e=entity: home(e), 10)
                        )
                if jobs:
                    await asyncio.gather(*jobs)
        finally:
            if self.mqtt:
                self.mqtt.disconnect()
                self.mqtt.loop_stop()

    async def command(self, action, value):
        if action == "wake":
            item = self.cfg["wake"][value]
            send_magic_packet(item["mac"], ip_address=item["broadcast"])
        elif action == "obs":
            await asyncio.to_thread(obs, self.cfg["obs"], value)
        elif action == "home":
            ha = self.cfg["home_assistant"]
            entity = ha["entities"][value]
            if entity.split(".")[0] not in ("light", "switch", "fan", "input_boolean"):
                raise ValueError()
            async with httpx.AsyncClient(timeout=4, trust_env=False) as http:
                resp = await http.post(
                    ha["url"].rstrip("/") + "/api/services/homeassistant/toggle",
                    json={"entity_id": entity},
                    headers={"Authorization": "Bearer " + ha["token"]},
                )
                resp.raise_for_status()
        elif action == "mqtt":
            item = self.cfg["mqtt"]["actions"][value]
            if not self.mqtt or not self.mqtt.is_connected():
                raise RuntimeError()
            result = self.mqtt.publish(item["topic"], item["payload"], qos=0)
            if result.rc != 0:
                raise RuntimeError()
            await asyncio.to_thread(result.wait_for_publish, 2)
            if not result.is_published():
                raise RuntimeError()
        else:
            raise ValueError()
