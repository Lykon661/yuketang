@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] .venv not found. Please re-run the deployment steps.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" login.py %*
echo.
pause >nul
