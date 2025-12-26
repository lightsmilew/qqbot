#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Gift管理Web服务器
提供web界面管理礼包绑定、解绑、生成序列号等功能
"""
import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from flask import Flask, render_template, request, jsonify, session, redirect, url_for
from functools import wraps
import time
import re
import requests
import hashlib
from datetime import datetime, timedelta
from data.database import DatabaseManager
from logger_config import get_logger
from config import WEB_PORT, WEB_HOST
import http_api
from email_service import generate_verification_code, send_verification_email

# 获取日志记录器
logger = get_logger('web_server')

try:
    from flask_cors import CORS
    cors_enabled = True
except ImportError:
    cors_enabled = False
    logger.warning("flask-cors未安装，CORS功能将被禁用")

# 获取模板文件夹路径（相对于当前文件所在目录）
current_dir = os.path.dirname(os.path.abspath(__file__))
template_folder = os.path.join(current_dir, 'templates')

app = Flask(__name__, template_folder=template_folder)
app.secret_key = 'gift_management_secret_key_change_in_production'  # 在生产环境中应该使用更安全的密钥
if cors_enabled:
    CORS(app)

# 创建数据库实例
db = DatabaseManager()

def hash_password(password: str) -> str:
    """对密码进行哈希"""
    return hashlib.sha256(password.encode('utf-8')).hexdigest()

def verify_password(password: str, password_hash: str) -> bool:
    """验证密码"""
    return hash_password(password) == password_hash

def require_login(f):
    """装饰器：要求用户登录"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({'success': False, 'message': '请先登录'}), 401
        return f(*args, **kwargs)
    return decorated_function

def get_current_user_id():
    """获取当前登录的用户ID"""
    return session.get('user_id')

@app.route('/')
def index():
    """首页 - 登录页面"""
    # 如果已登录，重定向到gift管理页面
    if 'user_id' in session:
        return redirect(url_for('gift_page'))
    return render_template('login.html')

@app.route('/gift')
def gift_page():
    """礼包管理页面"""
    # 检查是否已登录
    if 'user_id' not in session:
        return redirect(url_for('index'))
    return render_template('gift.html')

@app.route('/register')
def register_page():
    """注册页面"""
    return render_template('register.html')

@app.route('/forgot-password')
def forgot_password_page():
    """找回密码页面"""
    return render_template('forgot_password.html')

# ==================== 登录/注册/找回密码API ====================

@app.route('/api/login', methods=['POST'])
def login():
    """登录"""
    data = request.get_json()
    user_id = data.get('user_id', '').strip()
    password = data.get('password', '').strip()
    
    if not user_id or not password:
        return jsonify({'success': False, 'message': '请输入QQ号和密码'}), 400
    
    try:
        user = db.get_web_user(str(user_id))
        if not user:
            return jsonify({'success': False, 'message': '用户不存在，请先注册'}), 401
        
        if not verify_password(password, user['password_hash']):
            return jsonify({'success': False, 'message': '密码错误'}), 401
        
        # 登录成功，设置session
        session['user_id'] = str(user_id)
        logger.info(f"用户登录成功: {user_id}")
        return jsonify({'success': True, 'message': '登录成功', 'user_id': str(user_id)})
    except Exception as e:
        logger.error(f"登录失败: {e}", exc_info=True)
        return jsonify({'success': False, 'message': f'登录失败: {str(e)}'}), 500

@app.route('/api/logout', methods=['POST'])
def logout():
    """登出"""
    user_id = session.pop('user_id', None)
    if user_id:
        logger.info(f"用户登出: {user_id}")
    return jsonify({'success': True, 'message': '已登出'})

