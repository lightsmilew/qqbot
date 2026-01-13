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

# 数据库配置
DATABASE_PATH = "qqbot_sessions.db"

# 会话配置
MAX_CONTEXT_LENGTH = 50  # 最大上下文消息数量
# 总结配置
SUMMARY_MAX_CONTEXT_LENGTH = 150 #大上下文消息数量
# 触发词配置
TRIGGER_WORDS = ["小喵", "小御"] # 关键词触发词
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
ACCOUNT_COOKIE = "uin=1529182157; wxunionid=; music_ignore_pskey=202306271436Hn@vBj; euin=oK4ANK6Fow6k7z**; wxopenid=; ts_uid=7648677869; psrf_qqunionid=79760F38FF1A6C0DB8BAE7CD168A776B; tmeLoginType=2; psrf_qqrefresh_token=76780BD1B00B10791245CA2C118E0F1E; psrf_qqaccess_token=1D750A450C3AC113AC05AEDA0C18B95E; wxrefresh_token=; login_type=1; fqm_sessionid=0061cb05-6eec-4a42-8320-fe7ee3bbae8f; psrf_musickey_createtime=1768122386; qqmusic_key=Q_H_L_63k3N0nXIgQdbHgftJCQBqDkU1-pTy16_m874Q8ACLYZlPYnEH4DuAif_xmDGqgb_EOKu1F_GZR5momXbx4dC12VU; qm_keyst=Q_H_L_63k3N0nXIgQdbHgftJCQBqDkU1-pTy16_m874Q8ACLYZlPYnEH4DuAif_xmDGqgb_EOKu1F_GZR5momXbx4dC12VU; ts_last=y.qq.com/; ptcz=7453489a9cb7c2b579af0ac5e4735b2e06d949627dfbcdd75277115fbe72a1f2; psrf_access_token_expiresAt=1773306386; pgv_info=ssid=s8862326280; RK=g1BKSiFEUV; _qpsvr_localtk=0.3001991983147009; pgv_pvid=8100320808; psrf_qqopenid=40AF47187EA21025C4B405DF3151C4C6; fqm_pvqid=29ac895f-32af-4772-a704-614867c19262"