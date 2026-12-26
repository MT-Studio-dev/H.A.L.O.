"""Write what Windows shows about HALO.exe, for example in Task Manager and the firewall prompt."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEXT = """VSVersionInfo(
  ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}, mask=0x3F, flags=0x0,
    OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable("040904B0", [
      StringStruct("CompanyName", "MT Studio"),
      StringStruct("FileDescription", "H.A.L.O."),
      StringStruct("FileVersion", "{version}"),
      StringStruct("LegalCopyright", "MT Studio, MIT license"),
      StringStruct("OriginalFilename", "HALO.exe"),
      StringStruct("ProductName", "H.A.L.O."),
      StringStruct("ProductVersion", "{version}"),
    ])]),
    VarFileInfo([VarStruct("Translation", [1033, 1200])]),
  ],
)
"""


def render(version):
    # Windows only knows four numbers. A test build has those of the version it leads to.
    numbers = tuple(int(part) for part in version.partition("-")[0].split(".")) + (0,)
    return TEXT.format(numbers=numbers, version=version)


if __name__ == "__main__":
    package = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
    Path(sys.argv[1]).write_text(render(package["version"]), encoding="utf-8")
