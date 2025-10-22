# QQ机器人完整使用指南

## 🎯 系统概述

这是一个功能完整的QQ机器人系统，集成了会话管理、内容过滤、黑名单管理、违禁词检测、撤回消息处理等功能。

## 📁 项目结构

```
QQBot/
├── main.py                 # 主程序入口
├── web_socket_api.py       # WebSocket消息处理
├── deepseek_api.py         # DeepSeek AI API集成
├── session_manager.py      # 会话管理
├── database.py            # 数据库管理
├── content_filter.py      # 内容过滤和黑名单
├── http_api.py            # HTTP API接口
├── tools.py               # 工具函数
├── db_maintenance.py      # 数据库维护工具
└── qqbot_sessions.db      # SQLite数据库文件
```

## 🚀 快速开始

### 1. 启动机器人
```bash
python main.py
```

### 2. 数据库维护
```bash
python db_maintenance.py
```

## 💬 会话管理系统

### 功能特性
- **自动会话创建**：首次对话自动创建会话
- **上下文记忆**：AI能记住之前的对话内容（最多10条消息）
- **私聊/群聊分离**：不同场景的会话独立管理
- **图片支持**：保存和传递图片URL

### 会话管理命令

#### 基础命令
```
/help                    # 显示帮助信息
/clear                   # 清除当前会话
/sessions                # 查看会话列表
/stats                   # 查看会话统计
/search <关键词>         # 搜索历史消息
/new                     # 创建新会话
```

#### 使用示例
```
# 私聊使用
用户: 你好
机器人: 你好喵~有什么可以帮助你的吗？

用户: /help
机器人: 显示所有可用命令

# 群聊使用（需要@机器人）
用户@机器人: 你好
机器人@用户: 你好喵~有什么可以帮助你的吗？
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

### 过滤机制

#### 处理流程
1. **黑名单检查**：优先检查用户是否在黑名单中
2. **违禁词检测**：检查消息内容是否包含违禁词
3. **智能处理**：根据严重程度决定处理方式
4. **记录违规**：自动记录所有违规行为

#### 严重程度说明
- **warning（警告）**：记录违规行为，但不阻止消息
- **mute（静音）**：阻止消息发送，并发送警告
- **block（屏蔽）**：完全忽略消息，不进行任何处理

## 📊 数据查询系统

### 违规记录查询
```
/violations [用户ID]
```
**示例：**
- `/violations` - 查看所有违规记录
- `/violations 123456789` - 查看特定用户违规记录

### 撤回记录查询
```
/recalls [用户ID] [群号]
```
**示例：**
- `/recalls` - 查看当前群组的所有撤回记录
- `/recalls 123456789` - 查看用户123456789的撤回记录
- `/recalls 123456789 334600759` - 查看用户在特定群组的撤回记录
- `/recalls "" 334600759` - 查看特定群组的所有撤回记录

### 过滤统计
```
/filter stats
```
显示：
- 黑名单用户数量
- 违禁词数量
- 总违规记录数
- 今日违规数

## 🔧 数据库管理

### 数据库结构

#### 用户表 (users)
```sql
CREATE TABLE users (
    user_id TEXT PRIMARY KEY,      -- 用户ID
    nickname TEXT,                -- 用户昵称
    card TEXT,                    -- 群名片
    group_id TEXT,                -- 群ID
    group_name TEXT,              -- 群名称
    created_at TIMESTAMP,         -- 创建时间
    updated_at TIMESTAMP          -- 更新时间
);
```

#### 会话表 (sessions)
```sql
CREATE TABLE sessions (
    session_id TEXT PRIMARY KEY,  -- 会话ID
    user_id TEXT,                 -- 用户ID
    group_id TEXT,                -- 群ID
    session_type TEXT,            -- 会话类型 (private/group)
    context TEXT,                 -- 会话上下文(JSON)
    created_at TIMESTAMP,         -- 创建时间
    updated_at TIMESTAMP,         -- 更新时间
    is_active BOOLEAN             -- 是否活跃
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

#### 违规记录表 (violations)
```sql
CREATE TABLE violations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT,                   -- 用户ID
    group_id TEXT,                  -- 群ID
    violation_type TEXT,            -- 违规类型
    content TEXT,                   -- 违规内容
    matched_word TEXT,              -- 匹配的违禁词
    severity TEXT,                  -- 严重程度
    created_at TIMESTAMP            -- 创建时间
);
```

### 数据库维护

#### 备份数据库
```python
from db_maintenance import backup_database
backup_database()
```

#### 清理旧数据
```python
from db_maintenance import cleanup_old_data
cleanup_old_data(30)  # 清理30天前的数据
```

#### 显示统计信息
```python
from db_maintenance import show_database_stats
show_database_stats()
```

## 🎛️ 权限管理

### 命令权限
- **会话管理命令**：所有用户都可以使用
- **内容过滤命令**：只有特定用户（1529182157）可以使用
- **数据查询命令**：只有特定用户（1529182157）可以使用

### 触发机制
- **私聊**：任何以 `/` 开头的消息都会触发命令处理
- **群聊**：只有特定用户可以使用命令，无需@机器人

## 🔍 撤回消息处理

### 功能特性
- **自动检测**：监听所有撤回消息
- **静默记录**：只记录到数据库，不发送警告
- **灵活查询**：支持按用户和群组查询
- **数据统计**：完整的撤回记录分析

### 处理流程
1. **接收通知**：检测到撤回消息
2. **权限检查**：跳过特定用户的撤回记录
3. **数据记录**：将撤回信息存储到数据库
4. **日志输出**：在控制台输出撤回信息
5. **静默处理**：不发送任何群聊或私聊消息

### 查询命令
```
/recalls [用户ID] [群号]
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

# 搜索历史消息
/search 关键词

# 查看会话列表
/sessions
```

## ⚙️ 配置说明

### 会话配置
```python
# session_manager.py
self.max_context_length = 10  # 最大上下文消息数量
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

### 调试方法
1. 查看控制台日志输出
2. 检查数据库连接和表结构
3. 验证命令参数格式
4. 使用 `/filter stats` 检查系统状态

## 📞 技术支持

### 日志查看
系统会在控制台输出详细的日志信息，包括：
- 消息接收日志
- 数据库操作日志
- 错误信息
- 撤回记录日志

### 数据备份
```bash
# 手动备份数据库
cp qqbot_sessions.db qqbot_sessions_backup.db

# 使用维护工具备份
python db_maintenance.py
```

### 性能优化
1. **定期清理**：清理过期的违规记录
2. **索引优化**：数据库自动创建必要索引
3. **查询限制**：限制查询结果数量
4. **缓存机制**：会话上下文缓存

## 🔮 未来扩展

### 计划功能
- 支持更多消息类型的处理
- 添加机器学习进行异常检测
- 支持撤回消息内容恢复
- 集成更多AI模型

### 扩展建议
- 自定义命令处理
- 插件系统
- 多群组管理
- 数据分析报告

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

---

**注意**：本系统需要Python 3.7+环境，建议在Linux/Windows服务器上运行。所有数据存储在本地SQLite数据库中，请定期备份数据。
