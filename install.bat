@echo off
rem Tux Studio - instalacja na Windows (dwuklik). Szczegoly w install.ps1.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
echo.
pause
