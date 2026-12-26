# Packs the program folder of tools/package.ps1 into HALO-Setup-<version>.exe.
# Needs Inno Setup 6, version 6.7.1 or newer, from https://jrsoftware.org/isinfo.php
param([string]$OutputDir = "release", [string]$Compiler = "iscc")
$ErrorActionPreference = "Stop"
$root = Split-Path (Split-Path $PSScriptRoot)
$OutputDir = (Resolve-Path -LiteralPath $OutputDir).Path
$folder = Join-Path $OutputDir "HALO"
$version = (Get-Content -LiteralPath (Join-Path $root "package.json") -Raw | ConvertFrom-Json).version
$packed = (Get-Item -LiteralPath (Join-Path $folder "HALO.exe")).VersionInfo.ProductVersion
if ($packed -ne $version) { throw "The program folder contains version $packed. Package $version first." }
if (!(Get-Command $Compiler -ErrorAction SilentlyContinue)) {
    $Compiler = Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"
}
& $Compiler /Qp "/DVersion=$version" "/DProgram=$folder" "/O$OutputDir" (Join-Path $PSScriptRoot "halo.iss")
if ($LASTEXITCODE -ne 0) { throw "Building the installer failed" }
$setup = Get-Item -LiteralPath (Join-Path $OutputDir "HALO-Setup-$version.exe")
$hash = (Get-FileHash -LiteralPath $setup.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
[IO.File]::WriteAllText("$($setup.FullName).sha256", "$hash  $($setup.Name)`n")
Copy-Item -LiteralPath (Join-Path $folder "THIRD-PARTY-NOTICES.txt") -Destination $OutputDir -Force
Write-Output "$($setup.Name)   $([math]::Round($setup.Length / 1MB, 1)) MB   SHA-256 $hash"
