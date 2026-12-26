"""Sample the host once for all subscribers. Optional sources may be absent."""

import ctypes
import logging
import socket
import time
import weakref

import psutil
import pynvml as nv
import win32pdh

from .graphics import Graphics

log = logging.getLogger(__name__)


def safe(fn, fallback=None):
    try:
        return fn()
    except Exception:
        log.debug("Optional reading unavailable", exc_info=True)
        return fallback


def read_gpu():
    nv.nvmlInit()
    try:
        # Hybrid graphics drivers can suspend the device between samples.
        return gpu_data(nv.nvmlDeviceGetHandleByIndex(0))
    finally:
        nv.nvmlShutdown()


def gpu_data(gpu):
    mem = safe(lambda: nv.nvmlDeviceGetMemoryInfo(gpu))
    fans = []
    if safe(lambda: nv.nvmlDeviceGetNumFans(gpu), 0):
        speed = safe(lambda: nv.nvmlDeviceGetFanSpeedRPM(gpu))
        if speed is not None and 0 <= speed <= 40000:
            fans.append({"name": "GPU fan 1", "rpm": speed})
    return {
        **({"fans": fans} if fans else {}),
        "gpu": safe(lambda: nv.nvmlDeviceGetUtilizationRates(gpu).gpu),
        "gpuName": safe(lambda: nv.nvmlDeviceGetName(gpu)),
        "gpuTemp": safe(
            lambda: nv.nvmlDeviceGetTemperature(gpu, nv.NVML_TEMPERATURE_GPU)
        ),
        "gpuClock": safe(
            lambda: nv.nvmlDeviceGetClockInfo(gpu, nv.NVML_CLOCK_GRAPHICS)
        ),
        "gpuFan": safe(lambda: nv.nvmlDeviceGetFanSpeed(gpu)),
        "gpuPower": safe(lambda: round(nv.nvmlDeviceGetPowerUsage(gpu) / 1000, 1)),
        "vram": round(mem.used / 2**20) if mem else None,
        "vramTotal": round(mem.total / 2**20) if mem else None,
    }


def drives():
    values = []
    for part in psutil.disk_partitions():
        if "cdrom" in part.opts or "removable" in part.opts or "remote" in part.opts:
            continue
        d = safe(lambda path=part.mountpoint: psutil.disk_usage(path))
        if d:
            values.append(
                {
                    "name": part.device.rstrip("\\"),
                    "used": round(d.used / 2**30, 1),
                    "total": round(d.total / 2**30, 1),
                    "load": d.percent,
                }
            )
    return values


VIRTUAL = ("loopback", "vethernet", "vmware", "virtualbox")


def counters():
    net = psutil.net_io_counters(pernic=True)
    # Exclude loopback, VM bridges and disconnected adapters.
    stats = psutil.net_if_stats()
    adapters = {
        n: (s.bytes_recv, s.bytes_sent)
        for n, s in net.items()
        if n in stats and stats[n].isup and not n.lower().startswith(VIRTUAL)
    }
    disk = psutil.disk_io_counters()
    return (
        time.monotonic(),
        adapters,
        (disk.read_bytes, disk.write_bytes) if disk else (0, 0),
    )


def traffic(current, previous):
    """Only compare adapters seen in both samples. Totals include all past traffic."""
    return [
        sum(
            max(0, now[i] - previous[name][i])
            for name, now in current.items()
            if name in previous
        )
        for i in (0, 1)
    ]


class CpuClock:
    """The average of all cores, as in Task Manager. On Windows, psutil only knows the base clock."""

    def __init__(self):
        self.query = win32pdh.OpenQuery()
        weakref.finalize(self, win32pdh.CloseQuery, self.query)
        self.speed = win32pdh.AddEnglishCounter(
            self.query, r"\Processor Information(_Total)\% Processor Performance"
        )
        win32pdh.CollectQueryData(self.query)
        self.last, self.mhz = time.monotonic(), None

    def read(self):
        # Windows compares two looks at the CPU. Right after each other they say nothing.
        if time.monotonic() - self.last < 0.5:
            return self.mhz
        self.last = time.monotonic()
        win32pdh.CollectQueryData(self.query)
        # More than 100 % of the base clock is normal.
        kind = win32pdh.PDH_FMT_DOUBLE | win32pdh.PDH_FMT_NOCAP100
        percent = win32pdh.GetFormattedCounterValue(self.speed, kind)[1]
        self.mhz = round(psutil.cpu_freq().max * percent / 100) or None
        return self.mhz


