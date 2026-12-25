import pytest

from tools import licenses


def test_everything_bundled_has_a_reviewed_license_and_text():
    items = licenses.collect()
    text = licenses.render(items)
    names = {name for name, *_ in items}
    assert {"Python", "fastapi", "react", "lucide-react", "obsws-python"} <= names
    assert "vite" not in names and "pytest" not in names
    assert "GNU GENERAL PUBLIC LICENSE" in text and "SIL OPEN FONT LICENSE" in text


def test_packages_that_were_only_found_in_the_program_get_a_notice(monkeypatch):
    # PyInstaller can pick up tools of the build environment, which nobody pinned.
    monkeypatch.setattr(licenses, "bundled", lambda _exe: {"packaging", "Pillow"})
    names = [name for name, *_ in licenses.collect("HALO.exe")]
    assert names.count("packaging") == 1
    assert [name.lower() for name in names].count("pillow") == 1
    monkeypatch.setattr(licenses, "PERMISSIVE", licenses.PERMISSIVE - {"MIT"})
    monkeypatch.setattr(licenses, "bundled", lambda _exe: {"pytest"})
    with pytest.raises(SystemExit, match="pytest: MIT"):
        licenses.collect("HALO.exe")


@pytest.mark.parametrize(
    "package",
    [
        ("new-package", "1.0", "AGPL-3.0", ["text"]),
        ("pystray", "9.9", "Proprietary", ["text"]),
        ("silent", "1.0", "MIT", []),
    ],
)
def test_an_unreviewed_license_stops_the_release(monkeypatch, package):
    monkeypatch.setattr(licenses, "python_packages", lambda _exe: [package])
    with pytest.raises(SystemExit, match=package[0]):
        licenses.collect()
