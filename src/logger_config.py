#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
全局日志配置模块
"""

import logging
import os
from logging.handlers import RotatingFileHandler, TimedRotatingFileHandler
from logging import Formatter
import time
import re


class CSTFormatter(Formatter):
    """东八区时间格式化器"""
    
    def formatTime(self, record, datefmt=None):
        # 获取东八区时间戳
        ct = time.localtime(record.created)  # 直接使用本地时间
        if datefmt:
            s = time.strftime(datefmt, ct)
        else:
            s = time.strftime('%Y-%m-%d %H:%M:%S', ct)
        return s


class DateRotatingLogHandler(TimedRotatingFileHandler):
    """自定义的按日期轮转处理器，日志按日期保存为 all-YYYY-MM-DD.log 格式"""
    
    def __init__(self, log_dir, base_name='all', when='midnight', interval=1, backupCount=0, encoding=None, delay=False, utc=False):
        """
        初始化处理器
        
        Args:
            log_dir: 日志文件存储目录
            base_name: 日志文件基础名称（默认：'all'）
            when: 轮转时间（默认：midnight）
            interval: 轮转间隔（默认：1天）
            backupCount: 保留的日期日志文件数量（默认：0，不删除）
            encoding: 文件编码（默认：None，使用系统默认）
            delay: 是否延迟打开文件（默认：False）
            utc: 是否使用UTC时间（默认：False，使用本地时间）
        """
        # 计算当前日期的日志文件路径
        current_date = time.strftime('%Y-%m-%d', time.localtime())
        current_date_log_path = os.path.join(log_dir, f'{base_name}-{current_date}.log')
        
        # 保存配置信息
        self.log_dir = log_dir
        self.base_name = base_name
        
        # 使用当前日期的日志文件路径初始化父类
        super().__init__(current_date_log_path, when=when, interval=interval, backupCount=backupCount, 
                        encoding=encoding, delay=delay, utc=utc)
    
    def doRollover(self):
        """
        执行轮转：创建新的日期日志文件，并清理2周前的旧日志文件
        """
        if self.stream:
            self.stream.close()
            self.stream = None
        
        # 计算今天的日期日志文件路径
        current_time = time.localtime()
        today_date_str = time.strftime('%Y-%m-%d', current_time)
        today_log_path = os.path.join(self.log_dir, f'{self.base_name}-{today_date_str}.log')
        
        # 更新 baseFilename 为今天的日期日志文件路径
        self.baseFilename = today_log_path
        
        # 重新打开今天的日期日志文件（创建新文件）
        self.stream = self._open()
        
        # 清理旧文件（删除2周之前的日志，但保留error级别）
        from datetime import datetime, timedelta
        
        # 只处理 all-YYYY-MM-DD.log 格式的文件（不处理error日志）
        if self.base_name == 'all':
            # 计算2周前的日期
            two_weeks_ago = datetime.now() - timedelta(days=14)
            threshold_date_str = two_weeks_ago.strftime('%Y-%m-%d')
            
            # 查找所有匹配的文件：all-YYYY-MM-DD.log
            pattern = re.compile(rf'^{re.escape(self.base_name)}-(\d{{4}}-\d{{2}}-\d{{2}})\.log$')
            
            for filename in os.listdir(self.log_dir):
                match = pattern.match(filename)
                if match:
                    file_date_str = match.group(1)
                    # 如果文件日期早于2周前，删除文件
                    if file_date_str < threshold_date_str:
                        file_path = os.path.join(self.log_dir, filename)
                        if os.path.isfile(file_path):
                            try:
                                os.remove(file_path)
                                print(f"已删除2周前的日志文件: {filename} (日期: {file_date_str})")
                            except Exception as e:
                                print(f"警告：删除旧日志文件失败 {file_path}: {e}")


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
    
    # 自定义文件名格式函数：处理 error.log 的轮转文件命名
    # error.log: error.log.1 -> error-1.log
    def log_namer(name):
        # 处理数字轮转格式（error.log）
        num_match = re.match(r'^error\.log\.(\d+)$', name)
        if num_match:
            num = num_match.group(1)
            return f'error-{num}.log'
        
        return name
    
    # 文件处理器 - 所有级别的日志（按日期轮转，保存为 all-YYYY-MM-DD.log 格式）
    file_handler = DateRotatingLogHandler(
        log_dir=log_dir,
        base_name='all',
        when='midnight',  # 每天午夜轮转
        interval=1,  # 每1天
        backupCount=0,  # 不使用backupCount，改为在轮转时删除2周前的日志
        encoding='utf-8'
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)
    
    # 错误日志文件 - 只记录ERROR和CRITICAL（按大小轮转）
    error_log_file = os.path.join(log_dir, 'error.log')
    error_handler = RotatingFileHandler(
        error_log_file,
        maxBytes=10 * 1024 * 1024,  # 10MB
        backupCount=5,
        encoding='utf-8'
    )
    error_handler.namer = log_namer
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
