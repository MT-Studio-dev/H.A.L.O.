"""No URLs, broker topics, commands or credentials are supplied by the phone."""

import asyncio
import logging
import time

import httpx
from wakeonlan import send_magic_packet

from .agenda import watch_agenda
from .devices import Broker, Home
from .obs import obs
from .pcs import watch_pcs
from .sensors import LIBRE, fps_file_sample, hardware, local_hardware
from .weather import Coordinates, Forecasts
from .workspace import watch_workspace

log = logging.getLogger(__name__)


class Integrations:
    def __init__(self, cfg):
        self.cfg = cfg
        self.data = {"services": {}, "sensors": {}, "home": {}}
        self.hw = {}
        self.fps_status = self.hint = ""
        self.providers = frozenset()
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
        self.mqtt = Broker(cfg["mqtt"]) if cfg.get("mqtt") else None
        self.home = Home(cfg["home_assistant"]) if cfg.get("home_assistant") else None
        if self.home:
            self.data["home"] = self.home.states
            if self.home.status:
                self.data["homeError"] = True

    def snapshot(self):
        return {**self.data, **self.mqtt.snapshot()} if self.mqtt else self.data

    async def run(self):
        cfg = self.cfg
        if self.mqtt:
            try:
                self.mqtt.start()
            except Exception as exc:  # noqa: BLE001 - isolate optional broker startup
                log.warning("MQTT unavailable (%s)", type(exc).__name__)
                self.mqtt.state("Check settings")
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

                async def sensors():
                    response = await http.get(cfg["hardware_url"])
                    return hardware(response.raise_for_status().json())

                async def local_sensors():
                    if not self.providers:
                        self.hint = ""
                        return {}
                    found = await asyncio.to_thread(local_hardware, self.providers)
                    if "librehardwaremonitor.exe" in self.providers and not found:
                        # Since version 0.9.5 it only answers through its own web server.
                        try:
                            answer = await http.get(LIBRE)
                            found = hardware(answer.raise_for_status().json())
                        except (httpx.HTTPError, ValueError, AttributeError):
                            self.hint = (
                                "LibreHardwareMonitor is running. In its window choose "
                                "Options → Remote Web Server → Run."
                            )
                            return {}
                    self.hint = ""
                    return found

                async def fps():
                    file = cfg.get("fps_file")
                    if not file:
                        return None
                    value, status = await asyncio.to_thread(fps_file_sample, file)
                    if file != cfg.get("fps_file"):
                        return None
                    self.fps_status = status
                    return value

                async def latency():
                    start = time.monotonic()
                    _, writer = await asyncio.open_connection(*cfg["ping_host"])
                    writer.close()
                    return round((time.monotonic() - start) * 1000, 1)

                jobs = [
                    watch_workspace(cfg, self.data, http),
                    watch_agenda(cfg, self.data),
                    watch_pcs(cfg, self.data),
                ]
                if cfg.get("obs"):
                    jobs.append(
                        poll(
                            "obs",
                            self.data,
                            lambda: asyncio.to_thread(obs, cfg["obs"], "status"),
                            10,
                        )
                    )
                if self.place:
                    jobs.append(poll("weather", self.data, weather, 300))
                jobs.append(poll("local", self.hw, local_sensors, 6))
                jobs.append(poll("fps", self.hw, fps, 2))
                if cfg.get("hardware_url"):
                    jobs.append(poll("values", self.hw, sensors, 3))
                if cfg.get("ping_host"):
                    jobs.append(poll("ping", self.hw, latency, 10))
                if self.home:
                    jobs.extend(
                        self.home.watch(http, name) for name in self.home.entities
                    )
                if jobs:
                    await asyncio.gather(*jobs)
        finally:
            if self.mqtt:
                await asyncio.to_thread(self.mqtt.stop)

    async def command(self, action, value):
        if action == "wake":
            item = self.cfg["wake"][value]
            send_magic_packet(item["mac"], ip_address=item["broadcast"])
        elif action == "obs":
            await asyncio.to_thread(obs, self.cfg["obs"], value)
        elif action == "home" and self.home:
            await self.home.toggle(value)
        elif action == "mqtt" and self.mqtt:
            await self.mqtt.publish(value)
        else:
            raise ValueError()
