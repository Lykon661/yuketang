@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PLAYWRIGHT_BROWSERS_PATH=%~dp0browsers"

echo 可选步骤：扫码登录和考试功能默认直接用系统自带的 Edge / Chrome，一般不用运行本脚本。
echo 只有当 Edge 和 Chrome 都启动失败时，才需要下载独立的 Chromium（约 150MB）。
echo.
pause
"runtime\python.exe" -m playwright install chromium
echo.
echo 完成，按任意键关闭...
pause >nul
