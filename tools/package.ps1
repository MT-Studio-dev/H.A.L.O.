# Builds the program folder: HALO.exe with everything it needs, for a PC without Python.
param([string]$Python = "python", [string]$OutputDir = "release", [switch]$FrameView)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot)
if (!(Test-Path -LiteralPath ".\dist\index.html")) { throw "Build the frontend first with npm run build." }
$work = Join-Path $env:LOCALAPPDATA "HALOdev\build"
New-Item -ItemType Directory -Path $work, $OutputDir -Force | Out-Null
$OutputDir = (Resolve-Path -LiteralPath $OutputDir).Path
$folder = Join-Path $OutputDir "HALO"
$Python = (Get-Command $Python -ErrorAction Stop).Source
$options = @(
    "--noconfirm", "--onedir", "--windowed", "--noupx", "--log-level", "WARN"
    "--name", "HALO", "--icon", "$PWD\public\halo.ico", "--version-file", "$work\version.txt"
    "--workpath", "$work\objects", "--specpath", $work, "--distpath", $OutputDir
    "--add-data", "$PWD\dist;dist", "--add-data", "$PWD\config.example.json;."
    "--collect-all", "zeroconf", "--collect-data", "tzdata"
)
foreach ($name in "comtypes", "pycaw") { $options += "--collect-submodules", $name }
# These are only imported by name while the program runs, so PyInstaller cannot see them.
foreach ($name in @(
        "pystray._win32", "screen_brightness_control.windows"
        "uvicorn.lifespan.on", "uvicorn.loops.asyncio", "uvicorn.protocols.http.httptools_impl"
        "uvicorn.protocols.websockets.websockets_sansio_impl"
        "winsdk.windows.foundation", "winsdk.windows.media", "winsdk.windows.media.control"
        "winsdk.windows.networking", "winsdk.windows.networking.connectivity"
        "winsdk.windows.storage.streams"
    )) { $options += "--hidden-import", $name }
foreach ($name in "pytest", "_pytest", "pygments", "setuptools", "pkg_resources", "winrt") {
    $options += "--exclude-module", $name
}
if ($FrameView) {
    & $Python tools/build_frameview.py $work
    if ($LASTEXITCODE -ne 0) { throw "FrameView adapter build failed" }
    $options += "--add-binary", "$work\halo-frameview.exe;."
}
& $Python tools/version.py "$work\version.txt"
if ($LASTEXITCODE -ne 0) { throw "Writing the version details failed" }
# PyInstaller also copies DLLs that it finds on the PATH, for example those of a Java folder.
$path = $env:PATH
try {
    $env:PATH = "$env:SystemRoot\System32;$env:SystemRoot"
    & $Python -m PyInstaller @options run_agent.py
}
finally { $env:PATH = $path }
if ($LASTEXITCODE -ne 0) { throw "Packaging failed" }
Copy-Item -LiteralPath ".\LICENSE" -Destination (Join-Path $folder "LICENSE.txt")
& $Python tools/licenses.py $folder
if ($LASTEXITCODE -ne 0) { throw "Review the third-party licenses" }
Write-Output "The program is in $folder"
