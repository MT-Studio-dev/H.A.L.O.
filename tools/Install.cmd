@echo off
setlocal
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0Shortcuts.ps1" -Install
if errorlevel 1 (pause & exit /b 1)
