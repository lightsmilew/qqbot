#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
全局日志配置模块
"""

import logging
import os
from logging.handlers import RotatingFileHandler
from datetime import datetime
from logging import Formatter
import time


class CSTFormatter(Formatter):
    """东八区时间格式化器"""
    
    def formatTime(self, record, datefmt=None):
        # 获取东八区时间戳
        ct = time.localtime(record.created + 8 * 3600)  # 加上8小时偏移
        if datefmt:
            s = time.strftime(datefmt, ct)
        else:
            s = time.strftime('%Y-%m-%d %H:%M:%S', ct)
        return s


def setup_logger(name: str = 'qqbot', log_dir: str = 'logs'):
    """
    配置并返回日志记录器
    
    Args:
        name: 日志记录器名称
        log_dir: 日志文件存储目录
    
    Returns:
        配置好的日志记录器
    """
    # 创建日志目录
    if not os.path.exists(log_dir):
        os.makedirs(log_dir)
    
    # 创建日志记录器
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)  # 默认级别为INFO
    
    # 如果已经配置过，直接返回
    if logger.handlers:
        return logger
    
    # 设置日志格式（使用东八区时间）
    formatter = CSTFormatter(
        '[%(asctime)s] [%(levelname)s] [%(name)s] - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    
    # 文件处理器 - 所有级别的日志
    all_log_file = os.path.join(log_dir, 'all.log')
    file_handler = RotatingFileHandler(
        all_log_file,
        maxBytes=10 * 1024 * 1024,  # 10MB
        backupCount=5,
        encoding='utf-8'
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)
    
    # 错误日志文件 - 只记录ERROR和CRITICAL
    error_log_file = os.path.join(log_dir, 'error.log')
    error_handler = RotatingFileHandler(
        error_log_file,
        maxBytes=10 * 1024 * 1024,  # 10MB
        backupCount=5,
        encoding='utf-8'
    )
    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(formatter)
    
    # 控制台处理器 - 输出到控制台
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)
    
    # 添加处理器到日志记录器
    logger.addHandler(file_handler)
    logger.addHandler(error_handler)
    logger.addHandler(console_handler)
    
    return logger


def get_logger(name: str):
    """
    获取日志记录器，如果没有配置则自动配置
    
    Args:
        name: 日志记录器名称
    
    Returns:
        日志记录器
    """
    logger = logging.getLogger(name)
    if not logger.handlers:
        # 如果还没有配置，创建一个基本的配置
        setup_logger(name)
    return logger


# 创建默认的日志记录器
default_logger = setup_logger('qqbot')

if __name__ == '__main__':
    # 测试日志记录
    logger = get_logger('qqbot')
    logger.debug('这是debug信息')
    logger.info('这是info信息')
    logger.warning('这是warning信息')
    logger.error('这是error信息')
    logger.critical('这是critical信息')
