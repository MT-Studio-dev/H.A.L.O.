import asyncio
import contextlib
import logging
import re
import secrets
import time
from collections import deque
from contextlib import asynccontextmanager
from typing import Literal
from urllib.parse import unquote

import httpx
from fastapi import (
    Depends,
    FastAPI,
    HTTPException,
    Request,
    Response,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.requests import ClientDisconnect

from . import VERSION, weather, windows
from .frameview import FrameView
from .integrations import Integrations
from .pcs import READINGS
from .store import ROOT, SESSION_SECONDS, WATCH
from .telemetry import Monitor, safe

API = "/api/v1"
POWER = {"sleep", "shutdown", "restart"}
CONTROL = {
    "mute",
    "mic",
    "volume",
    "brightness",
    "output",
    "launch",
    "lock",
    "play",
    "prev",
    "next",
}
LINKS = {"home", "wake", "obs", "mqtt"}
MAX_FILE = 32 * 1024 * 1024
# Large bodies take long to check, and meanwhile no phone gets readings.
LIMITS = {API + "/upload": MAX_FILE, API + "/clipboard": 90000}
log = logging.getLogger(__name__)
diary = logging.getLogger("agent.connection")


class Pair(BaseModel):
    code: str = Field(pattern="^[0-9]{8}$")
    name: str = Field(min_length=1, max_length=40)
    pc: bool = False


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Display(Strict):
    width: int = Field(ge=1, le=32768)
    height: int = Field(ge=1, le=32768)
    fits: bool
    weather: bool


class Standby(Strict):
    standby: bool


class Widget(Strict):
    id: str = Field(max_length=20)
    wide: bool


class Step(Strict):
    key: Literal["launch", "output", "volume", "mute"]
    value: bool | int | str


class Macro(Strict):
    name: str = Field(max_length=28)
    steps: list[Step] = Field(max_length=8)
    profile: str = Field(max_length=20)


class Look(Strict):
    """How a display is set up. The page checks each value again before it uses one."""

    theme: str = Field(max_length=20)
    night: str = Field(max_length=20)
    automatic: bool
    start: str = Field(alias="from", max_length=5)
    end: str = Field(alias="to", max_length=5)
    accent: str = Field(max_length=7)
    layouts: dict[str, list[Widget]]
    hour24: bool
    awake: bool
    idle: int
    shift: bool
    # The open page of an older version does not send it, and then it is not saved either.
    motion: bool = True
    refresh: int
    alert: int
    showWeather: bool
    fahrenheit: bool
    macros: list[Macro]
    shortcuts: list[str] | None


class Action(Strict):
    value: bool | int | str | None = None
    confirm: str = Field(default="", max_length=128)


def check(value, detail="Invalid action or parameter", code=400):
    if not value:
        raise HTTPException(code, detail)


def allowed_path(folder, name):
    check(
        0 < len(name) <= 140
        and not re.search(r'[\x00-\x1f\\/:*?"<>|]', name)
        and not name.startswith(".")
        and not name.endswith((".", " "))
    )
    path = folder / name
    check(
        not path.is_reserved()
        and not path.is_symlink()
        and path.resolve().parent == folder.resolve()
    )
    return path


async def winrt(fn, *args):
    # Handle WinRT on a worker, off the tray's UI thread.
    return await asyncio.to_thread(lambda: asyncio.run(asyncio.wait_for(fn(*args), 3)))


HISTORY_KEYS = (
    "time",
    "cpu",
    "gpu",
    "ram",
    "gpuTemp",
    "cpuTemp",
    "up",
    "down",
    "disk",
    "fps",
    "vramLoad",
    "battery",
    "gpuPower",
    "fanRpm",
    "cpuClock",
    "gpuClock",
)


def add_fans(values, fans, source):
    """Add fans that earlier sources did not report. Several sources can list one fan."""
    known = values.get("fans") or []
    names = {f["name"].casefold() for f in known}
    has_gpu = any(name.startswith("gpu") for name in names)
    new = [
        f
        for f in fans
        if f["name"].casefold() not in names
        and not (has_gpu and f["name"].casefold().startswith("gpu"))
    ]
    if new:
        values["fanSource"] = f"{values['fanSource']} + {source}" if known else source
        values["fans"] = known + new


def merge_hardware(values, hw):
    # RPM and fan duty percentage are different measurements. Keep them distinct.
    if values.get("fans"):
        values.setdefault("fanSource", "NVIDIA driver")
    sources = (
        ("local", "Hardware Monitor"),
        ("values", "Hardware feed"),
        ("frameview", "NVIDIA FrameView"),
    )
    for key, label in sources:
        for name, value in (hw.get(key) or {}).items():
            if name == "fpsApp":
                continue
            if name == "fans":
                add_fans(values, value or [], label)
                continue
            if values.get(name) is None or name == "cpuClock":
                values[name] = value
                if name == "cpuTemp":
                    values["cpuTempSource"] = label
                if name == "fps":
                    values["fpsSource"] = label
                    if hw[key].get("fpsApp"):
                        values["fpsApp"] = hw[key]["fpsApp"]
    asus = hw.get("asus") or {}
    if asus.get("fans"):
        fans = {f["name"]: f for f in values.get("fans", [])}
        fans.update({f["name"]: f for f in asus["fans"]})
        values["fans"] = list(fans.values())
        values["fanSource"] = (
            "ASUS WMI"
            if len(fans) == len(asus["fans"])
            else "ASUS WMI + " + values["fanSource"]
        )
    if values.get("fans"):
        values["fanRpm"] = max(f["rpm"] for f in values["fans"])
    if hw.get("fps") is not None:
        values.update(fps=hw["fps"], fpsSource="FPS file")
        values.pop("fpsApp", None)
    values["ping"] = hw.get("ping")
    return values


class Live:
    def __init__(self, cfg):
        self.cfg = cfg
        self.apps = windows.applications(cfg)
        self.monitor = Monitor(cfg)
        self.links = Integrations(cfg)
        self.frameview = FrameView()
        self.asus = {}
        self.values = {}
        self.stamp = 0
        self.history = deque(maxlen=180)
        self.event = asyncio.Condition()
        self.media = None
        self.audio = {}
        self.displays = {}
        self.phone_seen = float("-inf")  # When a phone last showed the dock.
        self.resting = set()  # Phones that only show the standby clock.
        self.watchers = set()  # Addresses of other PCs, which are not phones.

    async def scan_details(self):
        # Keep slow drive and process lookups off the two-second sampling loop.
        previous = time.monotonic()
        while True:
            start = time.monotonic()
            try:
                await asyncio.to_thread(self.monitor.scan, max(0.01, start - previous))
                previous = start
                self.links.providers = self.monitor.running_sensors
            except Exception:
                log.exception("PC detail scan failed")
            await asyncio.sleep(max(1, 6 - (time.monotonic() - start)))

    async def collect(self):
        while True:
            start = time.monotonic()
            try:
                values = await asyncio.to_thread(self.monitor.sample, False)
                merge_hardware(
                    values,
                    {
                        **self.links.hw,
                        "asus": self.asus,
                        "frameview": self.frameview.readings(),
                    },
                )
                self.history.append({key: values.get(key) for key in HISTORY_KEYS})
                self.values = values
                self.stamp = time.monotonic()
                async with self.event:
                    self.event.notify_all()
            except Exception:
                log.exception("Sample failed")
            await asyncio.sleep(max(0.1, 2 - (time.monotonic() - start)))

    async def player(self):
        while True:
            self.audio = await asyncio.to_thread(safe, windows.audio, {})
            try:
                self.media = await winrt(windows.now_playing)
            except Exception:
                log.debug("Media session unavailable", exc_info=True)
                self.media = None
            await asyncio.sleep(2)

    def snapshot(self, device, initial):
        data = {**self.values, "audio": self.audio, "media": self.media}
        if initial:
            data["history"] = list(self.history)
        if "integrations" in device["grants"]:
            data["links"] = self.links.snapshot()
        return data


def make_app(store, origin, live=None, also=(), elsewhere=()):
    """Serve one app under each link. Every link keeps its own cookie and pairing."""
    secure = origin.startswith("https://")
    cookie = "__Host-halo" if secure else "halo_local"
    origins = {link.split("://")[1]: link for link in (origin, *also)}
    live = live or Live(store.cfg)
    cfg = store.cfg
    challenges = {}
    active = set()

    @asynccontextmanager
    async def lifespan(app):
        tasks = [
            asyncio.create_task(job())
            for job in (
                live.collect,
                live.scan_details,
                live.player,
                live.links.run,
                live.frameview.run,
            )
        ]
        try:
            yield
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.live = live

    @app.middleware("http")
    async def boundary(request: Request, call_next):
        h = request.headers
        here = origins.get(h.get("host"))
        if not here or (h.get("origin") and h["origin"] != here):
            return Response(status_code=403)
        if request.method not in ("GET", "HEAD"):
            if h.get("origin") != here or h.get("x-halo") != "dock":
                return Response(status_code=403)
            size = h.get("content-length", "")
            limit = LIMITS.get(request.url.path, 20000)
            if not size.isdigit() or int(size) > limit or h.get("transfer-encoding"):
                return Response(status_code=413)
        response = await call_next(request)
        response.headers.update(
            {
                "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self' "
                + here.replace("http", "ws", 1),
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "Cache-Control": "no-store"
                if request.url.path.startswith("/api/")
                else "no-cache",
            }
        )
        return response

    def session(request: Request):
        device = store.device(request.cookies.get(cookie))
        check(device, "Pair this device again", 401)
        return device

    anyone = Depends(session)

    def require(device=anyone):
        check(device["grants"] != WATCH, "Another PC may only watch this one", 403)
        return device

    def permission(device, grant):
        check(grant in device["grants"], "Permission not granted on this PC", 403)

    def fresh():
        check(time.monotonic() - live.stamp < 6, "Waiting for fresh PC data", 503)

    @app.post(API + "/pair")
    def pair(body: Pair, response: Response, request: Request):
        check(
            store.rate("pair:" + request.client.host, 6, 60)
            and store.rate("pair", 30, 180),
            "Too many attempts. Wait a minute.",
            429,
        )
        check(body.name.strip(), "Enter a device name")
        token = store.redeem(body.code, body.name.strip(), body.pc)
        check(token, "Incorrect or expired code", 401)
        response.set_cookie(
            cookie,
            token,
            httponly=True,
            secure=secure,
            samesite="strict",
            max_age=SESSION_SECONDS,
        )
        return {"ok": True, "host": live.monitor.host}

    paired = Depends(require)

    def watcher(request: Request):
        # It keeps asking after its session has ended, so remember it in any case.
        live.watchers.add(request.client.host)
        return session(request)

    @app.get(API + "/summary", dependencies=[Depends(watcher)])
    def summary():
        """All that another PC may show of this one. No process, app or media names."""
        fresh()
        return {key: live.values.get(key) for key in READINGS}

    @app.post(API + "/forget")
    def forget(response: Response, device=anyone):
        store.revoke(device["id"])
        response.delete_cookie(cookie, secure=secure, httponly=True, samesite="strict")
        return {"ok": True}

    @app.get(API + "/status")
    def status(device=paired):
        result = {
            "device": device,
            "version": VERSION,
            # For the phone's offline screen, when this link stops working.
            "links": [*origins.values(), *elsewhere] if secure else [],
            "apps": [],
            "outputs": {},
            "wake": [],
            "home": [],
            "mqtt": [],
            "obs": False,
            # Whether this PC has anything that could tell the frame rate of a game.
            "fps": live.frameview.available or bool(cfg.get("fps_file")),
        }
        if "control" in device["grants"]:
            result.update(apps=list(live.apps), outputs=safe(windows.outputs, {}))
        if "integrations" in device["grants"]:
            result.update(
                weatherPlace=live.links.place,
                obs=bool(cfg.get("obs")),
                wake=list(cfg.get("wake") or {}),
                mqtt=list(live.links.mqtt.actions) if live.links.mqtt else [],
                home=live.links.home.controls() if live.links.home else [],
            )
        return result

    @app.get(API + "/connection")
    def connection(device=paired):
        check(store.rate("check:" + device["id"], 15, 60), "Try again shortly", 429)
        age = time.monotonic() - live.stamp if live.stamp else None
        return {
            "version": VERSION,
            "sampleAgeMs": round(age * 1000) if age is not None else None,
            "secure": secure,
        }

    def weather_access(device=paired):
        permission(device, "integrations")
        check(
            store.rate("weather:" + device["id"], 20, 60),
            "Wait a minute before trying again",
            429,
        )

    @app.post(API + "/weather/places", dependencies=[Depends(weather_access)])
    async def places(query: weather.CitySearch):
        try:
            return await asyncio.wait_for(weather.search(query.name), 7)
        except (httpx.HTTPError, ValueError, KeyError, TypeError, TimeoutError):
            raise HTTPException(
                503, "City search unavailable. Check the PC's internet connection."
            )

    @app.post(API + "/weather/forecast", dependencies=[Depends(weather_access)])
    async def forecast(location: weather.Coordinates):
        result = await live.links.forecasts.get(location)
        check(result, "Forecast unavailable. Try again shortly.", 503)
        return result

    @app.post(API + "/display")
    def screen_status(screen: Display, device=paired):
        check(
            store.rate("display:" + device["id"], 30, 60),
            "Wait before checking again",
            429,
        )
        live.displays[device["id"]] = (screen, time.monotonic())
        return {"ok": True}

    @app.post(API + "/standby")
    def rest(state: Standby, device=paired):
        """A phone that only shows the clock does not need the PC."""
        if state.standby:
            live.resting.add(device["id"])
        else:
            live.resting.discard(device["id"])
        return {"ok": True}

    async def content(request: Request):
        try:
            return await request.body()
        except ClientDisconnect:
            # Nobody is left to answer, and this is no error that belongs in the log.
            raise HTTPException(400, "Incomplete request")

    unchecked = Depends(content)

    @app.post(API + "/layout")
    def save_layout(device=paired, body=unchecked):
        check(store.rate("layout:" + device["id"], 30, 60), "Try again shortly", 429)
        try:
            look = Look.model_validate_json(body)
        except ValidationError:
            raise HTTPException(422, "Invalid layout")
        # Another phone could copy these and has more rights. Leave them out instead of
        # emptying them, so that copying this look does not wipe the ones of that phone.
        hidden = None if "control" in device["grants"] else {"macros", "shortcuts"}
        text = look.model_dump_json(by_alias=True, exclude=hidden, exclude_unset=True)
        store.save_look(device, text)
        return {"ok": True}

    @app.get(API + "/layouts")
    def layouts(device=paired):
        return store.looks(device)

    @app.get(API + "/metrics")
    async def metrics(device=paired):
        fresh()
        return live.snapshot(device, True)

    @app.websocket(API + "/live")
    async def socket(ws: WebSocket):
        token = ws.cookies.get(cookie)
        here = origins.get(ws.headers.get("host"))
        device = store.device(token)
        if not here or ws.headers.get("origin") != here or not device:
            await ws.close(code=4401)
            return
        if device["grants"] == WATCH:
            await ws.close(code=4403)
            return
        await ws.accept()
        sent, began, name = 0, time.monotonic(), device["id"][-6:].upper()
        diary.info("Dock %s connected through %s", name, here)
        # A browser on this PC is not a phone. Tailscale passes phones on from this PC.
        address = ws.client.host
        phone = address != ws.scope["server"][0] or secure and address == "127.0.0.1"
        try:
            while True:
                device = store.device(token)
                if not device:
                    await ws.close(code=4401)
                    return
                if live.stamp > sent and time.monotonic() - live.stamp < 6:
                    data = live.snapshot(device, not sent)
                    data["grants"] = device["grants"]
                    sent = live.stamp
                    await asyncio.wait_for(ws.send_json(data), 4)
                    if phone and device["id"] not in live.resting:
                        live.phone_seen = time.monotonic()
                async with live.event:
                    with contextlib.suppress(asyncio.TimeoutError):
                        await asyncio.wait_for(live.event.wait(), 3)
        except (TimeoutError, WebSocketDisconnect, OSError, RuntimeError):
            pass
        finally:
            diary.info("Dock %s left after %d s", name, time.monotonic() - began)

    @app.post(API + "/prepare/{key}")
    def prepare(key: str, device=paired):
        permission(device, "power")
        check(key in POWER)
        fresh()
        nonce = secrets.token_urlsafe(24)
        uid = device["id"]
        challenges[uid] = (key, nonce, time.monotonic() + 20, store.access_changes[uid])
        return {"nonce": nonce}

    @app.post(API + "/actions/{key}")
    async def perform(key: str, body: Action, device=paired):
        check(key in POWER | CONTROL | LINKS, "Unknown action", 404)
        grant = (
            "power" if key in POWER else "integrations" if key in LINKS else "control"
        )
        permission(device, grant)
        fresh()
        uid = device["id"]
        check(store.rate("action:" + uid, 30, 10), "Slow down and try again", 429)
        check(uid not in active, "Another action is in progress", 409)
        value = body.value
        if key in POWER:
            item = challenges.pop(uid, None)
            check(
                item
                and key == item[0]
                and body.confirm == item[1]
                and time.monotonic() < item[2]
                and item[3] == store.access_changes[uid],
                "Confirm again on your device",
                409,
            )
        if key in ("volume", "brightness"):
            check(type(value) is int and 0 <= value <= 100)
        elif key in ("mic", "mute"):
            check(type(value) is bool)
        elif key in ("launch", "output") or key in LINKS:
            check(isinstance(value, str) and len(value) <= 256)
            if key == "launch":
                check(value in live.apps)
            if key == "obs":
                check(
                    cfg.get("obs")
                    and value
                    in {"recordStart", "recordStop", "streamStart", "streamStop"}
                )
        else:
            check(value is None)
        active.add(uid)
        try:
            if key in LINKS:
                await live.links.command(key, value)
            elif key in ("prev", "play", "next"):
                await winrt(windows.media_control, key)
            else:
                await asyncio.to_thread(windows.command, key, value, live.apps)
            if key in ("volume", "mute", "mic", "output"):
                live.audio = await asyncio.to_thread(safe, windows.audio, {})
        except Exception as exc:  # noqa: BLE001 - reject driver and adapter errors without leaking secrets
            log.debug("Action unavailable (%s)", type(exc).__name__)
            store.audit(device, key, "unavailable")
            raise HTTPException(
                409, "Action unavailable. Check the device or integration on your PC."
            )
        finally:
            active.discard(uid)
        store.audit(device, key, "ok")
        return {"ok": True, "audio": live.audio}

    def sharing(device=paired):
        permission(device, "share")
        fresh()
        check(
            store.rate("share:" + device["id"], 12, 60), "Transfer limit reached", 429
        )
        return device

    shared = Depends(sharing)

    @app.post(API + "/clipboard")
    def clipboard(body: Action, device=shared):
        value = body.value
        check(value is None or isinstance(value, str) and len(value) <= 20000)
        try:
            text = windows.clip(value)
        except (OSError, ValueError, TypeError, windows.clipboard.error) as exc:
            log.debug("Clipboard unavailable (%s)", type(exc).__name__)
            raise HTTPException(409, "Clipboard busy or no text available")
        store.audit(
            device, "clipboard read" if value is None else "clipboard write", "ok"
        )
        return {"text": text}

    @app.post(API + "/capture")
    def capture(device=shared):
        try:
            data = windows.capture()
        except (OSError, ValueError) as exc:
            log.debug("Screenshot unavailable (%s)", type(exc).__name__)
            store.audit(device, "screenshot", "unavailable")
            raise HTTPException(
                409, "Screenshot unavailable. Unlock the PC and try again."
            )
        store.audit(device, "screenshot", "ok")
        return Response(data, media_type="image/jpeg")

    @app.post(API + "/upload")
    async def upload(request: Request, device=shared):
        name = unquote(request.headers.get("x-name", ""))
        folder = store.folder / "Inbox"
        dest = allowed_path(folder, name)
        check(
            dest.suffix.lower()
            in {
                ".jpg",
                ".png",
                ".jpeg",
                ".webp",
                ".heic",
                ".mov",
                ".mp4",
                ".m4a",
                ".wav",
                ".mp3",
                ".txt",
                ".pdf",
                ".json",
                ".csv",
                ".zip",
                ".docx",
                ".xlsx",
                ".pptx",
            },
            "Unsupported file type",
        )
        check(
            sum(p.stat().st_size for p in folder.iterdir() if p.is_file()) < 1024**3,
            "Empty the PC inbox first",
            409,
        )
        data = await content(request)
        check(0 < len(data) <= MAX_FILE)
        try:
            with dest.open("xb") as f:
                f.write(data)
        except FileExistsError:
            raise HTTPException(409, "A file with this name is already in Inbox")
        store.audit(device, "upload", "ok")
        return {"ok": True}

    @app.get(API + "/files")
    def files(device=shared):
        return [
            p.name
            for p in (store.folder / "Outbox").iterdir()
            if p.is_file() and not p.is_symlink() and not p.name.startswith(".")
        ]

    @app.get(API + "/download")
    def download(name: str, device=shared):
        path = allowed_path(store.folder / "Outbox", name)
        check(path.is_file(), "No longer shared", 404)
        store.audit(device, "download", "ok")
        return FileResponse(
            path, filename=path.name, media_type="application/octet-stream"
        )

    app.mount("/", StaticFiles(directory=ROOT / "dist", html=True), name="dashboard")
    return app
