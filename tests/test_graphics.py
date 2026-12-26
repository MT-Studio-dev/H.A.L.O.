"""Graphics chips of every maker, from what Windows knows about them."""

import re

from agent import graphics, telemetry
from agent.server import merge_hardware

INTEL = {
    "luid": (0, 0x10D45),
    "discrete": False,
    "memory": 128 * 2**20,
    "gpuName": "Intel Iris Xe",
    "gpuTemp": None,
    "gpuClock": 450,
    "rpm": 0,
}
RADEON = {
    "luid": (0, 0x11107),
    "discrete": True,
    "memory": 8 * 2**30,
    "gpuName": "AMD Radeon RX 7600",
    "gpuTemp": 61,
    "gpuClock": 2400,
    "rpm": 900,
}


def engine(pid, luid, number, kind):
    return f"pid_{pid}_luid_0x00000000_0x{luid:08X}_phys_0_eng_{number}_engtype_{kind}"


def reader(monkeypatch, found):
    """A reader with these chips, two programs that draw and one that plays a video."""
    rows = {
        engine(10, 0x11107, 0, "3D"): 40.25,
        engine(20, 0x11107, 0, "3D"): 30.5,
        engine(20, 0x11107, 5, "VideoDecode"): 55.0,
        engine(10, 0x10D45, 0, "3D"): 12.0,
    }
    memory = {
        "luid_0x00000000_0x00011107_phys_0": 2 * 2**30,
        "luid_0x00000000_0x00010D45_phys_0": 2**20,
    }
    pdh = graphics.win32pdh
    monkeypatch.setattr(pdh, "OpenQuery", lambda: 1)
    monkeypatch.setattr(pdh, "CloseQuery", lambda _: None)
    monkeypatch.setattr(pdh, "CollectQueryData", lambda _: None)
    monkeypatch.setattr(pdh, "AddEnglishCounter", lambda _, path: path)
    monkeypatch.setattr(
        pdh,
        "GetFormattedCounterArray",
        lambda path, _: rows if "Engine" in path else memory,
    )
    monkeypatch.setattr(graphics, "cards", lambda: found)
    return graphics.Graphics()


def test_a_graphics_card_comes_before_the_chip_in_the_processor(monkeypatch):
    data = reader(monkeypatch, [INTEL, RADEON]).read()
    # Both programs draw with the same part, which is busier than the one for video.
    assert data["gpu"] == 70.8 and data["gpuName"] == "AMD Radeon RX 7600"
    assert data["gpuTemp"] == 61 and data["gpuClock"] == 2400
    assert (data["vram"], data["vramTotal"]) == (2048, 8192)
    assert merge_hardware(data, {})["fanRpm"] == 900 and data["fanSource"] == "Windows"


def test_integrated_graphics_have_a_load_but_no_memory_of_their_own(monkeypatch):
    data = reader(monkeypatch, [INTEL]).read()
    assert data == {
        "gpu": 12.0,
        "gpuName": "Intel Iris Xe",
        "gpuTemp": None,
        "gpuClock": 450,
    }
    assert reader(monkeypatch, []).read() == {}


def test_windows_steps_in_only_without_an_nvidia_driver(monkeypatch):
    def missing():
        raise OSError("no driver")

    opened = []
    monkeypatch.setattr(telemetry, "read_gpu", lambda: {"gpu": 5})
    monkeypatch.setattr(
        telemetry,
        "Graphics",
        lambda: opened.append(1) or type("Fake", (), {"read": lambda _: {"gpu": 9}})(),
    )
    monitor = telemetry.Monitor({"name": "Test"})
    assert monitor.sample()["gpu"] == 5 and monitor.sample()["gpu"] == 5
    assert not opened
    monkeypatch.setattr(telemetry, "read_gpu", missing)
    # The first look finds out, the next scan opens the counters of Windows.
    assert monitor.sample().get("gpu") is None
    assert monitor.sample()["gpu"] == 9 and monitor.sample()["gpu"] == 9
    assert len(opened) == 1


def test_this_pc_answers_without_an_error():
    for card in graphics.cards():
        assert card["memory"] > 0 and (card["gpuTemp"] or 1) < 130
        assert not re.search("Microsoft Basic", card["gpuName"] or "")
