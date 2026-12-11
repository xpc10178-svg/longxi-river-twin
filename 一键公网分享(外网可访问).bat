@echo off
chcp 65001 >nul
title 龙溪河数字孪生系统 · 一键公网分享 (外网可访问)
cd /d "%~dp0"

echo ====================================================================
echo   重庆龙溪河洪峰流量数字孪生系统 · 一键公网分享 (无需同一局域网)
echo ====================================================================
echo.
echo [1/3] 检查并启动本地 FastAPI 服务 (端口 8088)...
netstat -ano | findstr ":8088 " | findstr "LISTENING" >nul
if errorlevel 1 (
    start "龙溪河FastAPI服务" cmd /k "cd /d "%~dp0" && python -m uvicorn api.app:app --host 0.0.0.0 --port 8088"
    timeout /t 3 /nobreak >nul
)

echo [2/3] 获取公网访问口令 (别人首次打开网页时若提示输入 Tunnel Password，填下面这串 IP)：
node -e "fetch('https://loca.lt/mytunnelpassword').then(r=>r.text()).then(t=>console.log('  >>> 访问口令 (Tunnel Password):', t.trim())).catch(()=>console.log('  >>> 可用浏览器打开 https://loca.lt/mytunnelpassword 查看口令'))"
echo.
echo [3/3] 正在开启公网 HTTPS 隧道，请把下方 your url is: 后面的网址发给别人！
echo       保持本窗口开启即可持续外网访问；关闭窗口即停止分享。
echo.

call npx.cmd --yes localtunnel --port 8088
pause
