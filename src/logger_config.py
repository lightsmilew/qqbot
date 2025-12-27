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


class PreserveMainLogHandler(TimedRotatingFileHandler):
    """自定义的按日期轮转处理器，平时写入当前日期的日志文件，轮转时将日志追加到总日志文件"""
    
    def __init__(self, main_log_path, when='midnight', interval=1, backupCount=0, encoding=None, delay=False, utc=False):
        """
        初始化处理器
        
        Args:
            main_log_path: 总日志文件路径（all.log），用于轮转时追加
            when: 轮转时间（默认：midnight）
            interval: 轮转间隔（默认：1天）
            backupCount: 保留的日期日志文件数量（默认：0，不删除）
            encoding: 文件编码（默认：None，使用系统默认）
            delay: 是否延迟打开文件（默认：False）
            utc: 是否使用UTC时间（默认：False，使用本地时间）
        """
        # 计算当前日期的日志文件路径
        current_date = time.strftime('%Y-%m-%d', time.localtime())
        log_dir = os.path.dirname(main_log_path)
        base_name = os.path.splitext(os.path.basename(main_log_path))[0]  # 去掉路径和扩展名，得到 'all'
        current_date_log_path = os.path.join(log_dir, f'{base_name}-{current_date}.log')
        
        # 保存总日志文件路径，用于轮转时追加
        self.main_log_path = main_log_path
        
        # 使用当前日期的日志文件路径初始化父类
        super().__init__(current_date_log_path, when=when, interval=interval, backupCount=backupCount, 
                        encoding=encoding, delay=delay, utc=utc)
    
    def doRollover(self):
        """
        执行轮转：将昨天的日期日志文件内容追加到总日志文件（all.log），然后创建新的日期日志文件
        """
        if self.stream:
            self.stream.close()
            self.stream = None
        
        # 保存昨天的日志文件路径（轮转时 baseFilename 还是昨天的日期）
        yesterday_log_path = self.baseFilename
        
        # 如果昨天的日期日志文件存在，将其内容追加到总日志文件（all.log）
        if os.path.exists(yesterday_log_path):
            try:
                # 读取昨天的日志文件内容
                with open(yesterday_log_path, 'r', encoding=self.encoding or 'utf-8') as f:
                    yesterday_content = f.read()
                
                # 追加到总日志文件（all.log）
                if yesterday_content.strip():  # 如果内容不为空
                    with open(self.main_log_path, 'a', encoding=self.encoding or 'utf-8') as f:
                        f.write(yesterday_content)
                        if not yesterday_content.endswith('\n'):
                            f.write('\n')
            except Exception as e:
                # 如果处理失败，记录错误但不中断
                print(f"警告：追加日志到总日志文件失败 {yesterday_log_path} -> {self.main_log_path}: {e}")
        
        # 计算今天的日期日志文件路径
        current_time = time.localtime()
        today_date_str = time.strftime('%Y-%m-%d', current_time)
        log_dir = os.path.dirname(self.main_log_path)
        base_name = os.path.splitext(os.path.basename(self.main_log_path))[0]
        today_log_path = os.path.join(log_dir, f'{base_name}-{today_date_str}.log')
        
        # 更新 baseFilename 为今天的日期日志文件路径
        self.baseFilename = today_log_path
        
        # 重新打开今天的日期日志文件（创建新文件）
        self.stream = self._open()
        
        # 清理旧文件（删除2周之前的日志，但保留error级别）
        from datetime import datetime, timedelta
        log_dir = os.path.dirname(self.main_log_path)
        base_name_only = base_name  # 'all'
        
        # 只处理 all-YYYY-MM-DD.log 格式的文件（不处理error日志）
        if base_name_only == 'all':
            # 计算2周前的日期
            two_weeks_ago = datetime.now() - timedelta(days=14)
            threshold_date_str = two_weeks_ago.strftime('%Y-%m-%d')
            
            # 查找所有匹配的文件：all-YYYY-MM-DD.log
            pattern = re.compile(rf'^{re.escape(base_name_only)}-(\d{{4}}-\d{{2}}-\d{{2}})\.log$')
            
            for filename in os.listdir(log_dir):
                match = pattern.match(filename)
                if match:
                    file_date_str = match.group(1)
                    # 如果文件日期早于2周前，删除文件
                    if file_date_str < threshold_date_str:
                        file_path = os.path.join(log_dir, filename)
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
    
    # 自定义文件名格式函数：统一处理 all.log 和 error.log 的轮转文件命名
    # all.log: all.log.2025-01-21 -> all-2025-01-21.log
    # error.log: error.log.1 -> error-1.log
    def log_namer(name):
        # 处理日期轮转格式（all.log）
        date_match = re.match(r'^(.+)\.log\.(\d{4}-\d{2}-\d{2})$', name)
        if date_match:
            base_name, date_str = date_match.groups()
            return f'{base_name}-{date_str}.log'
        
        # 处理数字轮转格式（error.log）
        num_match = re.match(r'^error\.log\.(\d+)$', name)
        if num_match:
            num = num_match.group(1)
            return f'error-{num}.log'
        
        return name
    
    # 文件处理器 - 所有级别的日志（按日期轮转，保留 all.log 作为总日志）
    all_log_file = os.path.join(log_dir, 'all.log')
    file_handler = PreserveMainLogHandler(
        all_log_file,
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
