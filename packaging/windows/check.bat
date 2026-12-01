@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1

if not exist "config_local.py" (
    copy /y "config_local.example.py" "config_local.py" >nul
    echo 已生成 config_local.py，请先在记事本里填好配置并保存，再重新双击 check.bat。
    start "" notepad "config_local.py"
    pause
    exit /b 0
)

"runtime\python.exe" check_config.py
echo.
echo 按任意键关闭...
pause >nul
