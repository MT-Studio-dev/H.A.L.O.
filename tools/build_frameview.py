"""Build the optional local FrameView adapter from the installed public SDK."""

import os
import shutil
import subprocess
import sys
from pathlib import Path


def build(output):
    sdk = (
        Path(os.environ["ProgramFiles"])
        / "NVIDIA Corporation/FrameViewSDK/SDK/Public_Release"
    )
    finder = (
        Path(os.environ["ProgramFiles(x86)"])
        / "Microsoft Visual Studio/Installer/vswhere.exe"
    )
    if not (sdk / "FvSDK.h").is_file() or not finder.is_file():
        raise SystemExit(
            "FrameView SDK and Visual Studio x64 C++ tools are required for -FrameView."
        )
    installation = subprocess.check_output(
        [
            finder,
            "-latest",
            "-products",
            "*",
            "-requires",
            "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
            "-property",
            "installationPath",
        ],
        text=True,
    ).strip()
    if not installation:
        raise SystemExit("Visual Studio C++ build tools are missing.")
    setup = Path(installation) / "VC/Auxiliary/Build/vcvars64.bat"
    environment = os.environ.copy()
    output.mkdir(parents=True, exist_ok=True)
    for line in subprocess.check_output(
        f'cmd.exe /d /s /c "call "{setup}" >nul && set"', text=True, errors="replace"
    ).splitlines():
        if "=" in line and not line.startswith("="):
            key, value = line.split("=", 1)
            environment[key.upper()] = value
    compiler = shutil.which("cl.exe", path=environment["PATH"])
    if not compiler:
        raise SystemExit("Missing x64 C++ compiler.")
    subprocess.run(
        [
            compiler,
            "/nologo",
            "/EHsc",
            "/MT",
            "/O2",
            "/std:c++17",
            f"/I{sdk}",
            Path(__file__).resolve().with_name("frameview.cpp"),
            sdk / "FvSDK_x64.lib",
            "shell32.lib",
            "ole32.lib",
            "uuid.lib",
            "/Fe:halo-frameview.exe",
        ],
        cwd=output,
        env=environment,
        check=True,
    )


if __name__ == "__main__":
    build(Path(sys.argv[1]))
