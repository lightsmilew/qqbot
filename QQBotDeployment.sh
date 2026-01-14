#!/bin/bash

# 虚拟环境名称和关键文件
VENV_NAME="myenv"
REQUIREMENTS_FILE="requirements.txt"
MAIN_SCRIPT="src/main.py"

# 检查是否在正确目录（确保 requirements.txt 和 src/main.py 存在）
if [ ! -f "$REQUIREMENTS_FILE" ]; then
    echo "❌ 错误: 当前目录未找到 $REQUIREMENTS_FILE"
    exit 1
fi

if [ ! -f "$MAIN_SCRIPT" ]; then
    echo "❌ 错误: 当前目录未找到 $MAIN_SCRIPT"
    exit 1
fi

echo "🚀 开始部署 QQBot 服务（当前目录：$(pwd)）..."

# 1. 安装 Python3 和 venv（需要 sudo）
echo "📦 安装 Python3 和 python3-venv..."
sudo apt update -y
sudo apt install -y python3 python3-venv

# 1.1 安装中文和 Emoji 字体（用于对话上下文图片渲染）
echo "🖼  安装中文和 Emoji 字体（fonts-noto-cjk / wqy / fonts-noto-color-emoji）..."
if command -v apt >/dev/null 2>&1; then
    sudo apt install -y fonts-noto-cjk fonts-wqy-microhei fonts-wqy-zenhei fonts-noto-color-emoji || \
        echo "⚠️ 字体自动安装失败，请根据系统手动安装中文和 Emoji 字体。"
else
    echo "ℹ️ 当前系统不支持 apt，已跳过字体自动安装，请根据发行版手动安装中文和 Emoji 字体。"
fi

# 2. 创建虚拟环境（如果不存在）
if [ ! -d "$VENV_NAME" ]; then
    echo "🔧 创建虚拟环境: $VENV_NAME"
    python3 -m venv "$VENV_NAME"
else
    echo "🔁 虚拟环境已存在，跳过创建"
fi

# 3. 激活虚拟环境并升级 pip
echo "🐍 激活虚拟环境并安装依赖..."
source "$VENV_NAME/bin/activate"
python3 -m pip install --upgrade pip

# 4. 安装依赖
pip install -r "$REQUIREMENTS_FILE"

# 5. 停止旧进程（可选）
echo "⏹️  停止旧的 qqbot 进程（如果有）..."
pkill -f "$MAIN_SCRIPT" 2>/dev/null || true

# 6. 启动新进程
echo "▶️  启动 QQBot 服务..."
nohup python "$MAIN_SCRIPT" > nohup.out 2>&1 &
BOT_PID=$!
echo "✅ QQBot 已启动，PID: $BOT_PID"
echo "📄 日志输出到: $(pwd)/nohup.out"
echo "📌 查看日志命令: tail -f nohup.out"