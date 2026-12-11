@echo off
chcp 65001 >nul
title 重庆龙溪河洪峰流量数字孪生系统 (Port 8088)
cd /d "%~dp0"

echo ============================================================
echo   重庆龙溪河洪峰流量数字孪生系统 · 一键启动脚本
echo ============================================================
echo.
echo [1/2] 正在启动 FastAPI 后端与数字孪生前端服务 (端口 8088)...
echo       本机访问：http://127.0.0.1:8088/
echo       架构图页：http://127.0.0.1:8088/architecture.html
echo       接口文档：http://127.0.0.1:8088/docs
echo       同 Wi-Fi 局域网访问：http://本机IP:8088/
echo.
echo [提示] 保持本窗口不要关闭；按 Ctrl+C 可停止服务。
echo.

start "" cmd /c "timeout /t 2 /nobreak >nul && start http://127.0.0.1:8088/"
python -m uvicorn api.app:app --host 0.0.0.0 --port 8088
pause
