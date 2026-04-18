# QQ机器人完整使用指南

## 🎯 系统概述

这是一个功能完整的QQ机器人系统，集成了会话管理、内容过滤、黑名单管理、违禁词检测、撤回消息处理、固定小喵（猫娘）AI 人设、触发词配置等功能。

## 📁 项目结构

```
QQBot/
├── src/
│   ├── main.py                 # 主程序入口
│   ├── web_socket_api.py       # WebSocket 消息处理（对接 NapCat 等）
│   ├── model_api.py            # 模型与 AI 逻辑封装
│   ├── session_manager.py      # 会话管理
│   ├── modules/
│   │   └── gift/               # 礼包模块：/gift 指令、定时自动领取（开关见 config）
│   ├── data/
│   │   ├── database.py         # 数据库管理
│   │   └── db_maintenance.py   # 数据库维护工具
│   ├── content_filter.py       # 内容过滤和黑名单
│   ├── http_api.py             # 对接机器人平台 HTTP API
│   ├── tools.py                # 工具函数
│   ├── trigger_config.py       # 触发词配置
│   └── config.py               # 配置文件
├── docs/                       # 文档目录
└── qqbot_sessions.db           # SQLite 数据库文件（路径可在 config 中修改）
```

## 🚀 快速开始

### 1. 启动机器人
```bash
python src/main.py
```

### 打包分发（可选）

在项目根目录执行 `python build.py`，在 `dist/` 下生成带时间戳的 zip：内含 `src/`（**不包含**真实 `config.py`）、`docs/`、`config.example.py`、`requirements.txt`、`start.bat` / `start.sh` 等。部署时将 `config.example.py` 复制为 `src/config.py` 并填写密钥与账号。

### 2. 数据库维护
```bash
python src/data/db_maintenance.py          # 无参数：进入交互式菜单

# 或使用命令行子命令（适合定时任务/自动化）：
python src/data/db_maintenance.py stats                    # 查看统计信息
python src/data/db_maintenance.py backup                   # 备份数据库
python src/data/db_maintenance.py cleanup-sessions --days 30   # 清理旧会话/消息
python src/data/db_maintenance.py cleanup-records --days 30    # 清理旧违规/缓存记录
python src/data/db_maintenance.py vacuum                   # VACUUM 压缩数据库
```

## 💬 会话管理系统

### 功能特性
- **自动会话创建**：首次对话自动创建会话
- **上下文记忆**：AI能记住之前的对话内容（默认最多50条消息，可配，见 `MAX_CONTEXT_LENGTH`）
- **私聊/群聊分离**：不同场景的会话独立管理
- **图片支持**：保存和传递图片URL
- **群聊统一会话**：支持群聊中的多用户连续对话

### 群聊 / 私聊回复形态（引用回复）

- 处理每条入站消息时会结合其 **`message_id`**：在同一轮逻辑里调用的 **`send_reply`**，在能拿到锚点且协议支持时，优先以 **引用回复（reply 段）** 挂到用户那条消息上；**不再**由大模型在文末标注 `[REPLY_METHOD: at|reply]` 选择格式（该机制已移除）。  
- **`/replymode text|voice`** 表示回复载体是 **文字消息** 还是 **AI 语音**，与是否使用「引用」无关。  
- 无 `message_id` 或非由单条消息触发的场景，群聊可能回退为 **`@` + 文本**（例如部分系统通知类发送）。

### 主人在忙代为回复（仅群聊）

当消息 **@ 到主人**（`MASTER_USER_ID`）且主人在配置的时间内 **未在该群发过任何消息**（不要求引用那条触发消息）时，机器人会代为 **先按平时逻辑接话**，再 **补充主人在忙** 的说明（由大模型在同一条回复内完成，提示词来自配置）。

- **`ENABLE_MASTER_BUSY_AUTO_REPLY`**：总开关。  
- **`MASTER_BUSY_REPLY_TIMEOUT_SECONDS`**：等待主人在该群发言的秒数，超时后触发代为回复。  
- **`MASTER_BUSY_REPLY_HINT`**：会话里**尚未**以相同正文写入上下文时，拼在用户话之后传给模型的说明。  
- **`MASTER_BUSY_REPLY_HINT_IN_CONTEXT`**：会话里**已有**该条用户话时，仅追加本说明，避免重复贴全文导致模型只回「主人在忙」。  
- **`MASTER_BUSY_REPLY_TEXT`**：模型调用失败等情况下的兜底一句。  

