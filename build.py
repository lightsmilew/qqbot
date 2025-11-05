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
            exclude_files = ["*.pyc", "*.pyo", "*.pyd", ".DS_Store", "Thumbs.db", "*.log"]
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
call .venv\Scripts\activate

echo Installing dependencies...
pip install -r requirements.txt
echo.
echo Starting bot...
python src\main.py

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
# QQ Bot Configuration Template
# 复制为 src/config.py 并根据实际环境修改
"""

# WebSocket 配置
WEBSOCKET_URI = "ws://<your-websocket-host>:<port>"

# Http API 配置
HTTP_URL = "http://<your-http-host>:<port>"

# DeepSeek API 配置（必填）
DEEPSEEK_API_KEY = ""

# 豆包API 配置（必填）
DOUBAO_API_KEY = ""
DOUBAO_MODEL = "doubao-seed-1-6-vision-250815"
DOUBAO_BASE_URL = "https://ark.cn-beijing.volces.com/api/v3"

# 主人账号配置（用于权限控制），例如："123456789"
MASTER_USER_ID = ""

# 机器人配置
DEFAULT_BOT_CARD = "小喵"
ENABLE_GROUP_CONVERSATION = True

# 人格配置
AVAILABLE_PERSONAS = ["猫娘", "御姐", "柯南", "贴吧嘴臭老哥", "女大"]
DEFAULT_PERSONA = "猫娘"

# 回复表情包概率（0~1）
STICKER_REPLY_PROB = 0.35

# 数据库配置
DATABASE_PATH = "qqbot_sessions.db"

# 会话配置
MAX_CONTEXT_LENGTH = 30

# 触发词配置
TRIGGER_WORDS = ["小喵", "小御", "bot"]
ENABLE_AT_TRIGGER = True
ENABLE_KEYWORD_TRIGGER = True
ENABLE_COMMAND_TRIGGER = True

# 内容过滤配置
ENABLE_CONTENT_FILTER = True
ENABLE_IMAGE_FILTER = True

# 权限配置
ENABLE_ADMIN_GROUPS = True
ENABLE_MASTER_PERMISSIONS = True

# 默认管理员群聊配置（可选；示例见下，填写真实群号后启用）
DEFAULT_ADMIN_GROUPS = [
    # { 'group_id': '<your-group-id>', 'group_name': '管理员群聊' },
]
'''
        
        with open(self.temp_dir / "config_template.py", 'w', encoding='utf-8') as f:
            f.write(config_template)
        print("Created configuration template")
    
    def create_readme(self):
        """创建README文件"""
        print("Creating README file...")
        
        readme_content = '''# QQ Bot

## Quick Start

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Configuration
1. Copy `config_template.py` to `src/config.py`
2. Modify the configuration items in `src/config.py`:
   - `WEBSOCKET_URI`: WebSocket connection address
   - `DEEPSEEK_API_KEY`: DeepSeek API key
   - `MASTER_USER_ID`: Master account ID

### 3. Start Bot
- **Windows**: Double-click `start.bat`
- **Linux/Mac**: Run `./start.sh`

## File Description

- `src/`: Source code directory
- `requirements.txt`: Python dependencies
- `config_template.py`: Configuration template
- `start.bat` / `start.sh`: Startup scripts

## Configuration

### Required Configuration
- `WEBSOCKET_URI`: WebSocket address of QQ bot platform
- `DEEPSEEK_API_KEY`: DeepSeek API key

### Optional Configuration
- `MASTER_USER_ID`: Master account ID (for permission control)
- `DEFAULT_BOT_CARD`: Default bot card
- `DEFAULT_PERSONA`: Default AI persona

## Troubleshooting

### Common Issues
1. **Program won't start**: Check Python version and dependency installation
2. **Database error**: Delete `src/qqbot_sessions.db` to let the program recreate it
3. **Permission issues**: Ensure the program has read/write permissions

### Log Viewing
The program will output detailed logs when running, please troubleshoot based on log information.
'''
        
        with open(self.temp_dir / "README.md", 'w', encoding='utf-8') as f:
            f.write(readme_content)
        print("Created README file")
    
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
        print("- src/ - Source code directory")
        print("- docs/ - Documentation")
        print("- requirements.txt - Python dependencies")
        print("- config_template.py - Configuration template")
        print("- start.bat / start.sh - Startup scripts")
        print("- README.md - Usage instructions")
        
        print("\nUsage steps:")
        print("1. Extract package to target directory")
        print("2. Install dependencies: pip install -r requirements.txt")
        print("3. Configure: copy config_template.py to src/config.py and modify")
        print("4. Start program: run start.bat or start.sh")
    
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