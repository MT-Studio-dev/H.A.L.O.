"""Write the license texts of everything in the program folder. Fail on a surprise."""

import json
import re
import sys
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# The introduction, and texts that a component does not ship as a file of its own.
NOTICES = ROOT / "tools" / "notices"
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
    # The exception lifts the GPL from programs that PyInstaller builds.
    "GPL-2.0-or-later WITH Bootloader-exception",
    "ISC",
    "MIT",
    "MIT-0",
    "MIT-CMU",
    "OFL-1.1",
    "PSF",
    "PSF-2.0",
}
# These add conditions to sharing H.A.L.O. itself, not only to keeping a notice.
# The introduction in tools/notices meets them. Read it again before adding one.
CONDITIONS = {
    "certifi": "MPL-2.0",
    "pystray": "LGPLv3",
    "recurring-ical-events": "LGPL-3.0-or-later",
    "x-wr-timezone": "LGPL-3.0-or-later",
    "zeroconf": "LGPL-2.1-or-later",
}
# These packages do not name their license clearly.
STATED = {
    "nvidia-ml-py": "BSD-3-Clause",
    "pywin32": "BSD-3-Clause",
    "WMI": "MIT",
}
# Only in local builds with -FrameView, which are not for sharing.
LOCAL = "halo-frameview.exe"


def plain(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def bundled(folder):
    """Packages inside the built program, including any that nobody asked for."""
    from PyInstaller.archive.readers import CArchiveReader

    archive = CArchiveReader(str(folder / "HALO.exe"))
    modules = {
        name.split(".")[0]
        for entry in archive.toc
        if entry.lower().endswith(".pyz")
        for name in archive.open_embedded_archive(entry).toc
    }
    owners = metadata.packages_distributions()
    return {owner for module in modules for owner in owners.get(module, [])}


def strangers(folder):
    """Programs and DLLs that PyInstaller found on this PC, for example in a Java folder."""
    base = Path(sys.base_prefix)
    known = {"halo.exe", LOCAL}
    for where in ("", "DLLs"):
        known |= {file.name.lower() for file in (base / where).iterdir()}
    for package in metadata.distributions():
        known |= {file.name.lower() for file in package.files or []}
    return sorted(
        file.relative_to(folder).as_posix()
        for file in folder.rglob("*")
        if file.suffix.lower() in (".dll", ".exe", ".pyd")
        and file.name.lower() not in known
    )


def extra(name):
    file = NOTICES / f"{name}.txt"
    return [file.read_text(encoding="utf-8")] if file.is_file() else []


def package_texts(package):
    texts = [
        package.locate_file(file).read_text(encoding="utf-8", errors="replace")
        for file in package.files or []
        if (FILES.search(file.name) or ".dist-info/licenses/" in file.as_posix())
        and file.suffix not in (".py", ".pyc")
    ]
    return list(dict.fromkeys(texts))


def python_packages(folder=None):
    lines = (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
    pins = dict(line.split("==") for line in lines if "==" in line)
    known = {plain(name) for name in pins}
    inside = bundled(folder) if folder else []
    found = sorted(name for name in inside if plain(name) not in known)
    for name in [*pins, *found]:
        package = metadata.distribution(name)
        pinned = pins.get(name, package.version)
        if package.version != pinned:
            raise SystemExit(f"Install the pinned {name} {pinned} first")
        if all(".dist-info/" in file.as_posix() for file in package.files or []):
            continue  # pypiwin32 has no code of its own. It only installs pywin32.
        info = package.metadata
        license = (
            STATED.get(name)
            or info.get("License-Expression")
            or info.get("License")
            or "Unknown"
        )
        texts = [*package_texts(package), *extra(name)]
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
        yield name, item["version"], item["license"], [*texts, *extra(name)]


def runtime():
    base = Path(sys.base_prefix)
    python = [(base / "LICENSE.txt").read_text(encoding="utf-8"), *extra("Python")]
    tk = [
        file.read_text(encoding="utf-8", errors="replace")
        for file in sorted(base.glob("tcl/*/license.terms"))
    ]
    yield "Python", sys.version.split()[0], "PSF-2.0", python
    yield "Tcl/Tk", "8.6", "BSD", tk
    builder = metadata.distribution("pyinstaller")
    license = "GPL-2.0-or-later WITH Bootloader-exception"
    yield "PyInstaller", builder.version, license, package_texts(builder)


def collect(folder=None):
    items = [*runtime(), *python_packages(folder), *web_packages()]
    problems = []
    for name, _version, license, texts in items:
        if CONDITIONS.get(name, license) != license:
            problems.append(f"{name} changed its license to {license}")
        elif name not in CONDITIONS and license not in PERMISSIVE:
            problems.append(f"Review the license of {name}: {license}")
        # Some packages only name their license or link to it. That is not enough.
        if len("".join(texts)) < 500:
            problems.append(f"{name} has no license text")
    if folder:
        problems += [f"No package brought {name}" for name in strangers(folder)]
    if problems:
        raise SystemExit("\n".join(problems))
    return items


def introduction(items):
    """Name the exact versions, because the LGPL and MPL parts need their source code."""
    versions = {re.sub(r"\W", "_", name): version for name, version, *_ in items}
    package = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
    text = (NOTICES / "_intro.txt").read_text(encoding="utf-8")
    return text.format(halo=package["version"], **versions)


def render(items):
    rule = "=" * 72
    lines = [
        introduction(items),
        rule,
        "The parts, their versions and licenses",
        rule,
        "",
        *(f"{name} {version}   {license}" for name, version, license, _ in items),
    ]
    for name, version, license, texts in items:
        lines += ["", rule, f"{name} {version}   {license}", rule, ""]
        lines += ["\n\n".join(text.strip() for text in texts)]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    found = collect(folder)
    target = folder / "THIRD-PARTY-NOTICES.txt"
    target.write_text(render(found), encoding="utf-8")
    print(f"Wrote notices for {len(found)} components.")
    for package, license in CONDITIONS.items():
        print(f"Extra conditions apply: {package} ({license})")
