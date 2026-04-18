#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
QQ机器人打包脚本
将项目打包成压缩包
"""

import os
import sys
import shutil
import zipfile
import platform
from pathlib import Path
from datetime import datetime

# 设置控制台编码
if platform.system() == "Windows":
    import codecs
    sys.stdout = codecs.getwriter('utf-8')(sys.stdout.detach())
    sys.stderr = codecs.getwriter('utf-8')(sys.stderr.detach())

class QQBotBuilder:
    def __init__(self):
        self.project_root = Path(__file__).parent
        self.src_dir = self.project_root / "src"
        self.docs_dir = self.project_root / "docs"
        self.dist_dir = self.project_root / "dist"
        self.temp_dir = self.project_root / "temp_package"
        
    def clean_dirs(self):
        """清理目录"""
        print("Cleaning directories...")
        
        # 清理临时目录
        if self.temp_dir.exists():
            shutil.rmtree(self.temp_dir)
            print(f"Cleaned temp directory: {self.temp_dir}")
        
        # 清理dist目录
        if self.dist_dir.exists():
            shutil.rmtree(self.dist_dir)
            print(f"Cleaned output directory: {self.dist_dir}")
        
        # 创建目录
        self.dist_dir.mkdir(exist_ok=True)
        self.temp_dir.mkdir(exist_ok=True)
        print("Directories created")
    
    def copy_files(self):
        """复制项目文件"""
        print("Copying project files...")
        
        # 复制src目录（排除临时文件和logs文件夹）
        if self.src_dir.exists():
            exclude_dirs = ["__pycache__", ".pytest_cache", ".mypy_cache", ".coverage", "logs"]
            # 增加 config.py 排除，防止将真实配置（含密钥等）打包出去
            exclude_files = ["*.pyc", "*.pyo", "*.pyd", ".DS_Store", "Thumbs.db", "*.log", "config.py"]
            self.copy_tree_exclude(self.src_dir, self.temp_dir / "src", exclude_dirs, exclude_files)
            print("Copied src directory (excluded temp files and logs folder)")

        # 复制docs目录（如存在）
        if self.docs_dir.exists():
            exclude_dirs_docs = ["__pycache__", ".pytest_cache", ".mypy_cache", ".coverage"]
            exclude_files_docs = ["*.pyc", "*.pyo", "*.pyd", ".DS_Store", "Thumbs.db", "*.log"]
            self.copy_tree_exclude(self.docs_dir, self.temp_dir / "docs", exclude_dirs_docs, exclude_files_docs)
            print("Copied docs directory")
        
        # 复制requirements.txt
        req_file = self.project_root / "requirements.txt"
        if req_file.exists():
            shutil.copy2(req_file, self.temp_dir / "requirements.txt")
            print("Copied requirements.txt")
        
        # 复制README.md（如果存在）
        readme_file = self.project_root / "README.md"
        if readme_file.exists():
            shutil.copy2(readme_file, self.temp_dir / "README.md")
            print("Copied README.md")

        # 复制部署脚本（如存在）
        napcat_script = self.project_root / "NapCatDeployment.sh"
        if napcat_script.exists():
            shutil.copy2(napcat_script, self.temp_dir / "NapCatDeployment.sh")
            print("Copied NapCatDeployment.sh")

        qqbot_script = self.project_root / "QQBotDeployment.sh"
        if qqbot_script.exists():
            shutil.copy2(qqbot_script, self.temp_dir / "QQBotDeployment.sh")
            print("Copied QQBotDeployment.sh")
    
    def copy_tree_exclude(self, src, dst, exclude_dirs, exclude_files=None):
        """复制目录树，排除指定文件夹和文件"""
        if exclude_files is None:
            exclude_files = []
            
        src = Path(src)
        dst = Path(dst)
        
        # 创建目标目录
        dst.mkdir(parents=True, exist_ok=True)
        
        for item in src.iterdir():
            if item.is_file():
                # 检查是否应该排除此文件
                should_exclude = False
                for pattern in exclude_files:
                    if pattern.startswith("*."):
                        # 文件扩展名匹配
                        if item.suffix == pattern[1:]:
                            should_exclude = True
                            break
                    elif item.name == pattern:
                        # 完全匹配
                        should_exclude = True
                        break
                
                if should_exclude:
                    print(f"  Skipping file: {item.name}")
                else:
                    # 复制文件
                    shutil.copy2(item, dst / item.name)
            elif item.is_dir() and item.name not in exclude_dirs:
                # 递归复制目录（排除指定文件夹）
                self.copy_tree_exclude(item, dst / item.name, exclude_dirs, exclude_files)
            else:
                # 跳过排除的目录
                print(f"  Skipping directory: {item.name} (in {src.name})")
    
    def create_startup_script(self):
        """创建启动脚本"""
        print("Creating startup scripts...")
        
        # Windows批处理文件（包含虚拟环境创建与激活）
        bat_content = '''@echo off
setlocal
echo ======================================
echo   QQBot - Startup (Windows)
echo ======================================
echo.
echo Python 3.7+ is required.
echo Creating/activating virtual environment in .venv ...

REM Create venv if not exists
if not exist .venv (
    python -m venv .venv
)

REM Activate venv
call .venv\\Scripts\\activate

echo Installing dependencies...
pip install -r requirements.txt
echo.
echo Starting bot...
python src\\main.py

endlocal
'''
        with open(self.temp_dir / "start.bat", 'w', encoding='utf-8') as f:
            f.write(bat_content)
        print("Created start.bat")
        
        # Linux/Mac shell脚本（包含虚拟环境创建与激活）
        shell_content = '''#!/bin/bash
set -e
echo "======================================"
echo "  QQBot - Startup (Linux/Mac)"
echo "======================================"
echo ""
echo "Python 3.7+ is required."
echo "Creating/activating virtual environment in .venv ..."

# Create venv if not exists
if [ ! -d ".venv" ]; then
  python3 -m venv .venv
fi

# Activate venv
source .venv/bin/activate

echo "Installing dependencies..."
pip3 install -r requirements.txt
echo ""
echo "Starting bot..."
python3 src/main.py
'''
        with open(self.temp_dir / "start.sh", 'w', encoding='utf-8') as f:
            f.write(shell_content)
        
        # 设置执行权限
        if platform.system() != "Windows":
            os.chmod(self.temp_dir / "start.sh", 0o755)
        print("Created start.sh")
    
    def create_config_template(self):
        """创建配置模板"""
        print("Creating configuration template...")
        
        config_template = '''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
QQ Bot 配置示例文件
复制本文件为 src/config.py 并根据实际环境修改
"""

