"""Optional, read-only hardware sources. No elevation, drivers or game hooks."""

import csv
import json
import math
import re
import time
from collections import defaultdict, deque
from pathlib import Path

# Where LibreHardwareMonitor answers after Options > Remote Web Server > Run.
LIBRE = "http://127.0.0.1:8085/data.json"


def numeric(raw, limit):
    if isinstance(raw, bool) or raw is None:
        return None
    try:
        value = float(str(raw).replace(",", "."))
    except (ValueError, OverflowError):
        return None
    return value if math.isfinite(value) and 0 <= value <= limit else None


def fps_file_sample(path):
    """Explain missing samples on the PC without publishing file names to the phone."""
    try:
        value = frame_rate(path)
        if value is not None:
            return value, "Live"
        if time.time() - Path(path).stat().st_mtime > 8:
            return None, "Stale · no update for 8 seconds"
        return None, "Waiting for valid frame times"
    except PermissionError:
        return None, "File locked or unreadable · enable shared reading in the exporter"
    except FileNotFoundError:
        return None, "File missing · choose a new file"
    except (ValueError, csv.Error, StopIteration, OSError):
        return None, "Cannot read frame data"


def frame_rate(path):
    """Read a small recent tail, grouping frame durations by process and swap chain."""
    path = Path(path)
    # NTFS and Python can round the same write time in opposite directions.
    modified = path.stat().st_mtime_ns
    if not -1_000_000 <= time.time_ns() - modified <= 8_000_000_000:
        return None
    with path.open("rb") as src:
        if path.suffix.lower() != ".csv":
            raw = src.read(16385)
            if len(raw) > 16384:
                return None
            obj = json.loads(raw)
            return numeric(obj.get("fps"), 5000) if isinstance(obj, dict) else None
        header = src.readline(8192).decode("utf-8-sig")
        columns = [
            s.strip().casefold().replace(" ", "") for s in next(csv.reader([header]))
        ]
        duration = next(
            (n for n in ("msbetweenpresents", "frametime") if n in columns), None
        )
        if not duration:
            return None
        start = src.tell()
        end = src.seek(0, 2)
        if end - start > 131072:
            src.seek(end - 131072)
            src.readline(131072)
        else:
            src.seek(start)
        lines = src.read(131072).decode("utf-8", errors="replace").splitlines()
    groups = defaultdict(lambda: deque(maxlen=120))
    for row in csv.DictReader(lines[-360:], fieldnames=columns):
        ms = numeric(row.get(duration), 10000)
        if ms is None or ms < 0.2:
            continue
        chain = (
            row.get("processid") or row.get("application"),
            row.get("swapchainaddress"),
        )
        groups[chain].append(ms)
    if not groups:
        return None
    samples = max(groups.values(), key=len)
    if len(samples) >= 3:
        return round(1000 * len(samples) / sum(samples), 1)
    return None


def collect_sensor(out, category, label, raw):
    category, name = category.lower(), label.lower()
    match = re.fullmatch(r"\s*(-?\d+(?:[.,]\d+)?)\s*([a-zA-Z°%/ ]*)\s*", str(raw)[:40])
    if not match:
        return
    number = numeric(match[1], 100000)
    if number is None:
        return
    unit = match[2].strip().lower()
    if "temperature" in category:
        if "tjmax" in name:
            # Degrees left before throttling. This rises as the CPU cools.
            return
        if unit in ("°f", "f"):
            number = round((number - 32) * 5 / 9, 1)
        elif unit not in ("", "c", "°c"):
            return
        if not 0 < number <= 150:
            return
        if any(
            k in name for k in ("cpu package", "cpu core", "tctl", "tdie", "core max")
        ):
            out["cpuTemp"] = max(number, out.get("cpuTemp", 0))
        elif "gpu core" in name or "gpu temperature" in name:
            out["gpuTemp"] = number
    elif "fan" in category and unit in ("rpm", "") and number <= 40000:
        out.setdefault("fans", []).append({"name": label[:60], "rpm": number})
    elif (
        "load" in category
        and ("gpu core" in name or "d3d 3d" in name)
        and number <= 100
    ):
        out["gpu"] = number
    elif "clock" in category and unit in ("mhz", ""):
        if "gpu core" in name:
            out["gpuClock"] = number
        elif "cpu core" in name:
            out["cpuClock"] = max(number, out.get("cpuClock", 0))
    elif "power" in category and unit in ("w", "") and "gpu package" in name:
        out["gpuPower"] = round(number, 1)
    elif ("frame rate" in category or name in ("fps", "frame rate")) and number <= 5000:
        out["fps"] = number


def hardware(node, branch="", result=None):
    if result is None:
        result = {}
    label = node.get("Text", "")
    collect_sensor(result, branch, label, node.get("Value"))
    for child in node.get("Children", []):
        hardware(child, branch + "/" + label, result)
    return result


def local_hardware(running):
    """Only contact an existing local sensor provider when the app is running."""
    result = {}
    for provider in ("LibreHardwareMonitor", "OpenHardwareMonitor"):
        if provider.lower() + ".exe" not in running:
            continue
        import pythoncom
        import win32com.client

        pythoncom.CoInitialize()
        try:
            svc = win32com.client.GetObject("winmgmts:root\\" + provider)
            sensors = {}
            for row in svc.ExecQuery("SELECT Name,SensorType,Value FROM Sensor"):
                collect_sensor(sensors, row.SensorType, row.Name, row.Value)
            for key, value in sensors.items():
                result.setdefault(key, value)
        except (pythoncom.com_error, OSError):
            continue
        finally:
            pythoncom.CoUninitialize()
    return result
