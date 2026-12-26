param([string]$Python = "python", [string]$OutputDir = "release")
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot
$release = (Resolve-Path -LiteralPath $OutputDir).Path
$exe = Join-Path $release "HALO.exe"
$version = (Get-Content -LiteralPath (Join-Path $root "package.json") -Raw | ConvertFrom-Json).version
$files = @(
    "HALO.exe", "README.md", "THIRD-PARTY-NOTICES.txt", "Install.cmd", "Uninstall.cmd", "Shortcuts.ps1",
    "docs/SETUP.md", "docs/preview/orbit-landscape.png", "docs/preview/orbit-portrait.png",
    "docs/preview/monitor.png", "docs/preview/weather.png"
)
foreach ($name in $files) {
    if (!(Test-Path -LiteralPath (Join-Path $release $name) -PathType Leaf)) {
        throw "Missing $name"
    }
}
@'
from pathlib import Path
from sys import argv
from PyInstaller.archive.readers import CArchiveReader

root = Path(argv[1])
archive = CArchiveReader(argv[2])
files = {k.replace(chr(92), "/"): k for k in archive.toc}
if any(Path(f).name.lower() in {"fvsdk_x64.dll", "presentmon_x64.exe", "frameviewkmd.sys"} for f in files):
    raise SystemExit("Do not include vendor binaries in a H.A.L.O. build")
assets = [p for p in (root / "dist").rglob("*") if p.is_file()]
if not (root / "dist/index.html").is_file():
    raise SystemExit("Build the frontend first")
for path in [*assets, root / "config.example.json"]:
    name = path.relative_to(root).as_posix()
    if name not in files or archive.extract(files[name]) != path.read_bytes():
        raise SystemExit(f"Packaged file differs from source: {name}")
print(f"Verified {len(assets)} web assets and the default configuration.")
'@ | & $Python - $root $exe
if ($LASTEXITCODE -ne 0) { throw "Asset verification failed" }
$started = Get-Date
$process = Start-Process -FilePath $exe -WorkingDirectory $release -ArgumentList "--check" -WindowStyle Hidden -PassThru
if (!$process.WaitForExit(65000) -or $process.ExitCode -ne 0) { throw "Runtime test failed or timed out" }
$report = Get-Item -LiteralPath (Join-Path $release "halo-check.json")
if ($report.LastWriteTime -lt $started) { throw "Runtime report is missing" }
$result = Get-Content -LiteralPath $report.FullName -Raw | ConvertFrom-Json
if ($result.error -or $result.version -ne $version -or $result.page -ne 200) { throw "Inspect halo-check.json" }
foreach ($key in @("started","protected","paired","revoked","telemetry","sensors","stable","permissions","services","agenda","devices","pcs","firewall","ca")) {
    if (!$result.$key) { throw "Failed check $key" }
}
# GitHub's runners lose multicast packets inside one PC, so a failure there proves nothing.
if (!$result.lookup) {
    if ($env:GITHUB_ACTIONS) { Write-Warning "The .local name was not found on this runner" }
    else { throw "Failed check lookup" }
}
$checksums = foreach ($name in $files) {
    $hash = (Get-FileHash -LiteralPath (Join-Path $release $name) -Algorithm SHA256).Hash.ToLowerInvariant()
    "$hash  $name"
}
Set-Content -LiteralPath (Join-Path $release "SHA256SUMS.txt") -Value $checksums -Encoding Ascii
Write-Output "H.A.L.O. $version passed the runtime check. SHA256SUMS.txt is ready."