# WebSocket 配置
WEBSOCKET_URI = "ws://<your-websocket-host>:<port>"

# Http API 配置
HTTP_URL = "http://<your-http-host>:<port>"

# 音乐网页：/music 回复中的外链前缀（不要末尾 /）；默认与 HTTP_URL 同源主机
from urllib.parse import urlparse as _cfg_music_parse_http
_cfg_music_pu = _cfg_music_parse_http(HTTP_URL)
MUSIC_WEB_PUBLIC_BASE = f"{_cfg_music_pu.scheme or 'http'}://{_cfg_music_pu.hostname or '127.0.0.1'}"
MUSIC_PLAY_TOKEN_TTL_SECONDS = 600      # 播放链接 token 有效期（秒），默认 10 分钟
MUSIC_WEB_BIND = "0.0.0.0"
MUSIC_WEB_PORT = 80                     # Windows 绑定 80 常需管理员权限

# OneBot / NapCat 等与 HTTP、WebSocket 共用的访问令牌；留空则不鉴权
ACCESS_TOKEN = ""

# DeepSeek API 配置
DEEPSEEK_API_KEY = ""            # DeepSeek API Key（必填）
DEEPSEEK_BASE_URL = "https://api.deepseek.com"

# 豆包API 配置
DOUBAO_API_KEY = ""              # 豆包 API Key（可选）
DOUBAO_BASE_URL = "https://ark.cn-beijing.volces.com/api/v3"  # 豆包API基础URL
DOUBAO_MODEL = "doubao-seed-1-6-vision-250815"                # 豆包识图模型名称
DOUBAO_IMAGE_MODEL = "doubao-seedream-3-0-t2i-250415"         # 豆包生图模型名称

