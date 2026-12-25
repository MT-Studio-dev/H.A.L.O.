"""Run the real installer files without touching the user's own Start menu."""

import os
import shutil
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

TOOLS = Path(__file__).resolve().parents[1] / "tools"


@pytest.mark.parametrize("name", ["Install", "Uninstall"])
def test_wrapper_runs_a_script_extracted_from_a_downloaded_zip(tmp_path, name):
    shutil.copy(TOOLS / f"{name}.cmd", tmp_path)
    script = tmp_path / "Shortcuts.ps1"
    script.write_text(
        "param([switch]$Install,[switch]$Uninstall)\n"
        'Set-Content -LiteralPath "$PSScriptRoot\\ran.txt" "$Install $Uninstall"\n'
    )
    # Windows marks every file that Explorer extracts from a downloaded ZIP.
    Path(f"{script}:Zone.Identifier").write_text("[ZoneTransfer]\nZoneId=3\n")
    subprocess.run(
        ["cmd.exe", "/d", "/c", str(tmp_path / f"{name}.cmd")],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=40,
        check=False,
    )
    expected = "True False" if name == "Install" else "False True"
    assert (tmp_path / "ran.txt").read_text().strip() == expected


@pytest.fixture
def setup(tmp_path):
    """Use the real script with temporary folders in place of the user's own."""
    source = tmp_path / "download"
    folders = {
        # Windows profile folders can have names in any script.
        name: tmp_path / name
        for name in ("Folder with 'quote \u092e\u0928\u0941", "Programs", "Startup")
    }
    for folder in (source, folders["Programs"], folders["Startup"]):
        folder.mkdir()
    shutil.copy(TOOLS / "Shortcuts.ps1", source)
    app, programs, startup = folders.values()

    def start(action, patience=0):
        return subprocess.Popen(
            [
                "powershell.exe",
                "-NoLogo",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(source / "Shortcuts.ps1"),
                "-" + action,
                "-Folder",
                str(app),
                "-Programs",
                str(programs),
                "-Startup",
                str(startup),
                "-Patience",
                str(patience),
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

    def run(action, answer=""):
        with start(action) as process:
            out, err = process.communicate(answer + "\n", timeout=40)
        return SimpleNamespace(returncode=process.returncode, stdout=out, stderr=err)

    link = "H.A.L.O. by MT Studio.lnk"
    return SimpleNamespace(
        run=run,
        start=start,
        source=source / "HALO.exe",
        exe=app / "HALO.exe",
        menu=programs / link,
        startup=startup / link,
    )


def test_install_update_and_uninstall(setup):
    setup.source.write_bytes(b"one")
    result = setup.run("Install")
    assert result.returncode == 0, result.stderr
    assert setup.exe.read_bytes() == b"one"
    assert setup.menu.exists() and not setup.startup.exists()
    assert setup.run("Install", "y").returncode == 0 and setup.startup.exists()
    # Pressing Enter during an update keeps the earlier sign-in choice.
    setup.source.write_bytes(b"two")
    assert setup.run("Install").returncode == 0
    assert setup.exe.read_bytes() == b"two" and setup.startup.exists()
    assert setup.run("Install", "n").returncode == 0 and not setup.startup.exists()
    # Somebody else's shortcut with the same name is left alone.
    setup.startup.write_bytes(b"unrelated")
    keep = setup.exe.with_name("notes.txt")
    keep.write_text("mine")
    assert setup.run("Uninstall").returncode == 0
    assert not setup.exe.exists() and not setup.menu.exists()
    assert keep.read_text() == "mine" and setup.startup.exists()
    keep.unlink()
    assert setup.run("Uninstall").returncode == 0
    assert not setup.exe.parent.exists()


@pytest.mark.parametrize("name", ["Install", "Uninstall"])
def test_wrapper_reports_a_failure(tmp_path, name):
    shutil.copy(TOOLS / f"{name}.cmd", tmp_path)
    (tmp_path / "Shortcuts.ps1").write_text("exit 1")
    result = subprocess.run(
        ["cmd.exe", "/d", "/c", str(tmp_path / f"{name}.cmd")],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=40,
        check=False,
    )
    assert result.returncode == 1


def test_running_copy_is_never_replaced_or_removed(setup):
    setup.source.write_bytes(b"new")
    setup.exe.parent.mkdir()
    shutil.copy(Path(os.environ["SystemRoot"]) / "System32/ping.exe", setup.exe)
    before = setup.exe.read_bytes()
    setup.menu.write_bytes(b"shortcut")
    process = subprocess.Popen(
        [str(setup.exe), "-n", "40", "127.0.0.1"], stdout=subprocess.DEVNULL
    )
    try:
        for action in ("Install", "Uninstall"):
            result = setup.run(action)
            assert result.returncode == 1 and "Stop & quit" in result.stdout
            assert setup.exe.read_bytes() == before
            assert setup.menu.exists()
            assert not setup.exe.with_name("HALO.exe.new").exists()
    finally:
        process.kill()
        process.wait(10)


def test_a_copy_that_is_still_closing_does_not_stop_the_update(setup):
    """After Stop & quit, Windows can search a few more seconds for a PC that sleeps."""
    setup.source.write_bytes(b"new")
    setup.exe.parent.mkdir()
    setup.exe.write_bytes(b"old")
    with setup.exe.open("rb"):
        process = setup.start("Install", patience=30)
        assert "Waiting for H.A.L.O. to close" in process.stdout.readline()
        time.sleep(1.5)
        assert setup.exe.read_bytes() == b"old"
    _, err = process.communicate("\n", timeout=40)
    assert process.returncode == 0, err
    assert setup.exe.read_bytes() == b"new"


def test_failed_update_keeps_the_installed_copy(setup):
    setup.exe.parent.mkdir()
    setup.exe.write_bytes(b"working")
    assert setup.run("Install").returncode != 0
    assert setup.exe.read_bytes() == b"working"
