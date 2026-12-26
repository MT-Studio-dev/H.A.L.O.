# Compares the program folder with the source and starts it once, with test data of its own.
param([string]$OutputDir = "release")
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot
$folder = Join-Path (Resolve-Path -LiteralPath $OutputDir).Path "HALO"
$exe = Join-Path $folder "HALO.exe"
$version = (Get-Content -LiteralPath (Join-Path $root "package.json") -Raw | ConvertFrom-Json).version
foreach ($name in "HALO.exe", "LICENSE.txt", "THIRD-PARTY-NOTICES.txt") {
    if (!(Test-Path -LiteralPath (Join-Path $folder $name) -PathType Leaf)) { throw "Missing $name" }
}
$shown = (Get-Item -LiteralPath $exe).VersionInfo
if ($shown.ProductName -ne "H.A.L.O." -or $shown.ProductVersion -ne $version) {
    throw "HALO.exe says it is $($shown.ProductName) $($shown.ProductVersion)"
}
$vendor = "FvSDK_x64.dll", "PresentMon_x64.exe", "FrameViewKMD.sys"
if (Get-ChildItem -LiteralPath $folder -Recurse -File | Where-Object Name -in $vendor) {
    throw "Do not include vendor binaries in a H.A.L.O. build"
}
$assets = @(Get-ChildItem -LiteralPath (Join-Path $root "dist") -Recurse -File)
if ($assets.Name -notcontains "index.html") { throw "Build the frontend first" }
foreach ($file in $assets + (Get-Item -LiteralPath (Join-Path $root "config.example.json"))) {
    $name = $file.FullName.Substring($root.Length + 1)
    $packed = Join-Path (Join-Path $folder "_internal") $name
    if (!(Test-Path -LiteralPath $packed) -or
        (Get-FileHash -LiteralPath $packed).Hash -ne (Get-FileHash -LiteralPath $file.FullName).Hash) {
        throw "Packaged file differs from source: $name"
    }
}
Write-Output "Verified $($assets.Count) web assets and the default configuration."

# The report arrives in the working directory. Keep it out of the program folder.
$work = Join-Path ([IO.Path]::GetTempPath()) "halo-check"
New-Item -ItemType Directory -Path $work -Force | Out-Null
$report = Join-Path $work "halo-check.json"
if (Test-Path -LiteralPath $report) { Remove-Item -LiteralPath $report }
$process = Start-Process -FilePath $exe -WorkingDirectory $work -ArgumentList "--check" -WindowStyle Hidden -PassThru
$null = $process.Handle # Windows PowerShell only knows the exit code after this.
if (!$process.WaitForExit(65000) -or $process.ExitCode -ne 0) { throw "Runtime test failed or timed out" }
if (!(Test-Path -LiteralPath $report)) { throw "Runtime report is missing" }
$result = Get-Content -LiteralPath $report -Raw | ConvertFrom-Json
if ($result.error -or $result.version -ne $version -or $result.page -ne 200) {
    throw "The program failed its check: $(Get-Content -LiteralPath $report -Raw)"
}
foreach ($key in @("started","protected","paired","revoked","telemetry","sensors","stable","permissions","services","agenda","devices","pcs","firewall","ca")) {
    if (!$result.$key) { throw "Failed check $key" }
}
# GitHub's runners lose multicast packets inside one PC, so a failure there proves nothing.
if (!$result.lookup) {
    if ($env:GITHUB_ACTIONS) { Write-Warning "The .local name was not found on this runner" }
    else { throw "Failed check lookup" }
}
Write-Output "H.A.L.O. $version passed the runtime check."
