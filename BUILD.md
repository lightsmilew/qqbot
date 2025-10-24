# QQ机器人打包说明

## 🚀 快速打包

### Windows用户
```bash
# 方法1: 使用批处理脚本（推荐）
build.bat

# 方法2: 手动执行
python build.py
```

### Linux/Mac用户
```bash
# 方法1: 使用shell脚本（推荐）
chmod +x build.sh
./build.sh

# 方法2: 手动执行
python3 build.py
```

## 📋 打包前准备

### 1. 安装Python
- Python 3.7 或更高版本
- 确保Python已添加到PATH环境变量

### 2. 检查项目结构
确保项目目录包含以下文件：
```
QQBot/
├── src/
│   ├── main.py
│   ├── web_socket_api.py
│   ├── deepseek_api.py
│   ├── session_manager.py
│   ├── data/
│   │   ├── database.py
│   │   └── db_maintenance.py
│   ├── content_filter.py
│   ├── http_api.py
│   ├── tools.py
│   ├── trigger_config.py
│   └── config.py
├── build.py
├── build.bat
├── build.sh
└── requirements.txt
```

## 🔨 打包过程

### 自动打包（推荐）
使用提供的脚本会自动完成以下步骤：
1. 检查Python环境
2. 清理旧的打包文件
3. 复制源代码文件
4. 创建启动脚本
5. 创建配置模板
6. 创建README文件
7. 打包成ZIP文件

### 手动打包
如果自动打包失败，可以手动执行：

```bash
# 1. 清理目录
rm -rf dist/ temp_package/

# 2. 创建目录
mkdir -p dist temp_package

# 3. 复制文件
cp -r src temp_package/
cp requirements.txt temp_package/

# 4. 创建压缩包
cd temp_package
zip -r ../dist/QQBot.zip .
cd ..
```

## 📦 打包输出

打包完成后，`dist/` 目录将包含：

```
dist/
└── QQBot_YYYYMMDD_HHMMSS.zip  # 压缩包文件
```

压缩包内容：
```
QQBot/
├── src/                # 源代码目录
├── requirements.txt    # Python依赖项
├── config_template.py  # 配置模板
├── start.bat          # Windows启动脚本
├── start.sh           # Linux/Mac启动脚本
└── README.md          # 使用说明
```

## ⚙️ 部署使用

### 1. 解压文件
将压缩包解压到目标目录

### 2. 安装依赖项
```bash
pip install -r requirements.txt
```

### 3. 配置设置
```bash
# 复制配置模板
cp config_template.py src/config.py

# 编辑配置文件
# 修改以下配置项：
# - WEBSOCKET_URI: WebSocket连接地址
# - DEEPSEEK_API_KEY: DeepSeek API密钥
# - MASTER_USER_ID: 主人账号ID
```

### 4. 启动运行
```bash
# Windows
start.bat

# Linux/Mac
./start.sh
```

## 🛠️ 故障排除

### 常见问题

#### 1. Python环境问题
```bash
# 检查Python版本
python --version
python3 --version

# 检查pip
pip --version
pip3 --version
```

#### 2. 依赖项安装失败
```bash
# 升级pip
pip install --upgrade pip

# 使用国内镜像源
pip install -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt
```

#### 3. 程序无法运行
- 检查Python版本是否为3.7+
- 确保已安装所有依赖项
- 检查配置文件是否正确
- 查看错误日志输出

#### 4. 权限问题
```bash
# Linux/Mac设置执行权限
chmod +x start.sh

# 检查文件权限
ls -la start.sh
```

### 调试方法

#### 1. 查看详细日志
```bash
# 直接运行Python脚本
python src/main.py

# 查看错误信息
python -c "import sys; print(sys.path)"
```

#### 2. 检查依赖项
```bash
# 检查已安装的包
pip list

# 检查特定包
pip show websockets openai requests
```

#### 3. 测试配置
```bash
# 测试配置文件
python -c "import src.config; print('配置加载成功')"
```

## 📈 优化建议

### 1. 减小压缩包大小
- 删除不必要的文件
- 使用更高效的压缩算法
- 排除临时文件和缓存

### 2. 提高部署效率
- 预安装常用依赖项
- 提供自动化部署脚本
- 使用虚拟环境隔离

### 3. 增强用户体验
- 提供详细的安装说明
- 添加自动配置检测
- 提供一键启动脚本

---

**注意**: 打包过程通常很快，如果遇到问题，请查看错误日志并参考故障排除部分。
