import base64
import ctypes
import io
import os
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

import comtypes
import screen_brightness_control as brightness
import win32clipboard as clipboard
from PIL import Image, ImageGrab
from pycaw.constants import ERole
from pycaw.pycaw import AudioUtilities as Audio
from winsdk.windows.media.control import (
    GlobalSystemMediaTransportControlsSessionManager as Media,
)
from winsdk.windows.storage.streams import DataReader

from .telemetry import safe


def applications(config):
    program = Path(os.environ["ProgramFiles"])
    x86 = Path(os.environ["ProgramFiles(x86)"])
    local = Path(os.environ["LOCALAPPDATA"])
    system = Path(os.environ["SystemRoot"]) / "System32"
    options = {
        "Chrome": program / "Google/Chrome/Application/chrome.exe",
        "Edge": x86 / "Microsoft/Edge/Application/msedge.exe",
        "VS Code": local / "Programs/Microsoft VS Code/Code.exe",
        "Steam": x86 / "Steam/steam.exe",
        "OBS Studio": program / "obs-studio/bin/64bit/obs64.exe",
        "Spotify": Path(os.environ["APPDATA"]) / "Spotify/Spotify.exe",
        "Notepad": system / "notepad.exe",
        "Calculator": system / "calc.exe",
    }
    discord = sorted(
        local.glob("Discord/app-*/Discord.exe"), key=lambda p: p.stat().st_mtime
    )
    if discord:
        options["Discord"] = discord[-1]
    for name, path in (config.get("apps") or {}).items():
        if path:
            options[name] = Path(os.path.expandvars(path))
        else:
            options.pop(name, None)
    return {
        name: path
        for name, path in options.items()
        if path.is_absolute() and path.suffix.lower() == ".exe" and path.is_file()
    }


@contextmanager
def apartment():
    comtypes.CoInitialize()
    try:
        yield
    finally:
        comtypes.CoUninitialize()


def audio():
    with apartment():
        speaker = Audio.GetSpeakers()
        vol = speaker.EndpointVolume
        return {
            "volume": round(100 * vol.GetMasterVolumeLevelScalar()),
            "muted": bool(vol.GetMute()),
            "output": speaker.id,
            "mic": safe(lambda: bool(Audio.GetMicrophone().EndpointVolume.GetMute())),
        }


def outputs():
    with apartment():
        return {
            d.id: d.FriendlyName
            for d in Audio.GetAllDevices(data_flow=0, device_state=1)
        }


@contextmanager
def outside():
    """Programs that start in here leave the files of H.A.L.O. alone.

    PyInstaller makes Windows look for DLLs in our folder, and every program we start inherits
    that. OBS would then use our C++ runtime, and a file in use stops the next update.
    """
    kernel = ctypes.windll.kernel32
    kernel.SetDllDirectoryW(None)
    try:
        yield
    finally:
        if own := getattr(sys, "_MEIPASS", None):
            kernel.SetDllDirectoryW(own)


def environment():
    """Without the entries of PyInstaller. Python programs would take our Tcl for their own."""
    own = getattr(sys, "_MEIPASS", "\0")
    parts = {
        name: [part for part in value.split(os.pathsep) if not part.startswith(own)]
        for name, value in os.environ.items()
    }
    return {name: os.pathsep.join(kept) for name, kept in parts.items() if kept}


def command(action, value, apps):
    if action == "launch":
        path = apps[value]
        with outside():
            subprocess.Popen(
                [str(path)], cwd=path.parent, env=environment(), close_fds=True
            )
    elif action == "lock":
        if not ctypes.windll.user32.LockWorkStation():
            raise OSError()
    elif action == "sleep":
        if not ctypes.windll.powrprof.SetSuspendState(False, False, False):
            raise OSError()
    elif action in ("restart", "shutdown"):
        tool = Path(os.environ["SystemRoot"]) / "System32/shutdown.exe"
        subprocess.run(
            [str(tool), "/r" if action == "restart" else "/s", "/t", "0"],
            check=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    elif action == "brightness":
        brightness.set_brightness(value)
    elif action == "output":
        if value not in outputs():
            raise ValueError()
        with apartment():
            Audio.SetDefaultDevice(value, [ERole.eConsole, ERole.eMultimedia])
    elif action in ("volume", "mute", "mic"):
        with apartment():
            dev = Audio.GetMicrophone() if action == "mic" else Audio.GetSpeakers()
            if action == "volume":
                dev.EndpointVolume.SetMasterVolumeLevelScalar(value / 100, None)
            else:
                dev.EndpointVolume.SetMute(int(value), None)
    else:
        raise ValueError()


def clip(text=None):
    clipboard.OpenClipboard()
    try:
        if text is None:
            return clipboard.GetClipboardData(clipboard.CF_UNICODETEXT)[:20000]
        clipboard.EmptyClipboard()
        clipboard.SetClipboardText(text, clipboard.CF_UNICODETEXT)
    finally:
        clipboard.CloseClipboard()


def jpeg(img, width):
    buf = io.BytesIO()
    img.thumbnail((width, width))
    img.convert("RGB").save(buf, format="JPEG", quality=88)
    return buf.getvalue()


def capture():
    return jpeg(ImageGrab.grab(all_screens=True), 4096)


media_manager = None


async def media_session():
    # Windows keeps almost 3 KB for every manager a program asks for, even after
    # its release. Every two seconds that was over 100 MB a day, so keep one.
    global media_manager
    if media_manager is None:
        media_manager = await Media.request_async()
    try:
        return media_manager.get_current_session()
    except (OSError, RuntimeError):
        media_manager = None
        raise


async def media_control(action):
    session = await media_session()
    if session is None:
        raise RuntimeError()
    fn = {
        "prev": session.try_skip_previous_async,
        "play": session.try_toggle_play_pause_async,
        "next": session.try_skip_next_async,
    }[action]
    if not await fn():
        raise RuntimeError()


async def now_playing():
    session = await media_session()
    if session is None:
        return None
    props = await session.try_get_media_properties_async()
    times = session.get_timeline_properties()
    data = {
        "title": props.title,
        "artist": props.artist,
        "playing": int(session.get_playback_info().playback_status) == 4,
        "position": times.position.total_seconds(),
        "duration": times.end_time.total_seconds(),
    }
    if props.thumbnail:
        try:
            stream = await props.thumbnail.open_read_async()
            if 0 < stream.size < 5_000_000:
                reader = DataReader(stream)
                count = await reader.load_async(stream.size)
                raw = bytearray(count)
                reader.read_bytes(raw)
                with Image.open(io.BytesIO(raw)) as img:
                    if img.width * img.height <= 12_000_000:
                        data["art"] = base64.b64encode(jpeg(img, 160)).decode("ascii")
        except (OSError, RuntimeError, ValueError, Image.DecompressionBombError):
            return data
    return data
