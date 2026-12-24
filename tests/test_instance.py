import subprocess
import sys

from agent.instance import Instance

HOLD = """
import sys, time
from agent.instance import Instance
held = Instance(sys.argv[1])
print(held.first, flush=True)
time.sleep(30)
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