@app.route('/api/send-verification-code', methods=['POST'])
def send_verification_code():
    """发送验证码"""
    data = request.get_json()
    user_id = data.get('user_id', '').strip()
    code_type = data.get('code_type', 'register')  # 'register' 或 'reset_password'
    
    if not user_id:
        return jsonify({'success': False, 'message': '请输入QQ号'}), 400
    
    # 注册时强制使用QQ号对应的QQ邮箱
    if code_type == 'register':
        email = f"{user_id}@qq.com"
    else:
        # 找回密码时，从数据库获取用户绑定的邮箱
        user = db.get_web_user(str(user_id))
        if not user:
            return jsonify({'success': False, 'message': '用户不存在'}), 400
        email = user['email']
        if not email:
            return jsonify({'success': False, 'message': '用户未绑定邮箱，无法找回密码'}), 400
    
    try:
        # 检查用户是否已存在（注册时）
        if code_type == 'register':
            existing_user = db.get_web_user(str(user_id))
            if existing_user:
                return jsonify({'success': False, 'message': '该QQ号已被注册'}), 400
        
        # 检查邮箱是否已被使用（注册时）
        if code_type == 'register':
            existing_email = db.get_web_user_by_email(email)
            if existing_email:
                return jsonify({'success': False, 'message': '该邮箱已被使用'}), 400
        
        # 生成验证码
        code = generate_verification_code()
        
        # 计算过期时间（10分钟后）
        expires_at = (datetime.now() + timedelta(minutes=10)).strftime('%Y-%m-%d %H:%M:%S')
        
        # 保存验证码
        db.save_verification_code(str(user_id), email, code, code_type, expires_at)
        
        # 发送邮件
        if send_verification_email(email, code, code_type):
            logger.info(f"验证码已发送: {user_id}, {email}, 类型: {code_type}")
            return jsonify({'success': True, 'message': '验证码已发送，请查收邮箱'})
        else:
            return jsonify({'success': False, 'message': '发送验证码失败，请稍后重试'}), 500
    except Exception as e:
        logger.error(f"发送验证码失败: {e}", exc_info=True)
        return jsonify({'success': False, 'message': f'发送验证码失败: {str(e)}'}), 500

@app.route('/api/register', methods=['POST'])
def register():
    """注册"""
    data = request.get_json()
    user_id = data.get('user_id', '').strip()
    password = data.get('password', '').strip()
    verification_code = data.get('verification_code', '').strip()
    
    if not user_id or not password or not verification_code:
        return jsonify({'success': False, 'message': '请填写完整信息'}), 400
    
    # 注册时强制使用QQ号对应的QQ邮箱
    email = f"{user_id}@qq.com"
    
    if len(password) < 6:
        return jsonify({'success': False, 'message': '密码长度至少6位'}), 400
    
    try:
        # 验证验证码
        if not db.verify_code(str(user_id), email, verification_code, 'register'):
            return jsonify({'success': False, 'message': '验证码错误或已过期'}), 400
        
        # 创建用户
        password_hash = hash_password(password)
        if db.create_web_user(str(user_id), password_hash, email):
            # 自动登录
            session['user_id'] = str(user_id)
            logger.info(f"用户注册成功: {user_id}")
            return jsonify({'success': True, 'message': '注册成功', 'user_id': str(user_id)})
        else:
            return jsonify({'success': False, 'message': '注册失败，用户可能已存在'}), 400
    except Exception as e:
        logger.error(f"注册失败: {e}", exc_info=True)
        return jsonify({'success': False, 'message': f'注册失败: {str(e)}'}), 500

@app.route('/api/reset-password', methods=['POST'])
def reset_password():
    """找回密码"""
    data = request.get_json()
    user_id = data.get('user_id', '').strip()
    verification_code = data.get('verification_code', '').strip()
    new_password = data.get('new_password', '').strip()
    
    if not user_id or not verification_code or not new_password:
        return jsonify({'success': False, 'message': '请填写完整信息'}), 400
    
    if len(new_password) < 6:
        return jsonify({'success': False, 'message': '密码长度至少6位'}), 400
    
    try:
        # 验证用户是否存在
        user = db.get_web_user(str(user_id))
        if not user:
            return jsonify({'success': False, 'message': '用户不存在'}), 400
        
        # 使用用户绑定的邮箱
        email = user['email']
        if not email:
            return jsonify({'success': False, 'message': '用户未绑定邮箱，无法找回密码'}), 400
        
        # 验证验证码
        if not db.verify_code(str(user_id), email, verification_code, 'reset_password'):
            return jsonify({'success': False, 'message': '验证码错误或已过期'}), 400
        
        # 更新密码
        password_hash = hash_password(new_password)
        if db.update_web_user_password(str(user_id), password_hash):
            logger.info(f"用户密码重置成功: {user_id}")
            return jsonify({'success': True, 'message': '密码重置成功，请重新登录'})
        else:
            return jsonify({'success': False, 'message': '密码重置失败'}), 500
    except Exception as e:
        logger.error(f"找回密码失败: {e}", exc_info=True)
        return jsonify({'success': False, 'message': f'找回密码失败: {str(e)}'}), 500

# ==================== Gift管理API ====================

@app.route('/api/gift/list', methods=['GET'])
@require_login
def gift_list():
    """获取当前用户的礼包绑定列表"""
    user_id = get_current_user_id()
    
    try:
        bindings = db.get_gift_bindings(str(user_id))
        return jsonify({
            'success': True,
            'data': bindings
        })
    except Exception as e:
        logger.error(f"获取礼包列表失败: {e}", exc_info=True)
        return jsonify({'success': False, 'message': f'获取列表失败: {str(e)}'}), 500

