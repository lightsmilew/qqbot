#!/bin/bash

set -e  # 遇到错误立即退出

echo "[1/5] 创建 napcat 目录并进入..."
mkdir -p napcat
cd napcat

echo "[2/5] 安装 docker-compose（如果尚未安装）..."
if ! command -v docker-compose &> /dev/null; then
    echo "docker-compose 未安装，正在通过 apt 安装..."
    sudo apt update
    sudo apt install -y docker-compose
else
    echo "docker-compose 已安装，跳过安装步骤。"
fi

echo "[3/5] 写入 docker-compose.yml..."
cat > docker-compose.yml << 'EOF'
version: "3"
services:
  napcat:
    environment:
      - NAPCAT_UID=${NAPCAT_UID}
      - NAPCAT_GID=${NAPCAT_GID}
    ports:
      - 3000:3000
      - 3001:3001
      - 6099:6099
    container_name: napcat
    network_mode: bridge
    restart: always
    image: mlikiowa/napcat-docker:latest
EOF

echo "[4/5] 配置 Docker 镜像加速器..."
sudo mkdir -p /etc/docker
sudo cat > /etc/docker/daemon.json <<'EOF'
{
    "registry-mirrors": [ "https://7046a839d8b94ca190169bc6f8b55644.mirror.swr.myhuaweicloud.com" ]
}
EOF

echo "[5/5] 重新加载 Docker 并启动 NapCat 容器..."
sudo systemctl daemon-reload
sudo systemctl restart docker

# 等待 Docker 完全启动（可选）
sleep 2

docker-compose up -d

echo ""
echo "✅ NapCat 已成功启动！"
echo "容器名称: napcat"
echo "访问端口: 3000, 3001, 6099"
echo "配置目录: $(pwd)"