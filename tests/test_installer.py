"""Run the real .cmd wrappers against a harmless stand-in for Shortcuts.ps1."""

import shutil
import subprocess
from pathlib import Path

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
