#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
QQ机器人启动脚本
"""

import sys
import os

# 添加src目录到Python路径
sys.path.append(os.path.join(os.path.dirname(__file__), 'src'))

# 导入并运行主程序
if __name__ == "__main__":
    from src.main import *
