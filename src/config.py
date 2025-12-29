#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
机器人配置文件
"""

# WebSocket 配置
WEBSOCKET_URI = "ws://120.48.44.110:3001"

# Http API 配置
HTTP_URL = "http://120.48.44.110:3000"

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

# 人格配置
AVAILABLE_PERSONAS = ["猫娘", "御姐", "柯南", "贴吧嘴臭老哥", "女大"]  # 可用人格列表
DEFAULT_PERSONA = "猫娘"  # 默认人格

# 回复表情包概率（0~1）。用于控制每次文本回复后是否追加随机贴纸
STICKER_REPLY_PROB = 0.4

# 数据库配置
DATABASE_PATH = "qqbot_sessions.db"

# 会话配置
MAX_CONTEXT_LENGTH = 50  # 最大上下文消息数量
# 总结配置
SUMMARY_MAX_CONTEXT_LENGTH = 200 # 最大上下文消息数量
# 触发词配置
TRIGGER_WORDS = ["小喵", "小御", "bot"] # 关键词触发词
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

# Web登录系统配置
# 邮箱配置（用于发送验证码）
EMAIL_SENDER = '3826354253@qq.com'  # 发件人邮箱
EMAIL_PASSWORD = 'qmstedfwiglbccdi'  # 邮箱授权码
EMAIL_SMTP_SERVER = 'smtp.qq.com'  # SMTP服务器
EMAIL_SMTP_PORT = 465  # SMTP端口
EMAIL_SENDER_NAME = '小喵的邮件🐾'  # 发件人名称

# Web服务器配置
ENABLE_WEB_SERVER = False  # 是否启用Web服务器
WEB_PORT = 5000  # Web服务器端口
WEB_HOST = '0.0.0.0'  # Web服务器监听地址

# 音乐配置
ACCOUNT_COOKIE = "wxunionid=; qm_keyst=Q_H_L_63k3N__-S9D-tYuLgicXg1l1PVsxW-mJVg6-F6yBpcVCDGcHAd0uDEQuyd2SBDMPLTrWvHO7coYq3k1fCy4taUMiwBTRl7w; ts_uid=7957304975; psrf_qqunionid=18C9A995483F7391305D381921C6B770; tmeLoginType=2; uin=3826354253; psrf_qqrefresh_token=CDEF6AC7FC616F164E8F6CDB065736E4; wxrefresh_token=; psrf_qqaccess_token=BD7A82F3EAE891A09105D9F597BC4AC5; wxopenid=; login_type=1; qqmusic_key=Q_H_L_63k3N__-S9D-tYuLgicXg1l1PVsxW-mJVg6-F6yBpcVCDGcHAd0uDEQuyd2SBDMPLTrWvHO7coYq3k1fCy4taUMiwBTRl7w; fqm_sessionid=d666bc3c-f050-42e5-9461-48dde0567eb0; psrf_musickey_createtime=1766993753; ts_last=y.qq.com/; ptcz=50b9b0f4c6232ae1c22989e9d1a117727a4398d715d7cf5f25c64f074ba87d55; psrf_access_token_expiresAt=1772177753; pgv_info=ssid=s1290189182; RK=gyFVdcyqly; _qpsvr_localtk=0.9894000463052157; pgv_pvid=2642038652; euin=oicA7wok7e-koz**; music_ignore_pskey=202306271436Hn@vBj; psrf_qqopenid=D63C573E578C2DC3B0B581DEFBF5171F; fqm_pvqid=b7cd46a9-1f30-4602-b2d4-ec35ac747bbd"