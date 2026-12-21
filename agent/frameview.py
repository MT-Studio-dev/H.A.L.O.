"""Optional local NVIDIA metrics. Only a chosen frame rate leaves this module."""

import asyncio
import json
import os
import subprocess
import time
from pathlib import Path

import psutil
import pywintypes
import win32gui
import win32process

from .sensors import numeric
from .store import ROOT

HELPER = ROOT / "halo-frameview.exe"
SDK = (
    Path(os.environ["ProgramFiles"])
    / "NVIDIA Corporation/FrameViewSDK/SDK/Public_Release/FvSDK_x64.dll"
)


def renderers(rows):
    # Keep process identifiers local to the Windows picker. Never run a selected file.
    result = {}
    for pid, raw in rows[:256]:
        fps = numeric(raw, 5000)
        if not fps or type(pid) is not int or not 0 < pid <= 0xFFFFFFFF:
            continue
        try:
            name = psutil.Process(pid).name()
        except (psutil.Error, OSError):
            continue
        if name and name.casefold() not in {"dwm.exe", "explorer.exe", "halo.exe"}:
            result[(pid, name)] = round(fps, 1)
    return result


class FrameView:
    def __init__(self):
        self.target = None
        self.rates = {}
        self.since = {}
        self.data = {}
        self.seen = 0
        self.available = HELPER.is_file() and SDK.is_file()
        self.enabled = self.available
        self.status = "Starting" if self.available else "FrameView unavailable"

    def accept(self, record):
        if record.get("status") != 0:
            self.rates, self.since = {}, {}
            self.status = "Waiting for samples"
            return
        data = {}
        temp = numeric(record.get("cpuTemp"), 150)
        if temp:
            data["cpuTemp"] = temp
        fans = []
        for index, speed in record.get("fans", [])[:8]:
            rpm = numeric(speed, 40000)
            if rpm is not None:
                fans.append({"name": f"GPU fan {index + 1}", "rpm": round(rpm)})
        if fans:
            data["fans"] = fans
        now = time.monotonic()
        candidates = renderers(record.get("frames", []))
        # Discard startup bursts, including short-lived, occluded swap chains.
        # Require a sustained series from the same running program after any gap.
        if now - self.seen > 2.5:
            self.since.clear()
        self.since = {key: self.since.get(key, now) for key in candidates}
        self.rates = {
            key: fps for key, fps in candidates.items() if now - self.since[key] >= 5
        }
        self.data = data
        self.seen = now
        self.status = "Connected"

    def readings(self):
        if not self.enabled or time.monotonic() - self.seen >= 5:
            return {}
        data = self.data.copy()
        rates = self.rates
        target = self.target
        if target is None and rates:
            try:
                pid = win32process.GetWindowThreadProcessId(
                    win32gui.GetForegroundWindow()
                )[1]
                target = next((p for p in rates if p[0] == pid), None)
            except (pywintypes.error, OSError):
                return data
        if target in rates:
            data.update(fps=rates[target], fpsApp=target[1][:80])
        return data

    async def capture(self):
        self.status = "Starting"
        proc = await asyncio.create_subprocess_exec(
            str(HELPER),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        try:
            while self.enabled:
                line = await asyncio.wait_for(proc.stdout.readline(), timeout=12)
                if not line:
                    break
                self.accept(json.loads(line))
        finally:
            self.rates, self.data, self.seen = {}, {}, 0
            self.since.clear()
            self.status = "Stopped"
            proc.stdin.close()
            try:
                await asyncio.wait_for(proc.wait(), timeout=3)
            except TimeoutError:
                if proc.returncode is None:
                    proc.kill()
                await proc.wait()

    async def run(self):
        if not self.available:
            return
        while True:
            if not self.enabled:
                self.status = "Paused"
                await asyncio.sleep(1)
                continue
            try:
                await self.capture()
            except (OSError, ValueError, TypeError, NotImplementedError, TimeoutError):
                pass
            if self.enabled:
                self.status = "Unavailable · retrying"
                for _ in range(30):
                    if not self.enabled:
                        break
                    await asyncio.sleep(1)
