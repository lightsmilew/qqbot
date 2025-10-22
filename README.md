# QQ机器人系统

一个功能完整的QQ机器人，集成了会话管理、内容过滤、黑名单管理、违禁词检测、撤回消息处理等功能。

## 🚀 快速开始

### 启动机器人
```bash
python start.py
```

### 数据库维护
```bash
python maintenance.py
```

## 📋 主要功能

### 💬 会话管理
- 自动会话创建和上下文记忆
- 支持私聊和群聊分离
- 完整的消息历史记录

### 🛡️ 内容过滤
- 黑名单管理
- 违禁词检测（支持精确匹配、包含匹配、正则表达式）
- 智能内容过滤和违规记录

### 📊 数据管理
- 违规记录查询
- 撤回消息记录
- 统计分析功能

## 🎛️ 管理命令

### 会话管理
```
/help                    # 显示帮助信息
/clear                   # 清除当前会话
/sessions                # 查看会话列表
/stats                   # 查看会话统计
/search <关键词>         # 搜索历史消息
/new                     # 创建新会话
```

### 内容过滤
```
/blacklist add <用户ID> [原因]     # 添加用户到黑名单
/blacklist remove <用户ID>         # 从黑名单移除用户
/blacklist list                    # 查看黑名单
/word add <违禁词> [类型] [严重程度] # 添加违禁词
/word remove <违禁词>              # 移除违禁词
/word list                         # 查看违禁词列表
```

### 数据查询
```
/violations [用户ID]               # 查看违规记录
/recalls [用户ID] [群号]          # 查看撤回记录
/filter stats                     # 查看过滤统计
```

## 📁 项目结构

```
QQBot/
├── src/                    # 源代码目录
│   ├── main.py            # 主程序入口
│   ├── web_socket_api.py  # WebSocket消息处理
│   ├── deepseek_api.py    # DeepSeek AI API集成
│   ├── session_manager.py # 会话管理
│   ├── content_filter.py  # 内容过滤和黑名单
│   ├── http_api.py        # HTTP API接口
│   ├── tools.py           # 工具函数
│   └── data/              # 数据相关模块
│       ├── database.py    # 数据库管理
│       └── db_maintenance.py # 数据库维护工具
├── docs/                  # 文档目录
│   └── QQBot_完整使用指南.md
├── start.py               # 启动脚本
├── maintenance.py         # 数据库维护脚本
├── qqbot_sessions.db      # SQLite数据库文件
└── README.md             # 项目说明
```

## ⚙️ 配置说明

### 权限设置
- 只有特定用户（1529182157）可以使用管理命令
- 私聊中所有用户都可以使用会话管理命令
- 群聊中需要@机器人才能触发AI对话

### 数据库
- 使用SQLite数据库，无需额外配置
- 自动创建必要的表和索引
- 支持数据备份和恢复

## 📖 详细文档

查看 [QQBot_完整使用指南.md](/docs/QQBot_完整使用指南.md) 获取详细的使用说明和配置信息。

## 🔧 故障排除

### 常见问题
1. **数据库文件损坏**：删除 `qqbot_sessions.db` 文件，重启机器人
2. **命令不响应**：检查用户权限和消息格式
3. **会话不记忆**：检查数据库文件权限

### 调试方法
1. 查看控制台日志输出
2. 使用 `/filter stats` 检查系统状态
3. 检查数据库连接是否正常

## 📞 技术支持

如有问题，请查看详细文档或检查控制台日志输出。

---

**注意**：本系统需要Python 3.7+环境，建议在Linux/Windows服务器上运行。
