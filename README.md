# QQBot

简要说明：详细功能与使用说明已迁移至 `docs/`，本文档仅介绍配置与启动。

## 配置

1) 复制配置模板
- 将打包目录中的 `config_template.py` 复制为 `src/config.py`。

2) 填写必要配置项（示例占位，按实际修改）
- `WEBSOCKET_URI`: 机器人平台 WebSocket 地址，例如 `ws://<your-websocket-host>:<port>`
- `HTTP_URL`: HTTP API 服务地址，例如 `http://<your-http-host>:<port>`
- `MASTER_USER_ID`: 主人账号（字符串），用于权限控制
- 可选 API：`DEEPSEEK_API_KEY`、`DOUBAO_API_KEY/DOUBAO_MODEL/DOUBAO_BASE_URL`

3) 其他常用项
- `DEFAULT_BOT_CARD`、`ENABLE_GROUP_CONVERSATION`
- `AVAILABLE_PERSONAS`、`DEFAULT_PERSONA`
- `TRIGGER_WORDS`、`ENABLE_AT_TRIGGER/KEYWORD_TRIGGER/COMMAND_TRIGGER`

## 启动

方式一（Windows）：双击 `start.bat`

方式二（Linux/Mac）：
```bash
./start.sh
```

方式三（命令行）：
```bash
pip install -r requirements.txt
python src/main.py
```

## 文档

- 详见 `docs/QQBot_完整使用指南.md`。

## 环境要求

- Python 3.7+，能够访问配置中的 WebSocket/HTTP 服务。
