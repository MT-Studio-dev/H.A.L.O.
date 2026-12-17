@echo off
setlocal
powershell.exe -NoLogo -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0Shortcuts.ps1" -Install
if errorlevel 1 pause
