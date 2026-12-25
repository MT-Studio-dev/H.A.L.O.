@echo off
setlocal
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0Shortcuts.ps1" -Uninstall
set result=%errorlevel%
pause
exit /b %result%