@app.route('/api/gift/bind', methods=['POST'])
@require_login
def gift_bind():
    """绑定礼包URL"""
    user_id = get_current_user_id()
    data = request.get_json()
    url = data.get('url', '').strip()
    note = data.get('note', '').strip()
    
    if not url:
        return jsonify({'success': False, 'message': 'URL不能为空'}), 400
    
    try:
        # 将 index URL 转换为 gift URL
        if '/meishi/index' in url:
            gift_url = url.replace('/meishi/index', '/meishi/gift')
        elif '/meishi/gift' in url:
            gift_url = url
        else:
            if 'meishi/index' in url:
                gift_url = url.replace('meishi/index', 'meishi/gift')
            else:
                return jsonify({'success': False, 'message': 'URL格式不正确，请输入有效的礼包URL（包含 /meishi/index 或 /meishi/gift）'}), 400
        
        success = db.add_gift_binding(str(user_id), gift_url, note)
        if success:
            logger.info(f"绑定URL: 用户{user_id} 备注:{note} URL:{gift_url}")
            return jsonify({'success': True, 'message': '绑定成功', 'gift_url': gift_url})
        else:
            return jsonify({'success': False, 'message': 'URL已存在或绑定失败'}), 400
    except Exception as e:
        logger.error(f"绑定URL失败: {e}", exc_info=True)
        return jsonify({'success': False, 'message': f'绑定失败: {str(e)}'}), 500

@app.route('/api/gift/unbind', methods=['POST'])
@require_login
def gift_unbind():
    """解绑礼包URL"""
    user_id = get_current_user_id()
    data = request.get_json()
    identifier = data.get('identifier', '').strip()
    
    if not identifier:
        return jsonify({'success': False, 'message': '标识符不能为空'}), 400
    
    try:
        identifier_str = str(identifier).strip()
        if identifier_str.lower() == 'all':
            success = db.remove_gift_binding(str(user_id))
            if success:
                logger.info(f"解绑所有URL: 用户{user_id}")
                return jsonify({'success': True, 'message': '已解绑所有URL', 'count': 1})
            else:
                return jsonify({'success': False, 'message': '没有找到要解绑的URL'}), 400
        elif '-' in identifier_str and identifier_str.count('-') == 1:
            try:
                start_str, end_str = identifier_str.split('-')
                start_id = int(start_str.strip())
                end_id = int(end_str.strip())
                
                if start_id < 1 or end_id < 1:
                    return jsonify({'success': False, 'message': '编号必须大于0'}), 400
                
                if start_id > end_id:
                    return jsonify({'success': False, 'message': '起始编号不能大于结束编号'}), 400
                
                count = db.remove_gift_bindings_by_range(str(user_id), start_id, end_id)
                if count > 0:
                    logger.info(f"批量解绑: 用户{user_id} 编号{start_id}-{end_id} 共{count}个")
                    return jsonify({'success': True, 'message': f'已批量解绑编号 {start_id}-{end_id}，共 {count} 个URL', 'count': count})
                else:
                    return jsonify({'success': False, 'message': f'没有找到编号 {start_id}-{end_id} 范围内的URL'}), 400
            except ValueError:
                return jsonify({'success': False, 'message': '编号格式错误，请使用：起始编号-结束编号（如：1-5）'}), 400
        elif identifier_str.isdigit():
            binding_id = int(identifier_str)
            success = db.remove_gift_binding(str(user_id), binding_id=binding_id)
            if success:
                logger.info(f"解绑: 用户{user_id} 编号{binding_id}")
                return jsonify({'success': True, 'message': f'已解绑编号 {binding_id} 的URL'})
            else:
                return jsonify({'success': False, 'message': f'没有找到编号 {binding_id} 的URL'}), 400
        else:
            success = db.remove_gift_binding(str(user_id), gift_url=identifier_str)
            if success:
                logger.info(f"解绑: 用户{user_id} URL:{identifier_str}")
                return jsonify({'success': True, 'message': f'已解绑URL: {identifier_str}'})
            else:
                return jsonify({'success': False, 'message': '没有找到要解绑的URL'}), 400
    except Exception as e:
        logger.error(f"解绑URL失败: {e}", exc_info=True)
        return jsonify({'success': False, 'message': f'解绑失败: {str(e)}'}), 500

