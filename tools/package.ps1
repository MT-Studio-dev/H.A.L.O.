param([string]$Python = "python", [string]$OutputDir = "release", [switch]$FrameView)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot)
if (!(Test-Path -LiteralPath ".\dist\index.html")) { throw "Build the frontend first with npm run build." }
$work = Join-Path $env:LOCALAPPDATA "HALOdev\build"
New-Item -ItemType Directory -Path $work -Force | Out-Null
$optional = @()
if ($FrameView) {
    & $Python tools/build_frameview.py $work
    if ($LASTEXITCODE -ne 0) { throw "FrameView adapter build failed" }
    $optional = @("--add-binary", "$work\halo-frameview.exe;.")
}
& $Python -m PyInstaller @optional --noconfirm --onefile --windowed --name HALO --icon "$PWD\public\halo.ico" --noupx --log-level WARN --workpath "$work\objects" --distpath "$OutputDir" --specpath $work --add-data "$PWD\dist;dist" --add-data "$PWD\config.example.json;." --hidden-import pystray._win32 --hidden-import uvicorn.protocols.websockets.websockets_sansio_impl --hidden-import uvicorn.protocols.http.httptools_impl --hidden-import uvicorn.lifespan.on --hidden-import uvicorn.loops.asyncio --collect-submodules comtypes --collect-submodules pycaw --collect-all zeroconf --collect-data tzdata --hidden-import winsdk.windows.networking --hidden-import winsdk.windows.networking.connectivity --hidden-import winsdk.windows.media.control --hidden-import winsdk.windows.storage.streams --hidden-import winsdk.windows.foundation --hidden-import winsdk.windows.media --hidden-import screen_brightness_control.windows --exclude-module pytest --exclude-module _pytest --exclude-module pygments --exclude-module setuptools --exclude-module pkg_resources --exclude-module winrt run_agent.py
if ($LASTEXITCODE -ne 0) { throw "Packaging failed" }
Copy-Item -LiteralPath ".\tools\Install.cmd",".\tools\Uninstall.cmd",".\tools\Shortcuts.ps1" -Destination $OutputDir -Force
& $Python tools/licenses.py $OutputDir
if ($LASTEXITCODE -ne 0) { throw "Review the third-party licenses" }
if (Test-Path ".\README.md") { Copy-Item -LiteralPath ".\README.md" -Destination $OutputDir -Force }
$previewDir = Join-Path $OutputDir "docs\preview"
New-Item -ItemType Directory -Path $previewDir -Force | Out-Null
Copy-Item -LiteralPath ".\docs\SETUP.md" -Destination (Join-Path $OutputDir "docs") -Force
Copy-Item -LiteralPath ".\docs\preview\orbit-landscape.png",".\docs\preview\orbit-portrait.png",".\docs\preview\monitor.png",".\docs\preview\weather.png" -Destination $previewDir -Force
