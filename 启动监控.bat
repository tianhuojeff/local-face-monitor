@echo off
chcp 65001 >nul
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start_face_monitor.ps1"
set "MONITOR_EXIT=%ERRORLEVEL%"
if not "%MONITOR_EXIT%"=="0" (
    echo.
    echo 启动失败，错误码 %MONITOR_EXIT%。窗口将保留以便查看错误。
    pause
)
exit /b %MONITOR_EXIT%