@app.route('/api/gift/generate', methods=['POST'])
@require_login
def gift_generate():
    """生成礼包序列号（所有用户都可以使用）"""
    user_id = get_current_user_id()
    data = request.get_json()
    count = data.get('count', 1)
    
    try:
        count = int(count)
        if count <= 0 or count > 100:
            return jsonify({'success': False, 'message': '生成数量必须在1-100之间'}), 400
    except (ValueError, TypeError):
        return jsonify({'success': False, 'message': '数量必须是有效的整数'}), 400
    
    try:
        index_base_url = "http://meishi.wechat.123u.com/meishi/index"
        gift_base_url = "http://meishi.wechat.123u.com/meishi/gift"
        generated_data = []
        bind_success_count = 0
        bind_failed_count = 0
        
        for i in range(count):
            timestamp = int(time.time() * 1000)
            openid = f"{timestamp}{i}"
            
            index_url = f"{index_base_url}?openid={openid}"
            gift_url = f"{gift_base_url}?openid={openid}"
            
            sequence_code = None
            try:
                response = requests.get(index_url, timeout=10)
                if response.status_code == 200:
                    html_content = response.text
                    match = re.search(r'<span[^>]*style="color:\s*red[^"]*"[^>]*>([A-Z0-9]{8,})</span>', html_content)
                    if match:
                        sequence_code = match.group(1).strip()
                    else:
                        match = re.search(r'<span[^>]*>([A-Z0-9]{8,})</span>', html_content)
                        if match:
                            sequence_code = match.group(1).strip()
            except Exception as e:
                logger.warning(f"访问URL失败或解析失败: {index_url}, 错误: {e}")
            
            binding_id = None
            if sequence_code:
                note = f"自动生成_{i+1}"
                bind_success = db.add_gift_binding(str(user_id), gift_url, note)
                if bind_success:
                    bind_success_count += 1
                    bindings = db.get_gift_bindings(str(user_id))
                    for binding in bindings:
                        if binding['gift_url'] == gift_url:
                            binding_id = binding['id']
                            break
                else:
                    bind_failed_count += 1
            
            generated_data.append({
                'gift_url': gift_url,
                'sequence_code': sequence_code,
                'binding_id': binding_id
            })
            time.sleep(0.1)
        
        success_count = sum(1 for item in generated_data if item['sequence_code'])
        
        logger.info(f"生成礼包URL: 用户{user_id} 生成{count} 解析{success_count} 绑定{bind_success_count}")
        
        return jsonify({
            'success': True,
            'message': f'已生成 {count} 个礼包URL，成功解析 {success_count} 个，成功绑定 {bind_success_count} 个',
            'data': generated_data,
            'success_count': success_count,
            'bind_success_count': bind_success_count
        })
    except Exception as e:
        logger.error(f"生成礼包URL失败: {e}", exc_info=True)
        return jsonify({'success': False, 'message': f'生成失败: {str(e)}'}), 500


@app.route('/api/gift/help', methods=['GET'])
@require_login
def gift_help():
    """获取礼包帮助内容"""
    try:
        help_text = """📖 礼包绑定方式：

方式一：未绑定微信
先生成序列号
然后在游戏中：进入游戏->美食活动->奖品兑换->礼品卡兑换->输入序列号

⚠️ 重要提醒：第二天凌晨两点之前序列号未绑定会自动失效，请不要再使用已失效的序列号

方式二：已绑定微信
按照图片中的步骤操作获取URL
然后绑定URL

💡 使用提示：
1. 在Web端可以通过"生成序列号"页面批量生成
2. 在Web端可以通过"我的礼包列表"查看和管理已绑定的URL"""
        
        # 检查帮助图片是否存在
        images_dir = os.path.join(current_dir, 'images')
        image_path = os.path.join(images_dir, 'GiftHelp.png')
        has_image = os.path.exists(image_path)
        
        return jsonify({
            'success': True,
            'data': {
                'text': help_text,
                'has_image': has_image,
                'image_url': '/api/gift/help/image' if has_image else None
            }
        })
    except Exception as e:
        logger.error(f"获取帮助内容失败: {e}", exc_info=True)
        return jsonify({'success': False, 'message': f'获取帮助内容失败: {str(e)}'}), 500

@app.route('/api/gift/help/image', methods=['GET'])
@require_login
def gift_help_image():
    """获取礼包帮助图片"""
    try:
        from flask import send_file
        images_dir = os.path.join(current_dir, 'images')
        image_path = os.path.join(images_dir, 'GiftHelp.png')
        
        if not os.path.exists(image_path):
            return jsonify({'success': False, 'message': '帮助图片不存在'}), 404
        
        return send_file(image_path, mimetype='image/png')
    except Exception as e:
        logger.error(f"获取帮助图片失败: {e}", exc_info=True)
        return jsonify({'success': False, 'message': f'获取帮助图片失败: {str(e)}'}), 500

def run_web_server():
    """运行Web服务器（用于在单独线程中启动）"""
    logger.info(f"🌐 启动Gift管理Web服务器: http://{WEB_HOST}:{WEB_PORT}")
    app.run(host=WEB_HOST, port=WEB_PORT, debug=False)

if __name__ == '__main__':
    run_web_server()
