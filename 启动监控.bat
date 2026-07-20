@echo off
chcp 65001 >nul
cd /d "%~dp0"
python face_monitor.py monitor
pause
