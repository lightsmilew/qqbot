## QQBot

简要说明：详细功能与使用说明已迁移至 `docs/`，本文档主要介绍配置、启动与部署脚本用法。

### 配置

1) 复制配置示例  
- 将打包目录中的 `config.example.py` 复制为 `src/config.py`。

2) 填写必要配置项（示例占位，按实际修改）  
- `WEBSOCKET_URI`: 机器人平台 WebSocket 地址，例如 `ws://<your-websocket-host>:<port>`  
- `HTTP_URL`: HTTP API 服务地址，例如 `http://<your-http-host>:<port>`  
- `MASTER_USER_ID`: 主人账号（字符串），用于权限控制  
- 可选 API：`DEEPSEEK_API_KEY`、`DOUBAO_API_KEY/DOUBAO_MODEL/DOUBAO_BASE_URL`  
- 礼包模块：`GIFT_MODULE_ENABLED`、`GIFT_BOT_COMMANDS_ENABLED`、`GIFT_AUTO_CLAIM_ENABLED`（仅 QQ `/gift` 与定时领取，无 Web）  
- 音乐功能（`/music`）：`ACCOUNT_COOKIE`（QQ 音乐 Cookie）；`MUSIC_WEB_PUBLIC_BASE` 默认由 **`HTTP_URL` 解析**（与 NapCat 同源主机）；可手动覆盖；`MUSIC_PLAY_TOKEN_TTL_SECONDS`（默认 600 秒）；`MUSIC_WEB_BIND` / `MUSIC_WEB_PORT`（默认 `0.0.0.0:80`）。详见 `docs/QQBot_完整使用指南.md`「音乐」一节。

3) 其他常用项  
- `ENABLE_GROUP_CONVERSATION`  
- `TRIGGER_WORDS`、`ENABLE_AT_TRIGGER/KEYWORD_TRIGGER/COMMAND_TRIGGER`  
- **主人在忙代为回复**（群聊）：`ENABLE_MASTER_BUSY_AUTO_REPLY`、`MASTER_BUSY_REPLY_TIMEOUT_SECONDS` 及 `MASTER_BUSY_REPLY_*` 提示文案（见 `docs/QQBot_完整使用指南.md`）  
- AI 人设固定为「小喵（猫娘）」，提示词在 `src/model_api.py` 的 `XIAOMIAO_SYSTEM_PROMPT`；主人显示名用 `MASTER_USER_CARD`

### 消息回复形态（群 / 私聊）

- 处理每条入站消息时会记录其 `message_id`；机器人在**同一轮处理内**发出的回复，在协议支持时优先使用 **引用回复（reply）** 对应到该条消息。  
- 无 `message_id` 或非由某条消息触发的群发（例如部分通知），群聊可能回退为 **@ + 文本**。  
- 大模型**不再**选择 at / reply 格式；群聊 AI 回复由程序统一按是否有锚点决定（与 `/replymode` 的 **text/voice** 无关：后者表示发文字段还是 AI 语音）。

### 启动

- **方式一（Windows）**：双击 `start.bat`

- **方式二（Linux/Mac）**：
```bash
./start.sh
```

- **方式三（命令行）**：
```bash
pip install -r requirements.txt
python src/main.py
```

### 部署脚本使用说明

- **NapCat 部署脚本 `NapCatDeployment.sh`**（在 Linux 服务器上运行）  
  - 功能：  
    - 自动创建 `napcat` 目录并写入 `docker-compose.yml`  
    - 配置 Docker 镜像加速器  
    - 使用 `docker-compose` 启动 NapCat 容器（默认端口：3000/3001/6099）  
  - 使用步骤示例：
    ```bash
    # 1. 赋予执行权限
    chmod +x NapCatDeployment.sh

    # 2. （可选）根据实际情况设置 NapCat 运行用户 UID/GID
    export NAPCAT_UID=$(id -u)
    export NAPCAT_GID=$(id -g)

    # 3. 执行脚本（需 root 或有 sudo 权限）
    ./NapCatDeployment.sh
    ```
  - 执行完成后，可在浏览器中访问对应服务器的 `3000/3001` 端口进行 NapCat 配置。

- **QQBot 部署脚本 `QQBotDeployment.sh`**（在部署 QQBot 的 Linux 服务器上运行）  
  - 功能：  
    - 检查当前目录是否包含 `requirements.txt` 和 `src/main.py`  
    - 使用 `apt` 自动安装 `python3` 与 `python3-venv`  
    - 创建/复用虚拟环境（默认目录名：`myenv`）  
    - 安装依赖并以 `nohup` 后台方式启动 `src/main.py`  
  - 使用步骤示例：
    ```bash
    # 1. 将打包好的 QQBot 解压到服务器某个目录，例如 /opt/qqbot
    cd /opt/qqbot

    # 2. 赋予脚本执行权限
    chmod +x QQBotDeployment.sh

    # 3. 执行脚本（需要 sudo 权限以安装 Python）
    ./QQBotDeployment.sh
    ```
  - 启动成功后：  
    - 后台进程 PID 会在终端提示  
    - 日志输出到当前目录下的 `nohup.out`，可用 `tail -f nohup.out` 查看运行日志。

### 打包发布

- 在项目根目录执行：`python build.py`  
- 产物在 `dist/QQBot_<时间戳>.zip`：内含 `src/`（不含真实 `config.py`）、`docs/`、`config.example.py`、`requirements.txt`、`start.bat` / `start.sh` 等。

### 文档

- 详见 `docs/QQBot_完整使用指南.md`。

### 环境要求

- Python 3.7+，能够访问配置中的 WebSocket/HTTP 服务。  
- **Linux 字体要求（用于对话上下文图片与 emoji 渲染）**：  
  - 推荐安装：`fonts-noto-cjk`、`fonts-wqy-microhei`、`fonts-wqy-zenhei`、`fonts-noto-color-emoji`  
  - 使用 `QQBotDeployment.sh` 时会在基于 `apt` 的系统上自动尝试安装上述字体；其他发行版请参考文档手动安装等价字体。
