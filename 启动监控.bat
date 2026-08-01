@echo off
chcp 65001 >nul
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start_face_monitor.ps1"
set "MONITOR_EXIT=%ERRORLEVEL%"
if not "%MONITOR_EXIT%"=="0" (
    echo.
    echo Face monitor failed with exit code %MONITOR_EXIT%.
    pause
)
exit /b %MONITOR_EXIT%
