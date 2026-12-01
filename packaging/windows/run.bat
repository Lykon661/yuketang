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

if not exist "config_local.py" (
    copy /y "config_local.example.py" "config_local.py" >nul
    echo ==================================================
    echo   首次运行：已生成 config_local.py
    echo   请在打开的记事本里填好 cookie、url_root 和 AI 配置并保存，
    echo   然后先双击 check.bat 自检，再双击 run.bat 开始。
    echo ==================================================
    start "" notepad "config_local.py"
    pause
    exit /b 0
)

"runtime\python.exe" videoHelper.py
set EXITCODE=%ERRORLEVEL%

echo.
echo ==================================================
echo   运行结束，退出码 %EXITCODE%。按任意键关闭...
echo ==================================================
pause >nul
exit /b %EXITCODE%