主人若在该群 **发出任意消息**（含普通发言、引用回复、图片等），会取消该群所有待触发的定时代为回复（逻辑见 `web_socket_api.py`）。

### 会话管理命令

#### 基础命令
```
/help                      # 显示帮助信息
/sessions                  # 查看会话列表
/sessions clear            # 清除当前会话
/sessions clear all        # 清空所有会话（仅主人）
/stats                     # 查看会话统计
```

#### 使用示例
```
# 私聊使用
用户: 你好
机器人: 你好喵~有什么可以帮助你的吗？

用户: /help
机器人: 显示所有可用命令

# 群聊使用（需要@机器人或关键词等触发）
用户@机器人: 你好
机器人（引用回复用户该条消息）: 你好喵~有什么可以帮助你的吗？
```

## 🤖 AI 人设（小喵）

当前版本**仅保留小喵（猫娘）**人设，**不支持**切换多人格；已移除 `/persona` 命令。

- **人设定义**：源码中 `src/model_api.py` 的 `XIAOMIAO_SYSTEM_PROMPT`（猫娘小喵系统提示词）。
- **主人称呼**：提示词中的「浅笑」会在运行时替换为 `config.py` 里的 `MASTER_USER_CARD`（与群名片等展示一致）。
- **修改人设**：直接编辑 `XIAOMIAO_SYSTEM_PROMPT` 后重启机器人即可。
- **情绪与表情包**：模型仍需在回复末尾输出 `[EMOTION: …]`、`[STICKER: yes|no]`；**不再**输出 `[REPLY_METHOD: …]`（群聊引用由程序决定）。

## 🎙️ AI 语音模式

### 功能说明
- 支持在群聊中以语音形式回复（TTS）。
- 默认回复模式为文本，默认音色为“傲娇少女”。
- 仅主人可以切换回复模式和音色。

### 相关命令（仅主人）
```
/replymode text|voice            # 切换回复模式（文本 / 语音）
/voices                          # 获取可用 AI 音色列表（返回接口原始数据）
/voices current                  # 查看当前选用的 AI 语音音色
/voices set <音色名>              # 切换 AI 语音音色（音色名可含空格，从 /voices 列表中选取）
```

### 使用示例
```
# 切换为语音模式
/replymode voice

# 查看可用音色
/voices

# 查看当前音色
/voices current

# 切换音色
/voices set 傲娇少女
```

## 🔇 禁言管理

### 功能说明
- 支持自我禁言与管理员禁言；解除禁言；以及机器人自我禁言（仅主人）。
- 仅群聊生效（除机器人自我禁言外）。

### 命令
```
/mute me <时长(秒)>               # 自己禁言
/mute <自己ID> <时长(秒)>         # 自己禁言（使用自己的用户ID）
/mute <用户ID> [时长(秒)]         # 管理员禁言他人
/unmute <用户ID>                  # 解除用户禁言

# 机器人自我禁言（仅主人）
/botmute on                       # 开启后仅响应解禁命令
/botmute off                      # 关闭自我禁言
```

### 说明
- 时长范围：1秒 ~ 2,592,000秒（30天）。
- 默认禁言时长（未提供参数时）：300秒。
- 机器人自我禁言开启后，只响应 `/botmute off` 解禁命令。

## 🎨 绘图

### 功能说明
- 根据提示词生成图片，返回可直接发送的图片URL并由机器人以图片消息发送。

### 命令
```
/draw <提示词>
```

### 示例
```
/draw 可爱猫娘头像，日系插画，高清，粉色调
```

## 🎵 音乐（/music）

### 功能说明
- 根据歌名调用 QQ 音乐搜索接口，匹配最佳结果后，在 QQ 中回复**展示标题**与**网页播放链接**；在浏览器中打开链接即可播放（播放地址仍由服务端通过原有接口换取）。
- 展示标题：有歌手时为 **`《歌名》--歌手`**（书名号包住歌名）；无歌手时为 **`《歌名》`**。
- 用户可见的链接形态为 **`MUSIC_WEB_PUBLIC_BASE` + `/music/` + 随机 token**（默认与 `HTTP_URL` 同源主机，例如 `http://你的服务器IP/music/xxxx`），路径中**只有一段随机标识**；`songmid` 与展示标题保存在机器人进程内的内存映射中，**不出现在 URL 查询参数里**。
- **token 默认有效期为 10 分钟**（由 `MUSIC_PLAY_TOKEN_TTL_SECONDS` 控制，单位秒）；过期后须重新发送 `/music` 获取新链接。机器人重启后未过期的映射也会丢失，旧链接将失效。

