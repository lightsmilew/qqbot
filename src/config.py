#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
机器人配置文件
"""
from urllib.parse import urlparse as _music_public_url_parse

# WebSocket 配置
WEBSOCKET_URI = "ws://103.185.248.145:3001"

# Http API 配置
HTTP_URL = "http://103.185.248.145:3000"


MUSIC_WEB_PUBLIC_BASE = "http://lightsmile.ink"
# 播放链接中 token 的有效期（秒），默认 10 分钟
MUSIC_PLAY_TOKEN_TTL_SECONDS = 600
MUSIC_WEB_BIND = "0.0.0.0"
MUSIC_WEB_PORT = 80

# OneBot / NapCat 等与 HTTP、WebSocket 共用的访问令牌；留空表示不鉴权。
# HTTP 请求会带 Authorization: Bearer <ACCESS_TOKEN>；WebSocket 在 URI 上附加 access_token 查询参数。
ACCESS_TOKEN = "11345"

# DeepSeek API 配置
DEEPSEEK_API_KEY = "sk-926cb69d2ef9457fa581fd6eb8fe9444"
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
# 豆包API 配置
DOUBAO_API_KEY = "4c131648-3844-43f5-b621-472af19c75e3"
DOUBAO_BASE_URL = "https://ark.cn-beijing.volces.com/api/v3"  # 豆包API基础URL
DOUBAO_MODEL = "doubao-seed-1-6-vision-250815"  # 豆包识图模型名称
DOUBAO_IMAGE_MODEL = "doubao-seedream-3-0-t2i-250415"
# 主人账号配置
MASTER_USER_ID = "1529182157"  # 主人账号ID，可以修改为其他账号
MASTER_USER_CARD = "浅笑"  # 主人账号群名片
# 机器人配置
ENABLE_GROUP_CONVERSATION = True  # 启用群聊统一会话

# 主人被 @ 后代为说明「主人在忙」（超时后引用原消息回复；主人在该群任意发言则取消定时）
ENABLE_MASTER_BUSY_AUTO_REPLY = True
MASTER_BUSY_REPLY_TIMEOUT_SECONDS = 180  # 3 分钟
# 附在「本条用户原文」后传给大模型（会话里尚未写入该条时使用）
MASTER_BUSY_REPLY_HINT = (
    "\n\n【代为回复】对方 @ 的是主人，主人在该群尚未发言。"
    "你必须先用与平时相同的态度和篇幅，针对对方这句话里具体的问题、话题或情绪做完整回应，不要省略、不要只写套话；"
    "在这部分正常回复之后，另起一两句话说明主人现在可能在忙、稍后才能看消息。"
)
# 会话里已经包含对方这条消息时，本轮只追加本说明（避免重复贴全文导致模型只回「主人在忙」）
MASTER_BUSY_REPLY_HINT_IN_CONTEXT = (
    "\n\n【代为回复】对方 @ 的是主人，主人在该群尚未发言；上文已有对方这条消息。"
    "你必须先像平时一样，针对那条消息做完整、贴切的回复（回答问题、接话、安慰等），禁止只回复「主人在忙」类一句话；"
    "在正常回复写完后，再用一两句话说明主人现在可能在忙、稍后才能看消息。"
)
# 大模型或发送失败时的备用一句
MASTER_BUSY_REPLY_TEXT = "主人现在可能正忙，暂时没看手机，有事可以先留言喵~"

# 数据库配置
DATABASE_PATH = "qqbot_sessions.db"

# 拉图还原：图片缓存在磁盘目录（相对项目根），不按文件名写入 SQLite
IMAGE_CACHE_DIR = "cache/images"
# 与 /push delete logs [天数]、db_maintenance cleanup-logs 联动清理的默认天数一致时可配
IMAGE_CACHE_RETENTION_DAYS = 14

# 会话配置
MAX_CONTEXT_LENGTH = 50  # 最大上下文消息数量
# 总结配置
SUMMARY_MAX_CONTEXT_LENGTH = 150 #大上下文消息数量
# 触发词配置
TRIGGER_WORDS = ["小喵"]  # 关键词触发词
ENABLE_AT_TRIGGER = True # 启用@触发
ENABLE_KEYWORD_TRIGGER = True # 启用关键词触发
ENABLE_COMMAND_TRIGGER = True # 启用命令触发
ENABLE_USER_ID_TRIGGER = False # 启用用户ID触发
ALLOWED_USER_IDS = ["1529182157"] # 允许触发回复的用户ID列表

# 内容过滤配置
ENABLE_CONTENT_FILTER = True  # 启用内容过滤
ENABLE_IMAGE_FILTER = True  # 启用图片过滤

# 默认管理员群聊配置
DEFAULT_ADMIN_GROUPS = [
    {
        'group_id': '701192278',
        'group_name': '默认管理员群聊'
    },
    {
        'group_id': '334600759',
        'group_name': '默认管理员群聊'
    },
    {
        'group_id': '286167203',
        'group_name': '默认管理员群聊'
    }
]

# 礼包模块（数据库表仍保留；关闭后对应能力不可用）
# GIFT_MODULE_ENABLED：总开关，为 False 时下面两项均不生效
# GIFT_BOT_COMMANDS_ENABLED：QQ 指令 /gift
# GIFT_AUTO_CLAIM_ENABLED：每日定时自动领取全部绑定
GIFT_MODULE_ENABLED = True
GIFT_BOT_COMMANDS_ENABLED = True
GIFT_AUTO_CLAIM_ENABLED = True

# 音乐配置
ACCOUNT_COOKIE = "RK=G6BfIcyh1S; ts_uid=4767422176; fqm_pvqid=4b63bbed-caa6-4486-9ee4-bce142177a13; pgv_pvid=5361459300; psrf_qqunionid=18C9A995483F7391305D381921C6B770; ts_last=y.qq.com/; psrf_access_token_expiresAt=1781683222; psrf_qqopenid=D63C573E578C2DC3B0B581DEFBF5171F; music_ignore_pskey=202306271436Hn@vBj; psrf_qqaccess_token=C47BB8B466601459EC33F19B5F6F9F92; wxunionid=; login_type=1; wxrefresh_token=; tmeLoginType=2; euin=oicA7wok7e-koz**; qqmusic_key=Q_H_L_63k3NBy7vGFOfxqKLq_HhROqC4yMdeLcxg-5VS2CXaP062_vNdEiDFHGAYMjqmRYFHRxxEcUhRLO4ta4ISmQa34zjOzsvcg; wxopenid=; fqm_sessionid=50f8e5ed-c87d-42f7-b647-71a8d70238da; psrf_musickey_createtime=1776499222; _qpsvr_localtk=0.7641417197346142; pgv_info=ssid=s9434280650; psrf_qqrefresh_token=25F5FC2D991CB0CEEB5D828698DE7313; ptcz=464dbe6c8a5fb0372c06ac58989f2bf6ee5054afe6a08b2271aec3a33cb11685; qm_keyst=Q_H_L_63k3NBy7vGFOfxqKLq_HhROqC4yMdeLcxg-5VS2CXaP062_vNdEiDFHGAYMjqmRYFHRxxEcUhRLO4ta4ISmQa34zjOzsvcg; uin=3826354253"