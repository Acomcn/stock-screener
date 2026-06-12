@echo off
chcp 65001 >nul
title A股智能选股系统 - 局域网版

echo ========================================
echo   A股智能选股系统（局域网版）
echo ========================================
echo.

cd /d "%~dp0"

echo [1/2] 检查依赖...
pip install -r requirements.txt -q

echo [2/2] 启动服务...
echo.

:: 获取本机IP
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /i "IPv4"') do set LOCAL_IP=%%a
set LOCAL_IP=%LOCAL_IP: =%

echo 本机访问: http://localhost:5000
echo 局域网访问: http://%LOCAL_IP%:5000
echo.
echo 其他电脑在同一WiFi/网络下，浏览器输入上面的局域网地址即可访问
echo 按 Ctrl+C 可停止服务
echo.

python server.py

pause