### 命令
```
/music <歌名>
/music 稻香
/music 周杰伦 青花瓷
```

### 运行与访问
- 启动 `python src/main.py` 时，内置 HTTP 在 **`MUSIC_WEB_BIND`:`MUSIC_WEB_PORT`** 上监听（默认 **`0.0.0.0:80`**），提供 `/music/<token>` 播放页。
- **`MUSIC_WEB_PUBLIC_BASE`** 默认由 **`HTTP_URL` 解析出的 scheme + 主机名** 组成（不含 `HTTP_URL` 里的端口），只用于 **QQ 里显示的链接**，**不参与监听**。若对外使用独立域名或 HTTPS，请在 `config.py` 中**手动覆盖** `MUSIC_WEB_PUBLIC_BASE`，并由 **Nginx/Caddy** 等将公网流量反代到本机 **`http://<机器人所在机>:MUSIC_WEB_PORT`**。
- Windows 下绑定 **80** 端口通常需要**以管理员身份运行**；也可改用高端口（如 `8080`），并把 `MUSIC_WEB_PUBLIC_BASE` 改为带端口的形式（如 `http://主机:8080`）。
- **`ACCOUNT_COOKIE`**：在浏览器登录 [y.qq.com](https://y.qq.com) 后复制 Cookie，用于搜索与获取播放链接；留空则 `/music` 不可用。

### 本机部署（QQ 机器人与浏览器在同一台电脑）
- 浏览器访问 **`http://127.0.0.1:<端口>/music/<token>`** 时，端口须与 **`MUSIC_WEB_PORT`** 一致；省略端口时浏览器默认 **80**。
- 若 QQ 里链接打不开本机页面：把 **`MUSIC_WEB_PUBLIC_BASE`** 改成你本机能访问的基址（例如 **`http://127.0.0.1:8080`**），并与 **`MUSIC_WEB_PORT`** 一致；或使用自定义域名时在 **hosts** 指向本机并配置 **HTTPS 反代** 到机器人进程所在端口。
- 启动后请看日志是否出现 **「音乐网页服务监听」**；若出现 **「音乐网页服务启动失败」**，多为 **端口权限或占用**。

## 🎛️ 触发词配置系统

### 触发方式

#### 1. **@触发** (默认启用)
- 在群聊中@机器人即可触发回复
- 支持动态群名片检测
- 自动获取机器人在群聊中的实际群名片

#### 2. **关键词触发** (默认启用)
- 消息中包含配置的触发词即可触发（默认在 `config.py` 的 `TRIGGER_WORDS`，如 `小喵`）
- 主人可用 `/trigger add/remove/list` 增删关键词，无需改配置文件

#### 3. **命令触发** (默认启用)
- 以`/`开头的命令
- 如：`/help`, `/clear`, `/sessions`等

### 触发词管理命令
```
/trigger <操作> [参数]          # 触发词管理
/trigger add <触发词>           # 添加触发词
/trigger remove <触发词>        # 移除触发词
/trigger list                   # 查看触发词列表
/trigger config <选项> <开/关>  # 配置触发选项
/trigger info                   # 查看触发词信息
/trigger update                 # 更新机器人群名片
```

## 🛡️ 内容过滤系统

### 黑名单管理

#### 添加用户到黑名单
```
/blacklist add <用户ID> [原因]
```
**示例：**
- `/blacklist add 123456789 发布广告`
- `/blacklist add 987654321 恶意刷屏`

#### 从黑名单移除用户
```
/blacklist remove <用户ID>
```

#### 查看黑名单
```
/blacklist list
```

### 违禁词管理

#### 添加违禁词
```
/word add <违禁词> [类型] [严重程度]
```

**参数说明：**
- **类型**：`exact`（精确匹配）、`contains`（包含）、`regex`（正则表达式）
- **严重程度**：`warning`（警告）、`mute`（静音）、`block`（屏蔽）

**示例：**
- `/word add 广告 contains warning`
- `/word add 色情 contains block`
- `/word add ^spam$ regex mute`

#### 移除违禁词
```
/word remove <违禁词>
```

#### 查看违禁词列表
```
/word list
```

### 违禁图片管理

#### 添加违禁图片
```
/banned ban_image              # 发送图片+命令添加违禁图
```

#### 查看违禁图片列表
```
/banned list images
```

#### 移除违禁图片
```
/banned remove image <图片名>
```

### 过滤机制

#### 处理流程
1. **黑名单检查**：优先检查用户是否在黑名单中
2. **违禁词检测**：检查消息内容是否包含违禁词
3. **违禁图检测**：检查消息中的图片是否为违禁图
4. **智能处理**：根据严重程度决定处理方式
5. **记录违规**：自动记录所有违规行为

#### 严重程度说明
- **warning（警告）**：记录违规行为，但不阻止消息
- **mute（静音）**：阻止消息发送，并发送警告
- **block（屏蔽）**：完全忽略消息，不进行任何处理

## 📊 数据查询系统

### 数据/日志/图片拉取与查询
```
/pull logs [YYYY-MM-DD]     # 拉取指定日期日志，不填日期拉取全部（仅主人）
/pull message <消息ID>       # 拉取消息详情（仅主人）
/pull image <文件名>         # 从磁盘文件缓存按 QQ 图片文件名还原（仅主人）
/cleanup logs [天数]         # 清理旧日志内容/文件（仅主人）
/violations [用户ID]         # 违规记录查询
/recall msg <消息ID>         # 查看特定消息的撤回详情
/recall user <用户ID>        # 查看指定用户撤回记录（当前群）
```
## 🛠️ 高级管理命令

以下命令需要主人或管理员权限：

### 黑名单管理（管理员/主人）
```
/blacklist add [global/group] <用户ID或@用户> [原因]
/blacklist remove [global/group] <用户ID或@用户>
/blacklist list [global/group]
/blacklist check <用户ID或@用户>
```
说明：`global` 为全局黑名单；`group` 仅当前群聊生效。

### 违禁词管理（管理员/主人）
```
/word add <违禁词> [类型] [严重程度]
/word remove <违禁词>
/word list
```
类型：exact/contains/regex；严重程度：warning/mute/block。

### 违禁图片管理（管理员/主人）
```
/banned add <文件名> [原因] [严重程度]
/banned remove <文件名>
/banned list
/banned info <文件名>
/banned ban_image [原因] [严重程度]   # 发送图片+命令可快捷添加
```

### 数据查询（管理员/主人）
```
/violations [用户ID]
/recalls [用户ID] [群号]
/recall <消息ID>
/filter stats
```

### 管理员群聊（仅主人）
```
/admin add <群聊ID> [群聊名称]
/admin remove <群聊ID>
/admin list
/admin info <群聊ID>
/admin status
```

### 管理员用户（仅主人）
```
/manager add <用户ID或@用户>
/manager remove <用户ID或@用户>
/manager list
/manager check <用户ID或@用户>
```
```
/filter stats
```
显示：
- 黑名单用户数量
- 违禁词数量
- 违禁图片数量
- 总违规记录数
- 今日违规数

## 🔧 数据库管理

### 数据库结构

#### 用户表 (users)
```sql
CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 自增ID
    user_id TEXT,                          -- 用户ID
    nickname TEXT,                         -- 用户昵称
    card TEXT,                             -- 群名片
    group_id TEXT,                         -- 群ID
    created_at TIMESTAMP,                  -- 创建时间
    updated_at TIMESTAMP,                  -- 更新时间
    UNIQUE(user_id, group_id)              -- 同一用户在不同群可多条记录
);
```

#### 会话表 (sessions)
```sql
CREATE TABLE sessions (
    session_id TEXT PRIMARY KEY,  -- 会话ID
    user_id TEXT,                 -- 用户ID
    group_id TEXT,                -- 群ID
    session_type TEXT,            -- 会话类型 (private/group)
    created_at TIMESTAMP,         -- 创建时间
    updated_at TIMESTAMP,         -- 更新时间
    is_active BOOLEAN,            -- 是否活跃
    is_group_conversation BOOLEAN -- 是否为群聊统一会话
);
```

#### 消息表 (messages)
```sql
CREATE TABLE messages (
    message_id INTEGER PRIMARY KEY, -- 消息ID
    session_id TEXT,                -- 会话ID
    user_id TEXT,                   -- 用户ID
    role TEXT,                      -- 角色 (user/assistant/system)
    content TEXT,                   -- 消息内容
    message_type TEXT,              -- 消息类型
    image_urls TEXT,                -- 图片URL(JSON数组)
    created_at TIMESTAMP            -- 创建时间
);
```

#### 黑名单表 (blacklist)
```sql
CREATE TABLE blacklist (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT,                   -- 用户ID
    group_id TEXT,                  -- 群ID
    reason TEXT,                    -- 拉黑原因
    added_by TEXT,                  -- 添加者
    created_at TIMESTAMP,           -- 创建时间
    is_active BOOLEAN               -- 是否活跃
);
```

#### 违禁词表 (banned_words)
```sql
CREATE TABLE banned_words (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    word TEXT UNIQUE,               -- 违禁词
    word_type TEXT,                 -- 匹配类型
    severity TEXT,                  -- 严重程度
    added_by TEXT,                  -- 添加者
    created_at TIMESTAMP,           -- 创建时间
    is_active BOOLEAN               -- 是否活跃
);
```

#### 违禁图片表 (banned_images)
```sql
CREATE TABLE banned_images (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    image_file TEXT UNIQUE,        -- 图片文件名
    violation_reason TEXT,         -- 违禁原因
    severity TEXT,                 -- 严重程度 (warning/block/mute)
    added_by TEXT,                 -- 添加者
    created_at TIMESTAMP,          -- 创建时间
    is_active BOOLEAN              -- 是否活跃
);
```

#### 管理员群聊表 (admin_groups)
```sql
CREATE TABLE admin_groups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id TEXT UNIQUE,           -- 群组ID
    group_name TEXT,                -- 群组名称
    added_by TEXT,                  -- 添加者
    created_at TIMESTAMP,           -- 创建时间
    is_active BOOLEAN               -- 是否活跃
);
```

#### 违规记录表 (violations)
```sql
CREATE TABLE violations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT,                   -- 用户ID
    group_id TEXT,                  -- 群ID
    violation_type TEXT,            -- 违规类型 (blacklist/banned_word/banned_image/recall)
    content TEXT,                   -- 违规内容
    matched_word TEXT,              -- 匹配的违禁词/消息ID
    severity TEXT,                   -- 严重程度
    created_at TIMESTAMP            -- 创建时间
);
```

#### 消息缓存表 (message_cache)
```sql
CREATE TABLE message_cache (
    message_id TEXT PRIMARY KEY,    -- 消息ID
    user_id TEXT,                   -- 用户ID
    group_id TEXT,                  -- 群ID
    content TEXT,                   -- 消息内容
    created_at TIMESTAMP            -- 创建时间
);
```

#### 拉图图片文件缓存（非数据库表）

为便于 `/pull image` 还原，图片以**原始 QQ 图片 file 名**为文件名保存在项目根下 **`IMAGE_CACHE_DIR`**（默认 `cache/images`）。不入库、不占 `qqbot_sessions.db` 体积。执行 **`/push delete logs [天数]`** 或 `db_maintenance.py cleanup-logs` 时，会按**相同天数**删除该目录内**修改时间**早于阈值的缓存文件；**`/push delete cache`** 会清空该目录并 `DROP` 遗留的 `image_cache` 表（若从旧版本升级仍存在）。

### 数据库维护

#### 通过 Python 代码调用
```python
from src.data.db_maintenance import (
    backup_database,
    cleanup_old_data,
    cleanup_old_records,
    show_database_stats,
    vacuum_database,
)

backup_database()                 # 备份当前数据库
cleanup_old_data(30)              # 清理 30 天前的会话/消息
cleanup_old_records(30)           # 清理 30 天前的违规记录和消息缓存
show_database_stats()             # 打印数据库统计信息
vacuum_database("qqbot_sessions.db")  # VACUUM 压缩数据库
```

#### 通过命令行子命令调用
```bash
# 显示数据库统计信息
python src/data/db_maintenance.py stats

# 备份数据库
python src/data/db_maintenance.py backup --db-path qqbot_sessions.db

# 清理旧会话数据（会话/消息）
python src/data/db_maintenance.py cleanup-sessions --days 30

# 清理旧记录（违规/消息缓存）
python src/data/db_maintenance.py cleanup-records --days 30

# 清理旧日志（all-*.log）；同时按相同天数清理拉图图片文件缓存目录
python src/data/db_maintenance.py cleanup-logs --days 14

# 清空拉图图片文件缓存（并删除遗留 image_cache 表）
python src/data/db_maintenance.py clear-cache --db-path qqbot_sessions.db

# 数据库 VACUUM 压缩
python src/data/db_maintenance.py vacuum --db-path qqbot_sessions.db
```

## 🎛️ 权限与触发

### 权限分级
- **👑 主人 (master)**：拥有所有权限；可执行管理员/配置类命令（如 `/trigger`、`/group`、`/admin`、`/manager`、`/replymode`、`/voices` 等）。
- **⚡ 管理员 (admin)**：内容管理权限；可执行 `/word`（违禁词）、`/blacklist`（黑名单）、`/mute`/`/unmute`（禁言）、`/banned`（违禁图片）、`/violations`、`/recall`（`/recalls` 同义）、`/filter stats` 等。
- **👤 普通用户**：可使用会话类与基础功能命令（如 `/clear`、`/sessions`、`/stats`、`/new`、`/draw`、`/donate`、`/music`）。

主人账号由 `config.py` 中的 `MASTER_USER_ID` 指定；管理员用户由主人通过 `/manager add` 添加。

### 管理员群聊
- 仅在“管理员群聊”内启用内容过滤与违禁图检测；管理员群聊由主人通过 `/admin add` 配置。

### 触发机制
- **私聊**：以 `/` 开头的命令自动触发。
- **群聊**：支持 @ 触发、关键词触发、命令触发（可通过 `/trigger` 配置开关与关键词）。

## 🔍 撤回消息处理

### 功能特性
- **自动检测**：监听所有撤回消息
- **内容记录**：自动记录撤回消息的原始内容
- **静默记录**：只记录到数据库，不发送警告
- **灵活查询**：支持按用户和群组查询
- **数据统计**：完整的撤回记录分析

### 处理流程
1. **接收通知**：检测到撤回消息
2. **内容获取**：从消息缓存中获取原始内容
3. **权限检查**：跳过特定用户的撤回记录
4. **数据记录**：将撤回信息存储到数据库
5. **日志输出**：在控制台输出撤回信息
6. **静默处理**：不发送任何群聊或私聊消息

### 查询命令
```
/recall                        # 查看撤回记录列表（/recalls 同义）
/recall msg <消息ID>           # 查看特定消息的撤回详情
/recall user <用户ID>         # 查看某用户在本群的撤回记录
```

## 📈 使用场景

### 场景1：群聊管理
```
# 添加违禁词
/word add "广告" contains warning
/word add "色情" contains block

# 管理黑名单
/blacklist add 123456789 发布广告
/blacklist list

# 查看违规记录
/violations
/recalls
```

### 场景2：内容监控
```
# 查看过滤统计
/filter stats

# 查看特定用户违规记录
/violations 123456789

# 查看撤回记录
/recalls 123456789 334600759
```

### 场景3：数据分析
```
# 查看会话统计
/stats

# 获取群聊最近消息并总结
/summary [群号] [条数]

# 查看会话列表
/sessions
```

### 场景4：AI 语音与回复模式（仅主人）
```
# 文本 / 语音回复
/replymode voice
/replymode text

# 查看可用音色与当前音色
/voices
/voices current

# 设置音色
/voices set <音色名>
```

## ⚙️ 配置说明

### 配置文件 (`config.py` / 打包包中的 `config.example.py`)
```python
# WebSocket / HTTP 配置
WEBSOCKET_URI = "ws://<your-websocket-host>:3001"
HTTP_URL = "http://<your-http-host>:3000"

# DeepSeek API 配置
DEEPSEEK_API_KEY = "your_deepseek_api_key"
DEEPSEEK_BASE_URL = "https://api.deepseek.com"

# 豆包 API 配置（可选）
DOUBAO_API_KEY = ""   # 豆包 API Key
DOUBAO_BASE_URL = "https://ark.cn-beijing.volces.com/api/v3"
DOUBAO_MODEL = "doubao-seed-1-6-vision-250815"
DOUBAO_IMAGE_MODEL = "doubao-seedream-3-0-t2i-250415"

# 主人账号配置
MASTER_USER_ID = "你的QQ号"
MASTER_USER_CARD = "浅笑"   # 主人账号群名片

# 机器人配置
ENABLE_GROUP_CONVERSATION = True  # 启用群聊统一会话

# 主人被 @ 后超时未在该群发言：代为接话并说明主人在忙（仅群聊；详见上文「主人在忙代为回复」）
ENABLE_MASTER_BUSY_AUTO_REPLY = True
MASTER_BUSY_REPLY_TIMEOUT_SECONDS = 60
MASTER_BUSY_REPLY_HINT = ("...")                    # 会话中尚未写入该条用户话时使用
MASTER_BUSY_REPLY_HINT_IN_CONTEXT = ("...")         # 会话中已有该条用户话时使用
MASTER_BUSY_REPLY_TEXT = "主人现在可能正忙..."       # 兜底文案

# 数据库配置
DATABASE_PATH = "qqbot_sessions.db"

# 会话与总结配置
MAX_CONTEXT_LENGTH = 50             # 上下文最大保存条目
SUMMARY_MAX_CONTEXT_LENGTH = 150    # 总结时使用的最大上下文长度

# 触发词与权限配置
TRIGGER_WORDS = ["小喵"]          # 关键词触发；可用 /trigger 动态调整
ENABLE_AT_TRIGGER = True
ENABLE_KEYWORD_TRIGGER = True
ENABLE_COMMAND_TRIGGER = True
ENABLE_USER_ID_TRIGGER = False
ALLOWED_USER_IDS = []               # 启用按用户ID触发时的白名单

# 内容过滤配置
ENABLE_CONTENT_FILTER = True
ENABLE_IMAGE_FILTER = True

# 礼包模块（仅 QQ 内 /gift 与每日定时领取；无 Web 管理端与邮箱注册）
GIFT_MODULE_ENABLED = True
GIFT_BOT_COMMANDS_ENABLED = True
GIFT_AUTO_CLAIM_ENABLED = True

# 音乐：内置播放页与 /music 外链（详见上文「音乐（/music）」）；默认由 HTTP_URL 推导，也可手动改
from urllib.parse import urlparse as _music_public_url_parse
_music_pu = _music_public_url_parse(HTTP_URL)
MUSIC_WEB_PUBLIC_BASE = f"{_music_pu.scheme or 'http'}://{_music_pu.hostname or '127.0.0.1'}"
MUSIC_PLAY_TOKEN_TTL_SECONDS = 600                 # 播放链接中 token 有效期（秒），默认 10 分钟
MUSIC_WEB_BIND = "0.0.0.0"
MUSIC_WEB_PORT = 80
# QQ 音乐 Cookie（/music 搜索与取链），从浏览器复制
ACCOUNT_COOKIE = ""

# 管理员群聊配置
DEFAULT_ADMIN_GROUPS = [
    {
        'group_id': '123456',
        'group_name': '默认管理员群聊'
    }
]
```

### 音乐模块说明

- 依赖 **`ACCOUNT_COOKIE`**；对外链接默认与 **`HTTP_URL` 同源主机**（`MUSIC_WEB_PUBLIC_BASE`）；实际页面由 **`MUSIC_WEB_BIND`:`MUSIC_WEB_PORT`** 提供。  
- 若使用独立域名或 HTTPS：手动设置 `MUSIC_WEB_PUBLIC_BASE`，并检查 DNS、证书与反代是否指向机器人所在主机与端口。

### 礼包模块说明

- 在 `config.py` 中通过 `GIFT_MODULE_ENABLED` 总开关及 `GIFT_BOT_COMMANDS_ENABLED`、`GIFT_AUTO_CLAIM_ENABLED` 控制。  
- **QQ 指令**：使用 `/gift` 绑定 URL、列表、领取等（帮助菜单中不展示该命令；直接发送 `/gift` 可查看用法）。  
- **定时任务**：开启 `GIFT_AUTO_CLAIM_ENABLED` 后，将在每天固定时间尝试自动领取库中已绑定的礼包。  
- 本项目**不包含**礼包 Web 页面、邮箱验证码注册或 Flask 服务；仅需运行 `python src/main.py`。

### 会话配置
```python
# config.py 中
MAX_CONTEXT_LENGTH = 50

# session_manager.py 中使用
self.max_context_length = MAX_CONTEXT_LENGTH  # 最大上下文消息数量
```

### 数据库配置
```python
# database.py
def __init__(self, db_path: str = "qqbot_sessions.db"):
```

### 清理策略
```python
# db_maintenance.py
def cleanup_old_data(days: int = 30):  # 清理30天前的数据
```

## 🚨 故障排除

### 常见问题

#### 1. 数据库文件损坏
- 删除 `qqbot_sessions.db` 文件
- 重启机器人，系统会自动创建新数据库

#### 2. 会话不记忆
- 检查数据库文件权限
- 查看控制台错误信息

#### 3. 命令不响应
- 确保消息以 `/` 开头
- 检查机器人是否被@（群聊中）
- 确认用户权限

#### 4. 撤回检测不工作
- 检查消息类型是否为 `notice`
- 查看控制台日志输出

#### 5. 图片处理问题
- 检查图片URL是否有效
- 查看控制台是否有图片处理错误

#### 6. 对话上下文图片显示为方块字符（口口口 / □）
- 现象：在 Linux 服务器上生成的上下文图片中，中文或 emoji 显示为方块（■ / □），而 Windows 上正常。  
- 原因：服务器系统缺少支持中文和 emoji 的字体，Pillow 虽然能加载 DejaVuSans 等西文字体，但这些字体没有对应字形，只能画成方块。  
- 解决方案（以 Ubuntu/Debian 为例）：  
  ```bash
  sudo apt-get update
  sudo apt-get install -y fonts-noto-cjk fonts-wqy-microhei fonts-wqy-zenhei fonts-noto-color-emoji
  sudo fc-cache -fv
  ```  
- 其他发行版请安装等价的 CJK 字体和 Emoji 字体（如 Noto CJK / 文泉驿 / Noto Color Emoji 等），然后重启 QQBot 服务。  
- 使用 `QQBotDeployment.sh` 在基于 `apt` 的系统部署时，脚本会自动尝试安装上述字体，如自动安装失败，请按上面命令手动执行。

#### 7. 触发词不工作
- 使用 `/trigger info` 检查配置
- 确认触发方式已启用
- 检查消息内容是否匹配触发词

#### 8. `/music` 链接打不开或提示已失效
- **多人同时打开或短时间点很多次**：内置服务已使用**多线程**处理请求；若仍卡顿，多为 QQ 音乐 `get_play_url` 接口变慢或被限流，稍后再试。旧版单线程时会出现「一个请求卡住、后面全部连不上」的现象。  
- **已失效 / 无效**：token 超过 `MUSIC_PLAY_TOKEN_TTL_SECONDS` 或机器人已重启，请重新发送 `/music`。  
- **无法访问域名或 IP**：确认 `MUSIC_WEB_PUBLIC_BASE` 与 `HTTP_URL` 主机是否一致（或你已手动改基址）；使用 HTTPS/独立域名时检查 DNS、证书与反代是否指向 **`MUSIC_WEB_BIND`:`MUSIC_WEB_PORT`**。  
- **本机 80 绑定失败**（Windows）：以管理员运行，或改用高端口并同步把 `MUSIC_WEB_PUBLIC_BASE` 改为带端口（若用户直接访问该端口）。  
- **能打开页但无声音**：检查 `ACCOUNT_COOKIE` 是否过期；QQ 音乐接口版权限制时也会取不到播放地址。

### 调试方法
1. 查看控制台日志输出
2. 检查数据库连接和表结构
3. 验证命令参数格式
4. 使用 `/filter stats` 检查系统状态
5. 使用 `/trigger info` 检查触发词配置

## 📞 技术支持

### 日志查看
系统会在控制台输出详细的日志信息，包括：
- 消息接收日志
- 数据库操作日志
- 错误信息
- 撤回记录日志
- 图片处理日志

### 数据备份
```bash
# 手动备份数据库
cp qqbot_sessions.db qqbot_sessions_backup.db

# 使用维护工具备份
python src/data/db_maintenance.py
```

### 性能优化
1. **定期清理**：清理过期的违规记录
2. **索引优化**：数据库自动创建必要索引
3. **查询限制**：限制查询结果数量
4. **缓存机制**：会话上下文缓存
5. **消息缓存**：自动缓存消息内容用于撤回查询

## 🔮 未来扩展

### 计划功能
- 支持更多消息类型的处理
- 添加机器学习进行异常检测
- 支持撤回消息内容恢复
- 集成更多AI模型
- 可选：可配置的多人设（当前为固定小喵）
- 增强图片识别能力

### 扩展建议
- 自定义命令处理
- 插件系统
- 多群组管理
- 数据分析报告
- 用户行为分析
- 智能推荐系统

## 📝 更新日志

### v1.0.0 - 基础功能
- 会话管理系统
- 内容过滤系统
- 黑名单管理
- 违禁词检测

### v1.1.0 - 撤回处理
- 撤回消息检测
- 静默记录处理
- 灵活查询功能

### v1.2.0 - 系统优化
- 权限控制优化
- 性能提升
- 文档整合

### v1.3.0 - AI人格系统（历史）
- 曾支持多个人格与 `/persona` 切换（后续版本已简化为固定小喵）

### v1.7.0 - 人设与命令精简
- 固定小喵（猫娘）单一人设，移除多人格与 `/persona`
- 语音音色改为 `/voices set` / `/voices current`；配置删除 `AVAILABLE_PERSONAS`、`DEFAULT_PERSONA`
- 默认关键词触发词精简为 `小喵`（仍可用 `/trigger` 管理）

### v1.4.0 - 触发词配置
- 灵活的触发词配置
- 动态群名片检测
- 多种触发方式

### v1.5.0 - 图片处理
- 违禁图片检测
- 图片内容记录
- 撤回消息内容恢复

### v1.6.0 - 权限分离
- 管理员群聊功能
- 权限分级管理
- 内容过滤权限控制

---

**注意**：本系统需要Python 3.7+环境，建议在Linux/Windows服务器上运行。所有数据存储在本地SQLite数据库中，请定期备份数据。