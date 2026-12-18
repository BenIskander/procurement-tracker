@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\launch.ps1" %*
set "tracker_exit=%errorlevel%"
if not "%tracker_exit%"=="0" pause
exit /b %tracker_exit%
