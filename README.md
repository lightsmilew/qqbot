## QQBot

基于 OneBot / NapCat 的 QQ 机器人：通过 WebSocket 收消息、HTTP API 发消息，内置「小喵（猫娘）」AI 对话，并提供群管与内容安全相关能力。

### 主要能力

- **AI 对话**：DeepSeek 对话；可选豆包识图 / 绘图；私聊与群聊会话、上下文记忆；群聊可统一会话
- **触发与命令**：@ / 关键词 / `/` 命令触发；主人可运行时调整触发词
- **群管与过滤**：黑名单、违禁词 / 违禁图、违规与撤回记录；管理员群与管理员用户分级权限
- **群聊辅助**：引用回复；主人被 @ 且超时未发言时，可代为接话并说明「主人在忙」
- **音乐**：`/music` 搜索并生成带时效的网页播放链接（依赖 QQ 音乐 Cookie）
- **运维**：SQLite 会话库、图片缓存、日志与数据库维护工具；支持打包分发与部署脚本

详细功能与命令说明见 `docs/QQBot_完整使用指南.md`。本文档侧重 **配置、启动与部署**。  
**说明：仓库内示例或历史配置中的 API Key 均已失效，请自行填写有效密钥。**

### 配置

1) 复制配置示例  
- 将打包目录中的 `config.example.py` 复制为 `src/config.py`（开发环境也可直接编辑仓库内的 `src/config.py`）。

2) 至少填写：`WEBSOCKET_URI`、`HTTP_URL`、`MASTER_USER_ID`、`DEEPSEEK_API_KEY`；音乐功能另需 `ACCOUNT_COOKIE`。

#### `config.py` 配置项说明

**连接与鉴权**

| 配置项 | 说明 |
| --- | --- |
| `WEBSOCKET_URI` | 机器人平台 WebSocket 地址，例如 `ws://<host>:3001` |
| `HTTP_URL` | OneBot / NapCat HTTP API 地址，例如 `http://<host>:3000` |
| `ACCESS_TOKEN` | 与平台共用的访问令牌；留空表示不鉴权。HTTP 请求带 `Authorization: Bearer`；WebSocket 在 URI 上附加 `access_token` |

**AI / 模型**

| 配置项 | 说明 |
| --- | --- |
| `DEEPSEEK_API_KEY` | DeepSeek API Key（对话等能力依赖） |
| `DEEPSEEK_BASE_URL` | DeepSeek API 基础 URL，默认 `https://api.deepseek.com` |
| `DOUBAO_API_KEY` | 豆包 API Key（识图 / 绘图，可选） |
| `DOUBAO_BASE_URL` | 豆包 API 基础 URL |
| `DOUBAO_MODEL` | 豆包识图模型名 |
| `DOUBAO_IMAGE_MODEL` | 豆包文生图模型名 |

AI 人设固定为「小喵（猫娘）」，提示词在 `src/model_api.py` 的 `XIAOMIAO_SYSTEM_PROMPT`。

**主人与权限**

| 配置项 | 说明 |
| --- | --- |
| `MASTER_USER_ID` | 主人 QQ 号（字符串），拥有全部管理权限 |
| `MASTER_USER_CARD` | 主人显示名（写入 AI 提示词中的称呼） |
| `DEFAULT_ADMIN_GROUPS` | 默认管理员群聊列表，每项含 `group_id`、`group_name`；也可运行时用 `/admin` 管理 |

**群聊会话**

| 配置项 | 说明 |
| --- | --- |
| `ENABLE_GROUP_CONVERSATION` | 是否启用群聊统一会话（同群共享上下文） |
| `MAX_CONTEXT_LENGTH` | 普通对话保留的最大上下文条数 |
| `SUMMARY_MAX_CONTEXT_LENGTH` | `/summary` 等总结功能使用的上下文条数上限 |

**主人在忙代为回复（仅群聊）**

当消息 @ 到主人且超时内主人未在该群发言时，由机器人代为接话并说明主人在忙。详见 `docs/QQBot_完整使用指南.md`。

| 配置项 | 说明 |
| --- | --- |
| `ENABLE_MASTER_BUSY_AUTO_REPLY` | 是否启用 |
| `MASTER_BUSY_REPLY_TIMEOUT_SECONDS` | 等待主人发言的秒数，超时后触发代回 |
| `MASTER_BUSY_REPLY_HINT` | 会话尚未写入该条用户消息时，附给大模型的提示 |
| `MASTER_BUSY_REPLY_HINT_IN_CONTEXT` | 会话已包含该条消息时，只追加本说明（避免重复贴全文） |
| `MASTER_BUSY_REPLY_TEXT` | 大模型或发送失败时的备用一句 |

**触发词**

| 配置项 | 说明 |
| --- | --- |
| `TRIGGER_WORDS` | 关键词触发词列表（如 `["小喵"]`）；运行时也可用 `/trigger` 增删 |
| `ENABLE_AT_TRIGGER` | 是否启用 @ 机器人触发 |
| `ENABLE_KEYWORD_TRIGGER` | 是否启用关键词触发 |
| `ENABLE_COMMAND_TRIGGER` | 是否启用 `/` 命令触发 |
| `ENABLE_USER_ID_TRIGGER` | 是否仅允许白名单用户触发回复 |
| `ALLOWED_USER_IDS` | 启用按用户 ID 触发时的白名单 |

**内容过滤**

| 配置项 | 说明 |
| --- | --- |
| `ENABLE_CONTENT_FILTER` | 是否启用文本等内容过滤（主要在管理员群聊生效） |
| `ENABLE_IMAGE_FILTER` | 是否启用违禁图片过滤 |

**数据库与图片缓存**

| 配置项 | 说明 |
| --- | --- |
| `DATABASE_PATH` | SQLite 数据库文件路径，默认 `qqbot_sessions.db` |
| `IMAGE_CACHE_DIR` | 拉图还原用的图片缓存目录（相对项目根），默认 `cache/images` |
| `IMAGE_CACHE_RETENTION_DAYS` | 图片缓存保留天数；与 `/push delete logs`、日志清理联动 |

**音乐（`/music`）**

| 配置项 | 说明 |
| --- | --- |
| `ACCOUNT_COOKIE` | QQ 音乐 Cookie（从浏览器 `y.qq.com` 登录后复制）；留空则 `/music` 不可用 |
| `MUSIC_WEB_PUBLIC_BASE` | QQ 里展示的播放页外链前缀（不要末尾 `/`）。示例配置可由 `HTTP_URL` 解析同源主机；也可手动写成域名（如 `http://example.com`） |
| `MUSIC_PLAY_TOKEN_TTL_SECONDS` | 播放链接 token 有效期（秒），默认 `600` |
| `MUSIC_WEB_BIND` | 内置播放页监听地址，默认 `0.0.0.0` |
| `MUSIC_WEB_PORT` | 内置播放页端口，默认 `80`（Windows 绑 80 常需管理员） |

更细的音乐部署说明见 `docs/QQBot_完整使用指南.md`「音乐」一节。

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
