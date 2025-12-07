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
import shutil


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
    """自定义的按日期轮转处理器，轮转时保留主日志文件（all.log），只复制当天的日志到新文件"""
    
    def doRollover(self):
        """
        执行轮转：从 all.log 中提取当天的日志，写入新文件，但保留主日志文件继续追加
        """
        if self.stream:
            self.stream.close()
            self.stream = None
        
        # 获取当前日期字符串（昨天的日期，因为轮转发生在午夜，此时是新的一天）
        # 轮转时应该保存的是昨天的日志
        current_time = time.localtime()
        # 计算昨天的日期
        yesterday_time = time.localtime(time.mktime(current_time) - 86400)  # 减去一天（秒数）
        date_str = time.strftime('%Y-%m-%d', yesterday_time)
        
        # 构建新文件名：all-YYYY-MM-DD.log
        base_name = os.path.splitext(self.baseFilename)[0]  # 去掉 .log
        new_filename = f'{base_name}-{date_str}.log'
        
        # 如果主日志文件存在，提取当天的日志写入新文件
        if os.path.exists(self.baseFilename):
            try:
                # 日志日期格式正则: [2025-01-21 11:36:02]
                date_pattern = re.compile(r'^\[(\d{4}-\d{2}-\d{2})\s+\d{2}:\d{2}:\d{2}\]')
                
                # 读取 all.log 的所有内容
                with open(self.baseFilename, 'r', encoding='utf-8') as f:
                    all_lines = f.readlines()
                
                # 找到第一行符合条件的日志（当天的日志）
                first_today_index = None
                for i, line in enumerate(all_lines):
                    match = date_pattern.match(line.strip())
                    if match:
                        log_date = match.group(1)
                        if log_date == date_str:
                            # 找到第一行当天的日志
                            first_today_index = i
                            break
                
                # 如果找到当天的日志，从第一行到文件末尾的所有内容都包含进去
                if first_today_index is not None:
                    today_lines = all_lines[first_today_index:]
                    # 写入新文件
                    with open(new_filename, 'w', encoding='utf-8') as f:
                        f.writelines(today_lines)
            except Exception as e:
                # 如果处理失败，记录错误但不中断
                print(f"警告：提取当天日志失败 {self.baseFilename} -> {new_filename}: {e}")
        
        # 重新打开主日志文件（追加模式），不清空内容
        self.stream = self._open()
        
        # 清理旧文件（保留 backupCount 个）
        if self.backupCount > 0:
            # 获取所有按日期轮转的文件
            log_dir = os.path.dirname(self.baseFilename)
            base_name_only = os.path.basename(base_name)  # 只获取文件名部分（all）
            
            # 查找所有匹配的文件：all-YYYY-MM-DD.log
            pattern = re.compile(rf'^{re.escape(base_name_only)}-(\d{{4}}-\d{{2}}-\d{{2}})\.log$')
            dated_files = []
            
            for filename in os.listdir(log_dir):
                match = pattern.match(filename)
                if match:
                    file_path = os.path.join(log_dir, filename)
                    if os.path.isfile(file_path):
                        dated_files.append((match.group(1), file_path))  # (日期字符串, 文件路径)
            
            # 按日期排序（最新的在前）
            dated_files.sort(key=lambda x: x[0], reverse=True)
            
            # 删除超过 backupCount 的文件
            for date_str_old, file_path in dated_files[self.backupCount:]:
                try:
                    os.remove(file_path)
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
        backupCount=30,  # 保留30天的日志文件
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
