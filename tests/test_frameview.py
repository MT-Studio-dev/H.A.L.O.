import mmap
import struct
from types import SimpleNamespace
from unittest.mock import Mock

from agent import asus_fans, frameview
from agent.server import merge_hardware


def test_pick_one_rendering_app_skip_shell_and_expire(monkeypatch):
    names = {5: "Game.exe", 7: "Background.exe", 8: "dwm.exe"}
    monkeypatch.setattr(
        frameview.psutil, "Process", lambda p: SimpleNamespace(name=lambda: names[p])
    )
    monkeypatch.setattr(frameview.win32gui, "GetForegroundWindow", lambda: 22)
    monkeypatch.setattr(
        frameview.win32process, "GetWindowThreadProcessId", lambda h: (1, 5)
    )
    bridge = frameview.FrameView()
    bridge.enabled = True
    record = {
        "status": 0,
        "cpuTemp": 65.5,
        "fans": [[0, 2100], [1, -1], [2, 90000]],
        "frames": [[5, 60], [7, 120], [8, 42], [22, float("nan")]],
    }
    clock = [100]
    monkeypatch.setattr(frameview, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    bridge.accept(record)
    assert "fps" not in bridge.readings()
    for _ in range(5):
        clock[0] += 1
        bridge.accept(record)
    values = merge_hardware({}, {"frameview": bridge.readings()})
    assert values["cpuTemp"] == 65.5 and values["cpuTempSource"] == "NVIDIA FrameView"
    assert values["fanRpm"] == 2100 and len(values["fans"]) == 1
    assert values["fps"] == 60 and values["fpsApp"] == "Game.exe"
    assert len(bridge.rates) == 2 and "rates" not in values
    bridge.target = (7, "Background.exe")
    assert bridge.readings()["fps"] == 120
    bridge.target = (5, "Other.exe")
    assert "fps" not in bridge.readings()
    bridge.accept({"status": 3})
    clock[0] += 6
    assert bridge.readings() == {}
    bridge.accept({"status": 0, "cpuTemp": 255, "fans": [], "frames": []})
    assert not bridge.readings()
    bridge.accept({"status": 0, "cpuTemp": 45})
    bridge.enabled = False
    assert not bridge.readings()


def test_source_priority_and_units():
    sources = {
        "local": {"cpuTemp": 73},
        "frameview": {"cpuTemp": 66, "fps": 70, "fpsApp": "Game.exe"},
        "fps": 49,
    }
    sample = merge_hardware({"gpuFan": 72}, sources)
    assert "fanRpm" not in sample
    assert sample["cpuTemp"] == 73 and sample["cpuTempSource"] == "Hardware Monitor"
    assert sample["fps"] == 49 and sample["fpsSource"] == "FPS file"
    assert "fpsApp" not in sample
    sources["asus"] = {"fans": asus_fans.fans(0x10023, 0x10018)}
    sample = merge_hardware({}, sources)
    assert sample["fanRpm"] == 3500 and sample["fans"][1]["rpm"] == 2400
    assert sample["fanSource"] == "ASUS WMI"
    assert asus_fans.fans(0, 0xFFFFFFFF) == []
    assert asus_fans.fans(0x10000, 0x1FFFF) == [{"name": "CPU fan", "rpm": 0}]


def test_asus_session_heartbeat_timeout_and_stop(monkeypatch):
    probe = asus_fans.AsusFans()
    probe.memory = mmap.mmap(-1, 16)
    proc = probe.process = Mock()
    monkeypatch.setattr(asus_fans.win32event, "WaitForSingleObject", lambda *_: 258)
    probe.memory[:] = struct.pack("<4i", 1, 0x10019, 0, 1)
    probe.poll()
    assert probe.data["fans"][0]["rpm"] == 2500
    assert probe.memory[0] == 2
    probe.seen -= 14
    probe.poll()
    assert probe.memory is None and not probe.data
    proc.Close.assert_called_once()
    probe.close()
