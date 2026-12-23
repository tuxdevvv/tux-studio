@echo off
rem Tux Studio - usuniecie skrotow (MSYS2 i LibreOffice zostaja).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0uninstall.ps1" %*
echo.
pause
