"""Read ASUS-reported RPM only. The PC user explicitly starts the optional WMI reader."""

import mmap
import secrets
import struct
import subprocess
import time
import winreg
from pathlib import Path

import pywintypes
import win32api
import win32event
from win32com.shell import shell, shellcon

# Some ASUS drivers restrict root\wmi to administrators. Keep the browser, server,
# and Windows panel non-elevated. The reader accepts no paths, IDs or commands.
# The first word is a heartbeat from the agent. The reader stops if it goes away.
READER = r"""
$ErrorActionPreference = 'Stop'
$env:PSModulePath = $PSHOME + '\Modules' # Not from Documents, where every program can write.
$map = [System.IO.MemoryMappedFiles.MemoryMappedFile]::OpenExisting('MAP_NAME')
$view = $map.CreateViewAccessor()
try {
    $asus = Get-CimInstance -Namespace root/wmi -ClassName AsusAtkWmi_WMNB -OperationTimeoutSec 5 | Select-Object -First 1
    if (!$asus) { exit 2 }
    $last = -1
    $missed = 0
    $sequence = 0
    while ($missed -lt 4) {
        $beat = $view.ReadInt32(0)
        if ($beat -eq 0) { break }
        if ($beat -eq $last) { $missed++ } else { $missed = 0 }
        $last = $beat
        $offset = 4
        foreach ($id in @(0x00110013, 0x00110014)) {
            $value = 0
            try {
                $data = Invoke-CimMethod -InputObject $asus -MethodName DSTS -Arguments @{ Device_ID = [uint32]$id } -OperationTimeoutSec 5
                $value = [int]($data.device_status -band 0x1ffff)
            } catch { $value = 0 }
            $view.Write($offset, [int]$value)
            $offset += 4
        }
        $sequence++
        $view.Write(12, [int]$sequence)
        Start-Sleep -Seconds 3
    }
} finally {
    $view.Dispose()
    $map.Dispose()
}
"""


def fans(cpu, gpu):
    # ASUS DSTS returns a presence bit and speeds in hundreds of RPM.
    return [
        {"name": name, "rpm": (word & 0xFFFF) * 100}
        for name, word in (("CPU fan", cpu), ("GPU fan", gpu))
        if 0x10000 <= word <= 0x10000 + 150
    ]


class AsusFans:
    def __init__(self):
        self.supported = False
        try:
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\BIOS"
            ) as bios:
                self.supported = (
                    "asus"
                    in winreg.QueryValueEx(bios, "SystemManufacturer")[0].casefold()
                )
        except OSError:
            pass
        self.memory = self.process = None
        self.status = ""
        self.last = self.seen = 0
        self.data = {}

    def start(self):
        if self.memory is not None:
            return
        name = "Local\\HALOFans" + secrets.token_hex(16)
        self.memory = mmap.mmap(-1, 16, tagname=name)
        self.memory[:4] = struct.pack("<i", 1)
        exe = (
            Path(win32api.GetSystemDirectory())
            / "WindowsPowerShell/v1.0/powershell.exe"
        )
        args = [
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            READER.replace("MAP_NAME", name),
        ]
        try:
            proc = shell.ShellExecuteEx(
                fMask=shellcon.SEE_MASK_NOCLOSEPROCESS,
                lpVerb="runas",
                lpFile=str(exe),
                lpParameters=subprocess.list2cmdline(args),
                nShow=0,
            )
        except (OSError, pywintypes.error):
            self.close()
            self.status = "Windows did not start the ASUS reader."
            return
        self.process = proc["hProcess"]
        self.status = "Checking the ASUS fan sensors…"
        self.seen = time.monotonic()

    def poll(self):
        if self.memory is None or self.process is None:
            return
        if win32event.WaitForSingleObject(self.process, 0) == win32event.WAIT_OBJECT_0:
            self.close()
            self.status = "ASUS WMI is unavailable."
            return
        beat, cpu, gpu, seq = struct.unpack("<4i", self.memory[:])
        self.memory[:4] = struct.pack("<i", beat % 1000000 + 1)
        if self.last != seq:
            self.last, self.seen = seq, time.monotonic()
            result = fans(cpu, gpu)
            if result:
                self.data = {"fans": result}
                self.status = "  ·  ".join(
                    f"{f['name']} {f['rpm']} RPM" for f in result
                )
            else:
                self.data = {}
                if seq >= 3:
                    self.close()
                    self.status = "Firmware reported no supported ASUS fans."
        elif time.monotonic() - self.seen > 12:
            self.close()
            self.status = "ASUS fan readings timed out."

    def close(self):
        if self.memory is not None:
            self.memory[:4] = bytes(4)
            self.memory.close()
        if self.process is not None:
            self.process.Close()
        self.process = self.memory = None
        self.last = 0
        self.status = ""
        self.data = {}
