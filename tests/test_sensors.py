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


def test_the_cpu_clock_is_the_real_one_and_not_the_base_clock(monkeypatch):
    percent, looks, counters = 166.6, [], []
    pdh = telemetry.win32pdh
    monkeypatch.setattr(pdh, "CollectQueryData", looks.append)
    monkeypatch.setattr(pdh, "AddEnglishCounter", lambda _, path: counters.append(path))
    monkeypatch.setattr(pdh, "GetFormattedCounterValue", lambda *_: (0, percent))
    monkeypatch.setattr(
        telemetry.psutil,
        "cpu_freq",
        lambda: SimpleNamespace(current=2400.0, max=2400.0),
    )
    monkeypatch.setattr(telemetry, "read_gpu", dict)
    monkeypatch.setattr(telemetry.psutil, "process_iter", lambda *_: [])
    monitor = telemetry.Monitor({"name": "Test"})
    monitor.scan(1)

    def clock(seconds):
        """The reading, when the last look at the CPU was so long ago."""
        monitor.clock.last = time.monotonic() - seconds
        return monitor.sample(False)["cpuClock"]

    # Nothing to compare with yet, so there is no reading instead of a wrong one.
    assert clock(-60) is None and len(looks) == 1
    assert clock(2) == 3998 and len(looks) == 2
    assert counters == [r"\Processor Information(_Total)\% Processor Performance"]
    percent = 33.4
    assert clock(-60) == 3998 and clock(2) == 802

    def missing(*_):
        raise pdh.error(-1073738810, "", "The data is not valid.")

    with monkeypatch.context() as refused:
        refused.setattr(pdh, "GetFormattedCounterValue", missing)
        assert clock(2) is None
        refused.setattr(pdh, "AddEnglishCounter", missing)
        monitor = telemetry.Monitor({"name": "Test"})
        monitor.scan(1)
        assert monitor.sample(False)["cpuClock"] is None
    # That was only for a moment, so the next scan gets it.
    monitor.scan(1)
    assert clock(2) == 802


def test_distance_to_tjmax_is_not_a_temperature():
    # LibreHardwareMonitor lists this headroom beside the real Intel core readings.
    node = {
        "Text": "Temperatures",
        "Children": [
            {"Text": "CPU Core #1", "Value": "35.0 °C"},
            {"Text": "CPU Core #1 Distance to TjMax", "Value": "65.0 °C"},
            {"Text": "CPU Package", "Value": "36.0 °C"},
        ],
    }
    assert hardware(node)["cpuTemp"] == 36


def test_case_fans_stay_visible_beside_the_nvidia_fan():
    sources = {
        "local": {
            "fans": [{"name": "CPU Fan", "rpm": 2100}, {"name": "GPU Fan", "rpm": 910}]
        },
        "values": {"fans": [{"name": "CPU fan", "rpm": 2090}]},
    }
    # The sources are reused for every sample, so merging must not change them.
    for _ in range(2):
        merged = merge_hardware({"fans": [{"name": "GPU fan 1", "rpm": 900}]}, sources)
        assert [f["name"] for f in merged["fans"]] == ["GPU fan 1", "CPU Fan"]
        assert merged["fanRpm"] == 2100
        assert merged["fanSource"] == "NVIDIA driver + Hardware Monitor"
    assert len(sources["local"]["fans"]) == 2


def test_reconnected_adapter_is_not_counted_as_new_traffic(monkeypatch):
    received = {"Wi-Fi": 20 * 10**9, "Ethernet": 5 * 10**9}
    up = {"Wi-Fi": True, "Ethernet": True}
    monkeypatch.setattr(telemetry, "read_gpu", dict)
    monkeypatch.setattr(
        telemetry.psutil,
        "net_io_counters",
        lambda pernic: {
            name: SimpleNamespace(bytes_recv=count, bytes_sent=count)
            for name, count in received.items()
        },
    )
    monkeypatch.setattr(
        telemetry.psutil,
        "net_if_stats",
        lambda: {name: SimpleNamespace(isup=state) for name, state in up.items()},
    )
    monitor = telemetry.Monitor({"name": "Test"})
    for state in (False, True, True):
        up["Wi-Fi"] = state
        sample = monitor.sample(False)
        assert sample["down"] == sample["up"] == 0
    received["Wi-Fi"] += 10**6
    assert monitor.sample(False)["down"] > 0
