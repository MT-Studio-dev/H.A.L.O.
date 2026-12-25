"""Write the license texts of everything bundled in HALO.exe. Fail on a surprise."""

import json
import re
import sys
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = re.compile(r"(licen[cs]e|copying|notice|authors)", re.IGNORECASE)
# Listed from package metadata on 24 December 2026. Read a new or changed license
# before adding it here.
PERMISSIVE = {
    "Apache-2.0",
    "Apache-2.0 OR BSD-2-Clause",
    "Apache-2.0 OR BSD-3-Clause",
    "BSD",
    "BSD-2-Clause",
    "BSD-3-Clause",
    "EPL-2.0 OR BSD-3-Clause",
    "ISC",
    "MIT",
    "MIT-0",
    "MIT-CMU",
    "OFL-1.1",
    "PSF",
    "PSF-2.0",
}
# These add conditions to sharing HALO.exe itself, not only to keeping a notice.
CONDITIONS = {
    "certifi": "MPL-2.0",
    "obsws-python": "GPL-3.0-only",
    "pystray": "LGPLv3",
    "recurring-ical-events": "LGPL-3.0-or-later",
    "x-wr-timezone": "LGPL-3.0-or-later",
    "zeroconf": "LGPL-2.1-or-later",
}
# These packages do not include a license file, or do not name their license clearly.
STATED = {
    "nvidia-ml-py": ("BSD", "https://pypi.org/project/nvidia-ml-py/"),
    "pypiwin32": ("PSF", "Installs pywin32, whose license is listed separately."),
    "WMI": ("MIT", "http://timgolden.me.uk/python/wmi.html"),
}


def plain(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def bundled(exe):
    """Packages inside the built program, including any that nobody asked for."""
    from PyInstaller.archive.readers import CArchiveReader

    archive = CArchiveReader(str(exe))
    modules = {
        name.split(".")[0]
        for entry in archive.toc
        if entry.lower().endswith(".pyz")
        for name in archive.open_embedded_archive(entry).toc
    }
    owners = metadata.packages_distributions()
    return {owner for module in modules for owner in owners.get(module, [])}


def python_packages(exe=None):
    lines = (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
    pins = dict(line.split("==") for line in lines if "==" in line)
    known = {plain(name) for name in pins}
    extra = (
        sorted(name for name in bundled(exe) if plain(name) not in known) if exe else []
    )
    for name in [*pins, *extra]:
        package = metadata.distribution(name)
        pinned = pins.get(name, package.version)
        if package.version != pinned:
            raise SystemExit(f"Install the pinned {name} {pinned} first")
        info = package.metadata
        license = info.get("License-Expression") or info.get("License") or "Unknown"
        texts = [
            package.locate_file(file).read_text(encoding="utf-8", errors="replace")
            for file in package.files or []
            if FILES.search(file.name) and file.suffix not in (".py", ".pyc")
        ]
        if name in STATED:
            license, note = STATED[name]
            texts = texts or [note]
        yield name, pinned, license.splitlines()[0].strip(), texts


def web_packages():
    lock = json.loads((ROOT / "package-lock.json").read_text(encoding="utf-8"))
    for path, item in lock["packages"].items():
        name = path.removeprefix("node_modules/")
        # Type definitions are used by the compiler and never reach the phone.
        if (
            not path
            or item.get("dev")
            or name.startswith("@types/")
            or name == "csstype"
        ):
            continue
        texts = [
            file.read_text(encoding="utf-8")
            for file in sorted((ROOT / path).iterdir())
            if FILES.search(file.name)
        ]
        yield name, item["version"], item["license"], texts


def runtime():
    base = Path(sys.base_prefix)
    python = [(base / "LICENSE.txt").read_text(encoding="utf-8")]
    tk = [
        file.read_text(encoding="utf-8", errors="replace")
        for file in sorted(base.glob("tcl/*/license.terms"))
    ]
    yield "Python", sys.version.split()[0], "PSF-2.0", python
    yield "Tcl/Tk", "8.6", "BSD", tk


def collect(exe=None):
    items = [*runtime(), *python_packages(exe), *web_packages()]
    problems = []
    for name, _version, license, texts in items:
        if CONDITIONS.get(name, license) != license:
            problems.append(f"{name} changed its license to {license}")
        elif name not in CONDITIONS and license not in PERMISSIVE:
            problems.append(f"Review the license of {name}: {license}")
        if not any(text.strip() for text in texts):
            problems.append(f"{name} has no license text")
    if problems:
        raise SystemExit("\n".join(problems))
    return items


def render(items):
    rule = "=" * 72
    lines = [
        "H.A.L.O. includes the following third-party software.",
        "",
        *(f"{name} {version}   {license}" for name, version, license, _ in items),
    ]
    for name, version, license, texts in items:
        lines += ["", rule, f"{name} {version}   {license}", rule, ""]
        lines += ["\n\n".join(text.strip() for text in texts)]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    found = collect(folder / "HALO.exe")
    target = folder / "THIRD-PARTY-NOTICES.txt"
    target.write_text(render(found), encoding="utf-8")
    print(f"Wrote notices for {len(found)} components.")
    for package, license in CONDITIONS.items():
        print(f"Extra conditions apply: {package} ({license})")
