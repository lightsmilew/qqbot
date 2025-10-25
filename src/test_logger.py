#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试日志配置功能
"""

from logger_config import get_logger
import traceback

def test_logger():
    """测试日志记录功能"""
    
    # 获取日志记录器
    logger = get_logger('test')
    
    # 测试不同级别的日志
    logger.debug('这是DEBUG级别的日志')
    logger.info('这是INFO级别的日志')
    logger.warning('这是WARNING级别的日志')
    logger.error('这是ERROR级别的日志')
    logger.critical('这是CRITICAL级别的日志')
    
    # 测试异常日志记录
    try:
        # 模拟一个异常
        result = 1 / 0
    except Exception as e:
        logger.error(f"发生异常: {str(e)}\n堆栈追踪:\n{traceback.format_exc()}")
    
    print("日志测试完成！请查看 logs 目录下的日志文件。")

if __name__ == "__main__":
    test_logger()
