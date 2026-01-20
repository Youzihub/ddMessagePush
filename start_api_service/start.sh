#!/bin/bash

echo "=================================================="
echo "         DingTalk API Service v1.0"
echo "=================================================="
echo ""

echo "[$(date '+%Y-%m-%d %H:%M:%S')] Starting API Service..."
echo ""

# 激活虚拟环境（如果有）
if [ -f "../venv/bin/activate" ]; then
    echo "Activating virtual environment..."
    source ../venv/bin/activate
fi

# 启动API服务
python3 api_server.py

if [ $? -ne 0 ]; then
    echo ""
    echo "[ERROR] Service failed to start!"
    echo "Please check the error messages above."
else
    echo ""
    echo "[INFO] Service stopped normally."
fi