# 主人账号配置（用于权限控制），例如："123456789"
MASTER_USER_ID = ""
MASTER_USER_CARD = "浅笑"

# 机器人配置
ENABLE_GROUP_CONVERSATION = True        # 启用群聊统一会话

# 主人被 @ 后若超时未在该群发言：由机器人代为接话并说明主人在忙（详见 docs）
ENABLE_MASTER_BUSY_AUTO_REPLY = True
MASTER_BUSY_REPLY_TIMEOUT_SECONDS = 60
# 以下为大模型提示文案，可按需修改；完整语义说明见 docs/QQBot_完整使用指南.md
MASTER_BUSY_REPLY_HINT = (
    '\n\n【代为回复】对方 @ 的是主人，主人在该群尚未发言。'
    '请先针对对方消息做完整、贴切的正常回复，再说明主人可能在忙、稍后才能看消息。'
)
MASTER_BUSY_REPLY_HINT_IN_CONTEXT = (
    '\n\n【代为回复】对方 @ 的是主人，主人在该群尚未发言；上文已有对方消息。'
    '请先针对该条做完整回复，禁止只回一句「主人在忙」；再补充主人在忙说明。'
)
MASTER_BUSY_REPLY_TEXT = "主人现在可能正忙，暂时没看手机，有事可以先留言喵~"

# 数据库配置
DATABASE_PATH = "qqbot_sessions.db"
# 拉图还原：图片缓存在磁盘目录（相对项目根），定期与 cleanup-logs 一并按天数清理
IMAGE_CACHE_DIR = "cache/images"
IMAGE_CACHE_RETENTION_DAYS = 14

# 会话配置
MAX_CONTEXT_LENGTH = 50                 # 最大上下文消息数量

# 总结配置
SUMMARY_MAX_CONTEXT_LENGTH = 150        # 总结等功能使用的最大上下文长度

# 触发词配置
TRIGGER_WORDS = ["小喵"]                # 关键词触发词
ENABLE_AT_TRIGGER = True
ENABLE_KEYWORD_TRIGGER = True
ENABLE_COMMAND_TRIGGER = True
ENABLE_USER_ID_TRIGGER = False
ALLOWED_USER_IDS = []                   # 启用按用户ID触发时的白名单

# 内容过滤配置
ENABLE_CONTENT_FILTER = True
ENABLE_IMAGE_FILTER = True

# 默认管理员群聊配置（填写真实群号）
DEFAULT_ADMIN_GROUPS = [
    # {
    #     'group_id': '<your-group-id>',
    #     'group_name': '默认管理员群聊'
    # },
]

# 礼包模块（仅 QQ 指令 /gift 与定时自动领取；无 Web 端）
# GIFT_MODULE_ENABLED 为 False 时，下面两项均不生效
GIFT_MODULE_ENABLED = True
GIFT_BOT_COMMANDS_ENABLED = True        # /gift 命令
GIFT_AUTO_CLAIM_ENABLED = True          # 每日定时领取已绑定礼包

