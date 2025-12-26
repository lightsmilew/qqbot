#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
邮箱服务模块 - 用于发送验证码邮件
"""
import smtplib
import random
import string
from email.mime.text import MIMEText
from email.header import Header
from email.utils import formataddr
from datetime import datetime, timedelta
from logger_config import get_logger
from config import EMAIL_SENDER, EMAIL_PASSWORD, EMAIL_SMTP_SERVER, EMAIL_SMTP_PORT, EMAIL_SENDER_NAME

logger = get_logger('email_service')

def generate_verification_code(length=6):
    """生成随机验证码"""
    return ''.join(random.choices(string.digits, k=length))

def send_verification_email(email: str, code: str, code_type: str = 'register') -> bool:
    """
    发送验证码邮件
    
    Args:
        email: 收件人邮箱
        code: 验证码
        code_type: 验证码类型 ('register' 或 'reset_password')
    
    Returns:
        bool: 是否发送成功
    """
    try:
        if code_type == 'register':
            subject = '注册验证码 - 礼包管理系统'
            content = f'''
主人你好呀~这是注册验证码喵😺

您的验证码是：{code}

请在10分钟内使用此验证码完成注册。

如果这不是您的操作，请忽略此邮件。

--
来自小喵的邮件🐾
            '''
        elif code_type == 'reset_password':
            subject = '找回密码验证码 - 礼包管理系统'
            content = f'''
主人你好呀~这是找回密码验证码喵😺

您的验证码是：{code}

请在10分钟内使用此验证码重置密码。

如果这不是您的操作，请立即联系管理员。

--
来自小喵的邮件🐾
            '''
        else:
            subject = '验证码 - 礼包管理系统'
            content = f'''
主人你好呀~这是验证码喵😺

您的验证码是：{code}

请在10分钟内使用此验证码。

如果这不是您的操作，请忽略此邮件。

--
来自小喵的邮件🐾
            '''
        
        # 构建邮件内容
        message = MIMEText(content.strip(), 'plain', 'utf-8')
        # From字段要符合RFC标准，使用formataddr格式化：名称 <邮箱地址>
        message['From'] = formataddr((Header(EMAIL_SENDER_NAME, 'utf-8').encode(), EMAIL_SENDER))
        message['To'] = email
        message['Subject'] = Header(subject, 'utf-8')
        
        # 发送邮件
        server = smtplib.SMTP_SSL(EMAIL_SMTP_SERVER, EMAIL_SMTP_PORT)
        server.login(EMAIL_SENDER, EMAIL_PASSWORD)
        server.sendmail(EMAIL_SENDER, [email], message.as_string())
        server.quit()
        
        logger.info(f"验证码邮件发送成功: {email}, 类型: {code_type}")
        return True
    except Exception as e:
        logger.error(f"发送验证码邮件失败: {email}, 错误: {e}", exc_info=True)
        return False

