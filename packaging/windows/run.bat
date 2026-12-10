@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1
set "PLAYWRIGHT_BROWSERS_PATH=%~dp0browsers"

if not exist "runtime\python.exe" (
    echo [错误] 找不到 runtime\python.exe，请把压缩包完整解压后再运行。
    pause
    exit /b 1
)

rem 首次运行没有 config_local.py 时，会自动打开浏览器让你登录雨课堂，并把配置写好
"runtime\python.exe" videoHelper.py
set EXITCODE=%ERRORLEVEL%

echo.
echo ==================================================
echo   运行结束，退出码 %EXITCODE%。按任意键关闭...
echo ==================================================
pause >nul
exit /b %EXITCODE%
