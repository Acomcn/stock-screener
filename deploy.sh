#!/bin/bash
echo "=========================================="
echo "  A股智能选股系统 - 一键部署"
echo "=========================================="

# 安装Python
apt update
apt install -y python3 python3-pip

# 安装依赖
cd /root/stock_screener
pip3 install -r requirements.txt

# 启动服务
nohup python3 server.py > server.log 2>&1 &

echo ""
echo "部署完成！"
echo "访问地址: http://$(curl -s ifconfig.me):5000"
echo ""