# 音乐功能使用的 QQ 音乐 Cookie，从浏览器 y.qq.com 登录后复制；留空则 /music 不可用
ACCOUNT_COOKIE = ""
'''
        
        # 使用更直观的示例文件名，避免与真实 config.py 混淆
        with open(self.temp_dir / "config.example.py", 'w', encoding='utf-8') as f:
            f.write(config_template)
        print("Created configuration template")
    
    def create_readme(self):
        """创建README文件"""
        print("Creating README file...")
        # 优先使用项目根目录下维护的 README，如果不存在则生成一个基础版本
        project_readme = self.project_root / "README.md"
        target_readme = self.temp_dir / "README.md"

        if project_readme.exists():
            shutil.copy2(project_readme, target_readme)
            print("Copied existing README.md from project root")
        else:
            readme_content = '''# QQ Bot

本压缩包为 QQBot 部署包，包含源码、依赖说明及启动脚本。

## 快速开始

1. 安装依赖：
```bash
pip install -r requirements.txt
```

2. 将 `config.example.py` 复制为 `src/config.py` 并按实际环境修改。

3. 启动（推荐直接使用 main.py）：
```bash
python src/main.py
```
'''
            with open(target_readme, 'w', encoding='utf-8') as f:
                f.write(readme_content)
            print("Created default README file")
    
    def create_zip_package(self):
        """创建压缩包"""
        print("Creating zip package...")
        
        # 生成时间戳
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        zip_filename = f"QQBot_{timestamp}.zip"
        zip_path = self.dist_dir / zip_filename
        
        # 创建压缩包
        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
            for root, dirs, files in os.walk(self.temp_dir):
                for file in files:
                    file_path = Path(root) / file
                    arc_path = file_path.relative_to(self.temp_dir)
                    zipf.write(file_path, arc_path)
                    print(f"  Added: {arc_path}")
        
        print(f"Zip package created: {zip_path}")
        return zip_path
    
    def show_build_info(self, zip_path):
        """显示构建信息"""
        print("\n" + "="*50)
        print("Package completed!")
        print("="*50)
        
        print(f"Package: {zip_path}")
        print(f"Size: {zip_path.stat().st_size / 1024 / 1024:.2f} MB")
        
        print("\nPackage contents:")
        print("- src/ - Source code directory (config.py excluded; use config.example.py)")
        print("- docs/ - Documentation (e.g. QQBot_完整使用指南.md)")
        print("- requirements.txt - Python dependencies")
        print("- config.example.py - Configuration template (copy to src/config.py)")
        print("- start.bat / start.sh - Startup scripts (venv + pip + main)")
        print("- README.md - Quick start and deployment script notes")
        
        print("\nUsage steps:")
        print("1. Extract package to target directory")
        print("2. Install dependencies: pip install -r requirements.txt")
        print("3. Configure: copy config.example.py to src/config.py and modify")
        print("4. Start program: run python src/main.py")
    
    def build(self):
        """执行完整打包流程"""
        print("Starting QQ Bot packaging...")
        print("="*50)
        
        try:
            # 清理目录
            self.clean_dirs()
            
            # 复制文件
            self.copy_files()
            
            # 创建启动脚本
            self.create_startup_script()
            
            # 创建配置模板
            self.create_config_template()
            
            # 创建README
            self.create_readme()
            
            # 创建压缩包
            zip_path = self.create_zip_package()
            
            # 显示构建信息
            self.show_build_info(zip_path)
            
            # 清理临时目录
            shutil.rmtree(self.temp_dir)
            print(f"\nCleaned temp directory: {self.temp_dir}")
            
            return True
            
        except Exception as e:
            print(f"\nError during packaging: {e}")
            return False

def main():
    """主函数"""
    print("QQ Bot Package Script")
    print("="*50)
    
    builder = QQBotBuilder()
    
    try:
        success = builder.build()
        if success:
            print("\nPackage completed successfully!")
            return 0
        else:
            print("\nPackage failed!")
            return 1
    except KeyboardInterrupt:
        print("\nPackage interrupted by user")
        return 1
    except Exception as e:
        print(f"\nError during packaging: {e}")
        return 1

if __name__ == "__main__":
    sys.exit(main())