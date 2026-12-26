# Installs, updates and removes H.A.L.O. for real: twice by its buttons, as people do, and silently.
param([string]$OutputDir = "release", [string]$Logs = "installer-logs")
$ErrorActionPreference = "Stop"
if (!$env:GITHUB_ACTIONS) { throw "Only for GitHub's runner: this deletes the H.A.L.O. settings of the Windows account." }
$root = Split-Path (Split-Path $PSScriptRoot)
$version = (Get-Content -LiteralPath (Join-Path $root "package.json") -Raw | ConvertFrom-Json).version
$built = Join-Path (Resolve-Path -LiteralPath $OutputDir).Path "HALO"
$setup = (Resolve-Path -LiteralPath (Join-Path $OutputDir "HALO-Setup-$version.exe")).Path
$Logs = (New-Item -ItemType Directory -Path $Logs -Force).FullName
$app = "$env:LOCALAPPDATA\Programs\MT Studio\HALO"
$exe = "$app\HALO.exe"
$data = "$env:LOCALAPPDATA\MT Studio\HALO"
$entry = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\{42856B80-FBD3-494E-B601-C56D7346737C}_is1"
$menu, $startup, $desktop = foreach ($place in "Programs", "Startup", "Desktop") {
    Join-Path ([Environment]::GetFolderPath($place)) "H.A.L.O. by MT Studio.lnk"
}
. (Join-Path $PSScriptRoot "press.ps1")

