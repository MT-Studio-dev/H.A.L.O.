import json
import os
import time
from types import SimpleNamespace

from agent import telemetry
from agent.sensors import fps_file_sample, frame_rate, hardware
from agent.server import HISTORY_KEYS, merge_hardware
from agent.store import Store


def test_external_sensors_fallback_and_units():
    node = {
        "Text": "system",
        "Children": [
            {
                "Text": "Temperatures",
                "Children": [
                    {"Text": "CPU Package", "Value": "122 °F"},
                    {"Text": "CPU Core #2", "Value": "61,5 °C"},
                    {"Text": "CPU Core #1", "Value": "255 °C"},
                    {"Text": "GPU Core", "Value": "55 °C"},
                ],
            },
            {
                "Text": "Fans",
                "Children": [
                    {"Text": "CPU Fan", "Value": "1300 RPM"},
                    {"Text": "GPU Fan", "Value": "1700 RPM"},
                    {"Text": "Fail", "Value": "-1 RPM"},
                ],
            },
            {
                "Text": "Clocks",
                "Children": [{"Text": "CPU Core #1", "Value": "3351 MHz"}],
            },
            {"Text": "Load", "Children": [{"Text": "GPU Core", "Value": "999 %"}]},
        ],
    }
    external = hardware(node)
    assert external["cpuTemp"] == 61.5
    assert "gpu" not in external
    sample = merge_hardware(
        {"gpuTemp": 40, "cpuClock": 2400}, {"local": external, "fps": 57}
    )
    assert sample["gpuTemp"] == 40 and sample["cpuClock"] == 3351
    assert sample["fanRpm"] == 1700 and len(sample["fans"]) == 2
    assert sample["fps"] == 57
    assert merge_hardware({}, {"local": None}).get("cpuTemp") is None
    assert (
        hardware(
            {
                "Text": "Temperature",
                "Children": [{"Text": "CPU Package", "Value": "122 °F"}],
            }
        )["cpuTemp"]
        == 50
    )


def test_presentmon_recent_complete_frames_and_expiry(tmp_path):
    log = tmp_path / "frames.csv"
    log.write_text(
        "Application,ProcessID,SwapChainAddress,MsBetweenPresents\n"
        + "test.exe,5,abc,10\n" * 15000
        + "other.exe,6,def,40\n"
        + "test.exe,5,abc,\n"
    )
    assert frame_rate(log) == 100
    log.write_text("FrameTime,ProcessID\n16.67,1\n16.67,1\n16.67,1\n")
    assert frame_rate(log) == 60
    log.write_text("FrameTime\n0\n-1\nnan\ninf\nN/A\n")
    assert frame_rate(log) is None
    settings = tmp_path / "frames.json"
    for v, expect in [(0, 0), (144.5, 144.5), (99999, None), (False, None), (-1, None)]:
        settings.write_text(json.dumps({"fps": v}))
        assert frame_rate(settings) == expect
    for sec in (-10, 100):
        ts = time.time() + sec
        os.utime(settings, (ts, ts))
        assert frame_rate(settings) is None


def test_file_status_does_not_disclose_paths(tmp_path, monkeypatch):
    file = tmp_path / "private.json"
    assert "missing" in fps_file_sample(file)[1]
    file.write_text('{"fps":')
    assert fps_file_sample(file)[0] is None
    file.write_text('{"fps": 65}')
    assert fps_file_sample(file) == (65, "Live")
    os.utime(file, (1, 1))
    assert "Stale" in fps_file_sample(file)[1]

    def locked(*args):
        raise PermissionError(str(file))

    monkeypatch.setattr("agent.sensors.frame_rate", locked)
    _, message = fps_file_sample(file)
    assert "locked" in message and "private" not in message


def test_file_selection_preserves_unrelated_settings(tmp_path):
    store = Store(tmp_path)
    cfg = tmp_path / "config.json"
    saved = json.loads(cfg.read_text())
    saved["weather_name"] = "Example"
    cfg.write_text(json.dumps(saved))
    data = tmp_path / "frames.json"
    data.write_text('{"fps":75}')
    store.set_fps_file(str(data))
    assert json.loads(cfg.read_text()) == dict(saved, fps_file=str(data))
    assert store.cfg["fps_file"] == str(data)
    store.set_fps_file("")
    assert json.loads(cfg.read_text()) == saved


def test_missing_gpu_and_laptop_sensor_fallback(monkeypatch):
    monitor = telemetry.Monitor({"name": "Test"})
    monkeypatch.setattr(
        telemetry.psutil,
        "sensors_battery",
        lambda: SimpleNamespace(percent=72, power_plugged=False, secsleft=3000),
    )
    monkeypatch.setattr(telemetry, "read_gpu", lambda: {"vram": 512, "vramTotal": 4096})
    d = monitor.sample()
    assert d["battery"] == 72 and d["batteryMinutes"] == 50 and not d["plugged"]
    assert d["vramLoad"] == 12.5
    assert {"battery", "vramLoad", "gpuPower", "cpuClock", "gpuClock", "fanRpm"} <= set(
        HISTORY_KEYS
    )

    def missing():
        raise OSError()

    monkeypatch.setattr(telemetry, "read_gpu", missing)
    monkeypatch.setattr(telemetry.psutil, "sensors_battery", missing)
    d = monitor.sample()
    assert "battery" not in d and "vramLoad" not in d and "cpu" in d
