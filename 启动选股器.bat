@echo off
chcp 65001 >nul
title A股智能选股系统

echo ========================================
echo   A股智能选股系统 启动中...
echo ========================================
echo.

cd /d "%~dp0"

echo [1/2] 检查依赖...
pip install -r requirements.txt -q

echo [2/2] 启动服务...
echo.
echo 请在浏览器中访问: http://localhost:5000
echo 按 Ctrl+C 可停止服务
echo.

python server.py

pause
