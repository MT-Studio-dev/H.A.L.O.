import shutil
import sys
from pathlib import Path

import pytest

from tools import licenses


def test_everything_bundled_has_a_reviewed_license_and_text():
    items = licenses.collect()
    text = licenses.render(items)
    names = {name for name, *_ in items}
    assert {"Python", "fastapi", "react", "lucide-react", "pystray"} <= names
    assert "vite" not in names and "pytest" not in names
    # Pillow brings version 2 of the GPL. The LGPL parts need the text of version 3.
    for title in ("GNU GENERAL PUBLIC LICENSE", "GNU LESSER GENERAL PUBLIC LICENSE"):
        assert f"{title}\n                       Version 3, 29 June 2007" in text
    assert "SIL OPEN FONT LICENSE" in text


def test_the_introduction_says_where_the_source_code_is():
    items = licenses.collect()
    text = licenses.introduction(items)
    versions = {name: version for name, version, *_ in items}
    for name in licenses.CONDITIONS:
        assert f"{name} {versions[name]}" in text
        assert any(
            name in line and versions[name] in line and "https://" in line
            for line in text.splitlines()
        ), name


def test_packages_that_were_only_found_in_the_program_get_a_notice(
    monkeypatch, tmp_path
):
    # PyInstaller can pick up tools of the build environment, which nobody pinned.
    monkeypatch.setattr(licenses, "bundled", lambda _folder: {"packaging", "Pillow"})
    names = [name for name, *_ in licenses.collect(tmp_path)]
    assert names.count("packaging") == 1
    assert [name.lower() for name in names].count("pillow") == 1
    monkeypatch.setattr(licenses, "PERMISSIVE", licenses.PERMISSIVE - {"MIT"})
    monkeypatch.setattr(licenses, "bundled", lambda _folder: {"pytest"})
    with pytest.raises(SystemExit, match="pytest: MIT"):
        licenses.collect(tmp_path)


def test_a_file_that_no_package_brought_stops_the_release(monkeypatch, tmp_path):
    # PyInstaller also copies DLLs from the PATH, for example from a Java installation.
    inside = tmp_path / "_internal"
    (inside / "win32").mkdir(parents=True)
    shutil.copy(Path(sys.base_prefix) / "python3.dll", inside / "Python3.DLL")
    for name in ("win32/win32api.pyd", licenses.LOCAL, "base_library.zip"):
        (inside / name).touch()
    (tmp_path / "HALO.exe").touch()
    assert licenses.strangers(tmp_path) == []
    (inside / "ucrtbase.dll").touch()
    assert licenses.strangers(tmp_path) == ["_internal/ucrtbase.dll"]
    monkeypatch.setattr(licenses, "bundled", lambda _folder: set())
    with pytest.raises(SystemExit, match="ucrtbase.dll"):
        licenses.collect(tmp_path)


@pytest.mark.parametrize(
    "package",
    [
        ("new-package", "1.0", "AGPL-3.0", ["text"]),
        ("pystray", "9.9", "Proprietary", ["text"]),
        ("silent", "1.0", "MIT", []),
        ("only-a-link", "1.0", "MIT", ["https://opensource.org/license/mit"]),
    ],
)
def test_an_unreviewed_license_stops_the_release(monkeypatch, package):
    monkeypatch.setattr(licenses, "python_packages", lambda _folder: [package])
    with pytest.raises(SystemExit, match=package[0]):
        licenses.collect()