function Wait-Until([string]$What, [scriptblock]$Condition) {
    for ($i = 0; $i -lt 120; $i++) {
        if (& $Condition) { Write-Host "ok  $What"; return }
        Start-Sleep -Milliseconds 500
    }
    Save-Picture "failed"
    throw "Failed: $What"
}
function Confirm-That([string]$What, [bool]$Condition) {
    if (!$Condition) { Save-Picture "failed"; throw "Failed: $What" }
    Write-Host "ok  $What"
}
function Invoke-Quiet([string]$File, [string]$Step, [int]$Expected = 0, [string[]]$More = @()) {
    $options = @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/LOG=`"$Logs\$Step.log`"") + $More
    # Not Start-Process -Wait: it would also wait for the H.A.L.O. that an update starts again.
    $process = Start-Process -FilePath $File -ArgumentList $options -PassThru
    $null = $process.Handle # Windows PowerShell only knows the exit code after this.
    if (!$process.WaitForExit(180000)) { $process.Kill(); throw "$Step did not end" }
    if ($process.ExitCode -ne $Expected) {
        Get-Content -LiteralPath "$Logs\$Step.log" -Tail 40
        throw "$Step ended with code $($process.ExitCode) instead of $Expected"
    }
}
function Push-Button([string]$Title, [string]$Button, [string]$Picture) {
    Wait-Until "$Title shows $Button" { [Halo.Desktop]::Find($Title, $Button) -ne [IntPtr]::Zero }
    if ($Picture) { Start-Sleep 1; Save-Picture $Picture }
    [Halo.Desktop]::Press([Halo.Desktop]::Find($Title, $Button))
}
function Get-Answer {
    try { (Invoke-WebRequest http://127.0.0.1:8765/ -UseBasicParsing -TimeoutSec 5).StatusCode -eq 200 } catch { $false }
}
function Get-Files([string]$Folder) {
    Get-ChildItem -LiteralPath $Folder -Recurse -File | Where-Object Name -notlike "unins000.*" | Sort-Object FullName |
        ForEach-Object { "$($_.FullName.Substring($Folder.Length + 1)) $((Get-FileHash -LiteralPath $_.FullName).Hash)" }
}
function Confirm-Removed([string]$Step) {
    # The exit code arrives before the last files are gone.
    Wait-Until "$Step removed the program" { !(Test-Path -LiteralPath $app) }
    Confirm-That "$Step removed shortcuts and the entry in Windows" (!(Test-Path $menu) -and
        !(Test-Path $startup) -and !(Test-Path $desktop) -and !(Test-Path -LiteralPath $entry))
}

if ((Test-Path -LiteralPath $app) -or (Test-Path -LiteralPath $data) -or (Test-Path -LiteralPath $entry)) { throw "This PC is not clean" }
# This PC never asks for administrator rights, so read what the installer would ask for.
Confirm-That "Setup needs no administrator rights" ([Text.Encoding]::ASCII.GetString([IO.File]::ReadAllBytes($setup)) -match 'level="asInvoker"')

# The way most people install it. The end page opens H.A.L.O.
Start-Process -FilePath $setup -ArgumentList "/LOG=`"$Logs\first.log`""
Push-Button "Setup*H.A.L.O.*" "Install" "first-1-choices"
Push-Button "Setup*H.A.L.O.*" "Finish" "first-2-end"
Wait-Until "H.A.L.O. opens after the installation" { Get-Answer }
Start-Sleep 5
Save-Picture "first-3-program"
Confirm-That "every file is the one that passed the checks" (!(Compare-Object (Get-Files $built) (Get-Files $app)))
Confirm-That "it starts with Windows and adds no desktop icon" ((Test-Path $menu) -and (Test-Path $startup) -and !(Test-Path $desktop))
$shell = New-Object -ComObject WScript.Shell
Confirm-That "it starts with Windows without its window" ($shell.CreateShortcut($startup).Arguments -eq "--tray")
$info = Get-ItemProperty -LiteralPath $entry
Confirm-That "entry in Windows" ($info.DisplayName -eq "H.A.L.O." -and $info.Publisher -eq "MT Studio" -and
    $info.DisplayVersion -eq $version -and $info.DisplayIcon -eq $exe -and $info.HelpLink -and $info.URLUpdateInfo)

$before = (Get-Process HALO).Id
Invoke-Quiet $setup "running"
Wait-Until "a silent update ends H.A.L.O. and starts it again" {
    $now = Get-Process HALO -ErrorAction SilentlyContinue
    $now -and !(Compare-Object @($now.Id) @($before) -IncludeEqual -ExcludeDifferent) -and (Get-Answer)
}
Invoke-Quiet $setup "choices" 0 '/MERGETASKS="!startup,desktopicon"'
Confirm-That "choices from the command line" (!(Test-Path $startup) -and (Test-Path $desktop))
Set-Content -LiteralPath "$app\_internal\old.py" "old"
Invoke-Quiet $setup "update"
Confirm-That "an update keeps the choices" (!(Test-Path $startup) -and (Test-Path $desktop))
Confirm-That "an update removes old files" (!(Test-Path "$app\_internal\old.py"))
Set-Content -LiteralPath "$data\Inbox\photo.jpg" "received"
Invoke-Quiet "$app\unins000.exe" "remove"
Confirm-Removed "remove"
Confirm-That "removal ends H.A.L.O." (!(Get-Process HALO -ErrorAction SilentlyContinue))
Confirm-That "silent removal keeps the settings" (Test-Path "$data\config.json")

# What Install.cmd of the versions up to 0.2.4 left behind: one file and two shortcuts. This
# stand-in does not know --quit either, so somebody has to end it.
New-Item -ItemType Directory -Path $app -Force | Out-Null
Copy-Item "$env:WINDIR\System32\PING.EXE" $exe
foreach ($path in $menu, $startup) { $link = $shell.CreateShortcut($path); $link.TargetPath = $exe; $link.Save() }
$busy = Start-Process $exe "-n 600 127.0.0.1" -WindowStyle Hidden -PassThru
Invoke-Quiet $setup "blocked" 7
Confirm-That "a running copy stops a silent update before any change" (!$busy.HasExited -and !(Test-Path "$app\_internal"))
Set-ItemProperty HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize AppsUseLightTheme 0 -Type DWord
Start-Process -FilePath $setup -ArgumentList "/LOG=`"$Logs\takeover.log`""
Push-Button "Setup*H.A.L.O.*" "Install" "takeover-1-choices"
Wait-Until "Setup says that H.A.L.O. still runs" { [Halo.Desktop]::Find("Setup*", "Try again") -ne [IntPtr]::Zero }
Start-Sleep 1
Save-Picture "takeover-2-running"
$busy.Kill(); $busy.WaitForExit()
Push-Button "Setup*" "Try again"
Push-Button "Setup*H.A.L.O.*" "Finish" "takeover-3-end"
Wait-Until "H.A.L.O. opens after the update" { Get-Answer }
Confirm-That "it takes over the choices of Install.cmd" ((Test-Path $startup) -and !(Test-Path $desktop) -and
    $shell.CreateShortcut($startup).Arguments -eq "--tray")

# Removal by its buttons, while H.A.L.O. runs and with its settings.
Start-Process -FilePath "$app\unins000.exe" -ArgumentList "/LOG=`"$Logs\remove-all.log`""
Push-Button "H.A.L.O.*Uninstall" "Yes" "remove-1-question"
Wait-Until "it asks about the settings" { [Halo.Desktop]::Find("H.A.L.O.*Uninstall", "No") -ne [IntPtr]::Zero -and !(Test-Path -LiteralPath $exe) }
Push-Button "H.A.L.O.*Uninstall" "Yes" "remove-2-settings"
Push-Button "H.A.L.O.*Uninstall" "OK" "remove-3-end"
Confirm-Removed "remove-all"
Confirm-That "removal ends H.A.L.O." (!(Get-Process HALO -ErrorAction SilentlyContinue))
Confirm-That "only received files stay" (@(Get-ChildItem -LiteralPath $data -Recurse -File).Name -eq "photo.jpg" -and !(Test-Path "$data\Outbox"))
Remove-Item -LiteralPath "$data\Inbox\photo.jpg"

Invoke-Quiet $setup "again"
Invoke-Quiet "$app\unins000.exe" "remove-data" 0 "/DELETEDATA=yes"
Confirm-Removed "remove-data"
Wait-Until "nothing stays" { !(Test-Path (Split-Path $data)) -and !(Test-Path (Split-Path $app)) }
Write-Output "H.A.L.O. $version was installed, updated and removed."
