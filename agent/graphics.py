"""Graphics readings that Windows has for every maker. Task Manager shows the same ones.

NVIDIA's own driver interface knows more and comes first, see telemetry.read_gpu.
"""

import ctypes
import re
import weakref
from collections import defaultdict
from ctypes import wintypes

import win32pdh

SOFTWARE, DISCRETE = 1 << 2, 1 << 4
ENGINE = re.compile(r"luid_(0x\w+)_(0x\w+)_phys_\d+_(eng_\d+)_")


class Luid(ctypes.Structure):
    _fields_ = [("low", wintypes.DWORD), ("high", wintypes.LONG)]


class Adapter(ctypes.Structure):
    _fields_ = [
        ("handle", wintypes.UINT),
        ("luid", Luid),
        ("sources", wintypes.ULONG),
        ("precise", wintypes.BOOL),
    ]


class Adapters(ctypes.Structure):
    _fields_ = [("count", wintypes.ULONG), ("list", ctypes.POINTER(Adapter))]


class Question(ctypes.Structure):
    _fields_ = [
        ("handle", wintypes.UINT),
        ("kind", ctypes.c_int),
        ("answer", ctypes.c_void_p),
        ("size", wintypes.UINT),
    ]


class Kind(ctypes.Structure):
    NUMBER = 15
    _fields_ = [("flags", wintypes.UINT)]


class Names(ctypes.Structure):
    NUMBER = 8
    _fields_ = [(n, wintypes.WCHAR * 260) for n in ("name", "bios", "dac", "chip")]


class Memory(ctypes.Structure):
    NUMBER = 3
    _fields_ = [(n, ctypes.c_ulonglong) for n in ("own", "system", "shared")]


class Card(ctypes.Structure):
    """In tenths of a degree. Integrated graphics and old drivers leave it at zero."""

    NUMBER = 62
    _fields_ = [
        ("index", ctypes.c_uint32),
        *((f"memory{i}", ctypes.c_ulonglong) for i in range(5)),
        ("fan", wintypes.ULONG),
        ("power", wintypes.ULONG),
        ("temperature", wintypes.ULONG),
        ("override", ctypes.c_ubyte),
    ]


class Node(ctypes.Structure):
    NUMBER = 61
    _fields_ = [
        ("node", ctypes.c_uint32),
        ("index", ctypes.c_uint32),
        ("hertz", ctypes.c_ulonglong),
        ("most", ctypes.c_ulonglong),
        ("overclocked", ctypes.c_ulonglong),
        *((f"volts{i}", wintypes.ULONG) for i in range(3)),
        ("latency", ctypes.c_ulonglong),
    ]


def ask(handle, form):
    answer = form()
    question = Question(
        handle, form.NUMBER, ctypes.addressof(answer), ctypes.sizeof(answer)
    )
    ctypes.windll.gdi32.D3DKMTQueryAdapterInfo(ctypes.byref(question))
    return answer


def cards():
    """The graphics chips of this PC, without software renderers and virtual screens."""
    gdi, found = ctypes.windll.gdi32, []
    adapters = Adapters()
    if gdi.D3DKMTEnumAdapters2(ctypes.byref(adapters)):
        return []
    # The first answer only says how much room the second one needs.
    room = (Adapter * adapters.count)()
    adapters.list = room
    if gdi.D3DKMTEnumAdapters2(ctypes.byref(adapters)):
        return []
    for adapter in room[: adapters.count]:
        try:
            flags = ask(adapter.handle, Kind).flags
            memory = ask(adapter.handle, Memory).own
            if flags & SOFTWARE or not memory:
                continue
            card, node = ask(adapter.handle, Card), ask(adapter.handle, Node)
            found.append(
                {
                    "luid": (adapter.luid.high & 0xFFFFFFFF, adapter.luid.low),
                    # Windows only marks a card in a PC that has integrated graphics as well.
                    "discrete": bool(flags & DISCRETE) or memory >= 2**30,
                    "memory": memory,
                    "gpuName": ask(adapter.handle, Names).name or None,
                    "gpuTemp": round(card.temperature / 10) or None,
                    "gpuClock": round(node.hertz / 1e6) or None,
                    "rpm": card.fan,
                }
            )
        finally:
            gdi.D3DKMTCloseAdapter(ctypes.byref(wintypes.UINT(adapter.handle)))
    return found


class Graphics:
    def __init__(self):
        self.query = win32pdh.OpenQuery()
        weakref.finalize(self, win32pdh.CloseQuery, self.query)
        self.engines, self.memory = (
            win32pdh.AddEnglishCounter(self.query, path)
            for path in (
                r"\GPU Engine(*)\Utilization Percentage",
                r"\GPU Adapter Memory(*)\Dedicated Usage",
            )
        )
        win32pdh.CollectQueryData(self.query)

    def read(self):
        found = cards()
        if not found:
            return {}
        # A graphics card says more about this PC than the chip inside the processor.
        card = max(found, key=lambda c: (c["discrete"], c["memory"]))
        win32pdh.CollectQueryData(self.query)
        loads, used = defaultdict(float), None
        rows = win32pdh.GetFormattedCounterArray(self.engines, win32pdh.PDH_FMT_DOUBLE)
        for name, value in rows.items():
            place = ENGINE.search(name)
            if place and (int(place[1], 16), int(place[2], 16)) == card["luid"]:
                loads[place[3]] += value
        luid = "luid_0x{:08x}_0x{:08x}_".format(*card["luid"])
        for name, value in win32pdh.GetFormattedCounterArray(
            self.memory, win32pdh.PDH_FMT_DOUBLE
        ).items():
            if name.lower().startswith(luid):
                used = round(value / 2**20)
        return {
            # The busiest part counts, for example the one for 3D or for video.
            "gpu": round(min(100, max(loads.values())), 1) if loads else None,
            **{key: card[key] for key in ("gpuName", "gpuTemp", "gpuClock")},
            **(
                {
                    "fans": [{"name": "GPU fan 1", "rpm": card["rpm"]}],
                    "fanSource": "Windows",
                }
                if 0 < card["rpm"] <= 40000
                else {}
            ),
            # The memory of integrated graphics is a part of the normal memory.
            **(
                {"vram": used, "vramTotal": round(card["memory"] / 2**20)}
                if card["discrete"]
                else {}
            ),
        }