class Monitor:
    def __init__(self, cfg):
        self.host = cfg.get("name") or socket.gethostname()
        self.last = counters()
        self.clock = self.graphics = None
        self.nvidia = True
        self.cfg = cfg
        self.slow = {"drives": [], "processes": []}
        self.running_sensors = frozenset()
        self.previous = {}
        psutil.cpu_percent(percpu=True)

    def scan(self, elapsed):
        # Opening this counter can take half a second, which no reading should wait for. Windows
        # may also refuse it for a moment, so the next scan tries again.
        self.clock = self.clock or safe(CpuClock)
        if not self.nvidia:
            self.graphics = self.graphics or safe(Graphics)
        processes = []
        current = {}
        providers = set()
        for proc in psutil.process_iter(["pid", "name", "memory_info", "cpu_times"]):
            p = proc.info
            if (p["name"] or "").lower() in (
                "librehardwaremonitor.exe",
                "openhardwaremonitor.exe",
            ):
                providers.add(p["name"].lower())
            if not p["pid"] or not p["memory_info"] or not p["cpu_times"]:
                continue
            cpu = p["cpu_times"].user + p["cpu_times"].system
            current[proc.pid] = cpu
            load = (
                (cpu - self.previous.get(proc.pid, cpu))
                * 100
                / elapsed
                / (psutil.cpu_count() or 1)
            )
            processes.append(
                {
                    "name": p["name"],
                    "ram": round(p["memory_info"].rss / 2**20),
                    "cpu": round(max(0, min(load, 100)), 1),
                }
            )
        self.previous = current
        self.running_sensors = frozenset(providers)
        heavy = sorted(processes, key=lambda i: i["ram"], reverse=True)[:6]
        for item in sorted(processes, key=lambda i: i["cpu"], reverse=True)[:5]:
            if item not in heavy:
                heavy.append(item)
        self.slow = {
            "drives": drives(),
            "processes": heavy,
        }

    def sample(self, include_scan=True):
        cur = counters()
        delta = max(cur[0] - self.last[0], 0.01)
        down, up = (
            round(count * 8 / 1e6 / delta, 2) for count in traffic(cur[1], self.last[1])
        )
        read, write = (
            round(max(0, a - b) / 1e6 / delta, 2) for a, b in zip(cur[2], self.last[2])
        )
        self.last = cur
        if include_scan:
            self.scan(delta)
        slow = self.slow
        cores = psutil.cpu_percent(percpu=True)
        mem = psutil.virtual_memory()
        result = dict(
            host=self.host,
            time=int(time.time() * 1000),
            uptime=ctypes.windll.kernel32.GetTickCount64() // 1000,
            cpu=round(sum(cores) / max(1, len(cores)), 1),
            cores=cores,
            cpuClock=safe(lambda: self.clock.read()),
            ram=mem.percent,
            ramTotal=round(mem.total / 2**30, 1),
            ramFree=round(mem.available / 2**30, 1),
            disk=next((d["load"] for d in slow["drives"]), None),
            down=down,
            up=up,
            read=read,
            write=write,
            **slow,
        )
        gpu = safe(read_gpu)
        self.nvidia = gpu is not None
        # AMD and Intel graphics, from what Windows itself knows about them.
        result.update(gpu or safe(lambda: self.graphics.read(), {}))
        if result.get("vramTotal") and result.get("vram") is not None:
            result["vramLoad"] = round(100 * result["vram"] / result["vramTotal"], 1)
        battery = safe(psutil.sensors_battery)
        if battery:
            result["battery"] = round(battery.percent, 1)
            result["plugged"] = battery.power_plugged
            result["batteryMinutes"] = (
                battery.secsleft // 60 if battery.secsleft >= 0 else None
            )
        return result


ctypes.windll.kernel32.GetTickCount64.restype = ctypes.c_ulonglong
