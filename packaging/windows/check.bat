@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1
set "PLAYWRIGHT_BROWSERS_PATH=%~dp0browsers"

"runtime\python.exe" check_config.py
echo.
echo 按任意键关闭...
pause >nul
