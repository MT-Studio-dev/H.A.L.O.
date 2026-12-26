import os
import subprocess
import sys
import time
from pathlib import Path

import win32event

from agent.instance import Instance, end_running, event_name

HOLD = """
import sys, time
from agent.instance import Instance
held = Instance(sys.argv[1])
print(held.first, flush=True)
time.sleep(30)
"""
LEAVE = """
import sys, time
from agent.instance import Instance
held = Instance(sys.argv[1])
print(held.first, flush=True)
while held.requested() != "quit":
    time.sleep(0.02)
held.close()
time.sleep(1)  # The server and the threads still have to end.
"""


def test_second_copy_signals_the_first_and_other_data_folders_are_separate(tmp_path):
    first = Instance(tmp_path)
    other = Instance(tmp_path / "other")
    second = Instance(tmp_path)
    try:
        assert first.first and other.first and not second.first
        assert not first.requested()
        assert second.show_first()
        assert first.requested() and not first.requested()
        assert not other.requested()
    finally:
        for item in (first, other, second):
            item.close()
    assert not first.requested()


def test_a_crashed_copy_leaves_no_lock(tmp_path):
    process = subprocess.Popen(
        [sys.executable, "-c", HOLD, str(tmp_path)], stdout=subprocess.PIPE, text=True
    )
    try:
        assert process.stdout.readline().strip() == "True"
        blocked = Instance(tmp_path)
        assert not blocked.first
        blocked.close()
    finally:
        process.kill()
        process.communicate(timeout=10)
    after = Instance(tmp_path)
    assert after.first
    after.close()


def test_an_installer_can_end_the_running_copy_and_waits_for_it(tmp_path):
    def end():
        """What the installer runs. Any copy of the program can do this."""
        return subprocess.run(
            [sys.executable, "run_agent.py", "--quit"],
            cwd=Path(__file__).parents[1],
            env={**os.environ, "HALO_DATA": str(tmp_path)},
            timeout=40,
            check=False,
        ).returncode

    process = subprocess.Popen(
        [sys.executable, "-c", LEAVE, str(tmp_path)], stdout=subprocess.PIPE, text=True
    )
    try:
        assert process.stdout.readline().strip() == "True"
        # Another data folder is another program.
        assert end_running(tmp_path / "other") and process.poll() is None
        assert end() == 0
        # Its files can be replaced now, and not only soon.
        assert process.wait(0.5) == 0
    finally:
        process.kill()
        process.communicate(timeout=10)
    assert end() == 0


def test_a_copy_that_cannot_be_ended_is_reported(tmp_path):
    # Copies up to 0.3.0-dev.6 only know how to show their window.
    older = win32event.CreateEvent(None, False, False, event_name(tmp_path))
    assert not end_running(tmp_path)
    assert win32event.WaitForSingleObject(older, 0) == win32event.WAIT_TIMEOUT
    older.Close()
    busy = Instance(tmp_path)
    began = time.monotonic()
    assert not end_running(tmp_path, patience=1)
    assert 0.9 < time.monotonic() - began < 5
    assert busy.requested() == "quit" and not busy.requested()
    busy.close()
