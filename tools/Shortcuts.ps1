param(
    [switch]$Install,
    [switch]$Uninstall,
    # Tests pass temporary folders. Install.cmd and Uninstall.cmd always use these defaults.
    [string]$Folder = (Join-Path $env:LOCALAPPDATA "Programs\MT Studio\HALO"),
    [string]$Programs = [Environment]::GetFolderPath('Programs'),
    [string]$Startup = [Environment]::GetFolderPath('Startup'),
    [int]$Patience = 10
)
$ErrorActionPreference = "Stop"
$exe = Join-Path $Folder "HALO.exe"
$menuLink = Join-Path $Programs 'H.A.L.O. by MT Studio.lnk'
$startupLink = Join-Path $Startup 'H.A.L.O. by MT Studio.lnk'
# WScript.Shell cannot store a user folder name outside the system's alphabet.
$shell = New-Object -ComObject Shell.Application
function Get-HaloLink([string]$Path) {
    $shell.Namespace((Split-Path $Path)).ParseName((Split-Path $Path -Leaf)).GetLink
}
function New-HaloShortcut([string]$Path) {
    if (!(Test-Path -LiteralPath $Path)) { [IO.File]::WriteAllBytes($Path, @()) }
    $link = Get-HaloLink $Path
    $link.Path = $exe
    $link.WorkingDirectory = $Folder
    $link.SetIconLocation($exe, 0)
    $link.Save()
}
function Test-HaloShortcut([string]$Path) {
    (Test-Path -LiteralPath $Path) -and ((Get-HaloLink $Path).Path -eq $exe)
}
function Remove-HaloShortcut([string]$Path) {
    if (Test-HaloShortcut $Path) { Remove-Item -LiteralPath $Path }
}
function Test-InUse([string]$Path) {
    # A running program cannot be opened for writing, even if Windows hides its path.
    if (!(Test-Path -LiteralPath $Path)) { return $false }
    try { [IO.File]::Open($Path, "Open", "ReadWrite", "None").Close(); $false } catch { $true }
}
# After Stop & quit, the program can take a few more seconds to end.
for ($i = 0; $i -lt $Patience -and (Test-InUse $exe); $i++) {
    if (!$i) { Write-Host "Waiting for H.A.L.O. to close..." }
    Start-Sleep 1
}
if (Test-InUse $exe) {
    Write-Host "H.A.L.O. is running. Open it from the system tray, choose Stop & quit, then try again."
    exit 1
}
if ($Install) {
    New-Item -ItemType Directory -Path $Folder -Force | Out-Null
    # Finish copying before replacing, so an interrupted update keeps the working copy.
    $new = "$exe.new"
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot "HALO.exe") -Destination $new -Force
    Move-Item -LiteralPath $new -Destination $exe -Force
    New-HaloShortcut $menuLink
    # An update must not switch off a choice that was made before.
    $atSignIn = Test-HaloShortcut $startupLink
    $choices = if ($atSignIn) { "[Y/n]" } else { "[y/N]" }
    $answer = Read-Host "Start H.A.L.O. at Windows sign-in? $choices"
    if ($answer) { $atSignIn = $answer -match '^\s*y' }
    if ($atSignIn) { New-HaloShortcut $startupLink } else { Remove-HaloShortcut $startupLink }
    Write-Host "H.A.L.O. is installed. Open it from Start."
}
if ($Uninstall) {
    Remove-HaloShortcut $menuLink
    Remove-HaloShortcut $startupLink
    foreach ($file in $exe, "$exe.new") {
        if (Test-Path -LiteralPath $file) { Remove-Item -LiteralPath $file }
    }
    if ((Test-Path -LiteralPath $Folder) -and !(Get-ChildItem -LiteralPath $Folder -Force)) {
        Remove-Item -LiteralPath $Folder
    }
    Write-Host "H.A.L.O. removed. Your settings and files remain under %LOCALAPPDATA%\MT Studio\HALO."
    Write-Host "If you allowed H.A.L.O. in Windows Firewall, you can now remove that rule."
}
