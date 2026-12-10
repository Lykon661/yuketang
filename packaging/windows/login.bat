@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1
set "PLAYWRIGHT_BROWSERS_PATH=%~dp0browsers"

rem 打开浏览器登录雨课堂，自动把域名和 cookie 写进 config_local.py
rem cookie 过期、换电脑、换学校时双击这个（换学校：在命令行加 --new-domain）
"runtime\python.exe" login.py %*
echo.
echo 按任意键关闭...
pause >nul
