#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
QQ机器人数据库维护脚本
"""

import sys
import os

# 添加src目录到Python路径
sys.path.append(os.path.join(os.path.dirname(__file__), 'src'))

# 导入并运行数据库维护工具
if __name__ == "__main__":
    from src.data.db_maintenance import main
    main()
