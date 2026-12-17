param([switch]$Install,[switch]$Uninstall)
$ErrorActionPreference = "Stop"
$folder = Join-Path $env:LOCALAPPDATA "Programs\MT Studio\HALO"
$exe = Join-Path $folder "HALO.exe"
$programs = Join-Path ([Environment]::GetFolderPath('Programs')) 'H.A.L.O. by MT Studio.lnk'
$startup = Join-Path ([Environment]::GetFolderPath('Startup')) 'H.A.L.O. by MT Studio.lnk'
$shell = New-Object -ComObject WScript.Shell
function New-HaloShortcut([string]$Path) {
    $link = $shell.CreateShortcut($Path)
    $link.TargetPath = $exe
    $link.WorkingDirectory = $folder
    $link.IconLocation = "$exe,0"
    $link.Save()
}
function Remove-HaloShortcut([string]$Path) {
    if ((Test-Path -LiteralPath $Path) -and ($shell.CreateShortcut($Path).TargetPath -eq $exe)) {
        Remove-Item -LiteralPath $Path
    }
}
if ($Install) {
    New-Item -ItemType Directory -Path $folder -Force | Out-Null
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot "HALO.exe") -Destination $exe -Force
    New-HaloShortcut $programs
    if ((Read-Host "Start H.A.L.O. at Windows sign-in? [y/N]") -eq 'y') {
        New-HaloShortcut $startup
    } else { Remove-HaloShortcut $startup }
    Write-Host "H.A.L.O. is installed. Open it from Start."
}
if ($Uninstall) {
    Remove-HaloShortcut $programs
    Remove-HaloShortcut $startup
    if (Test-Path -LiteralPath $exe) { Remove-Item -LiteralPath $exe }
    Write-Host "H.A.L.O. removed. Your settings and files remain under %LOCALAPPDATA%\MT Studio\HALO."
}
