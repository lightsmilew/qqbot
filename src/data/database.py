import sqlite3
import json
from datetime import datetime
from typing import List, Dict, Optional, Tuple
from logger_config import get_logger

# 获取日志记录器
logger = get_logger('database')

def get_current_timestamp():
    """获取当前时间戳"""
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')

class DatabaseManager:
    def __init__(self, db_path: str = "qqbot_sessions.db"):
        self.db_path = db_path
        self._initialized = False
        self.init_database()
    
    def get_connection(self):
        """获取数据库连接"""
        conn = sqlite3.connect(self.db_path)
        return conn
    
    def init_database(self):
        """初始化数据库，创建必要的表"""
        if self._initialized:
            return
        
        conn = self.get_connection()
        cursor = conn.cursor()
        
        # 创建用户表（移除 group_name，支持同一 user 在多个群记录）
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT,
                nickname TEXT,
                card TEXT,
                group_id TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, group_id)
            )
        ''')
        
        # 创建会话表（移除 context 字段）
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                user_id TEXT,
                group_id TEXT,
                session_type TEXT CHECK(session_type IN ('private', 'group')),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                is_active BOOLEAN DEFAULT 1,
                is_group_conversation BOOLEAN DEFAULT 0,  -- 是否为群聊统一会话
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            )
        ''')
        
        # 创建消息表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS messages (
                message_id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT,
                user_id TEXT,
                role TEXT CHECK(role IN ('user', 'assistant', 'system')),
                content TEXT,
                message_type TEXT DEFAULT 'text',
                image_urls TEXT,  -- 存储图片URL的JSON数组
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (session_id) REFERENCES sessions (session_id),
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            )
        ''')
        
        # 创建黑名单表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS blacklist (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT,
                group_id TEXT,
                reason TEXT,
                added_by TEXT,
                blacklist_type TEXT CHECK(blacklist_type IN ('function', 'account')) DEFAULT 'function',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                is_active BOOLEAN DEFAULT 1
            )
        ''')
        
        # 添加 blacklist_type 字段（如果不存在）
        try:
            cursor.execute('ALTER TABLE blacklist ADD COLUMN blacklist_type TEXT CHECK(blacklist_type IN ("function", "account")) DEFAULT "function"')
            conn.commit()
        except sqlite3.OperationalError:
            # 字段已存在，忽略错误
            pass
        
        # 为现有记录设置默认类型（如果没有类型，默认为功能黑名单）
        cursor.execute('''
            UPDATE blacklist 
            SET blacklist_type = 'function' 
            WHERE blacklist_type IS NULL
        ''')
        conn.commit()
        
        # 创建违禁词表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS banned_words (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                word TEXT UNIQUE,
                word_type TEXT CHECK(word_type IN ('exact', 'contains', 'regex')),
                severity TEXT CHECK(severity IN ('warning', 'block', 'mute')),
                added_by TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                is_active BOOLEAN DEFAULT 1
            )
        ''')
        
        # 创建违禁图片表（移除 image_hash 字段）
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS banned_images (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                image_file TEXT UNIQUE,
                violation_reason TEXT,
                severity TEXT CHECK(severity IN ('warning', 'block', 'mute')),
                added_by TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                is_active BOOLEAN DEFAULT 1
            )
        ''')
        
        # 创建管理员群聊表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS admin_groups (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id TEXT UNIQUE,
                group_name TEXT,
                added_by TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                is_active BOOLEAN DEFAULT 1
            )
        ''')
        
        # 创建违规记录表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS violations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT,
                group_id TEXT,
                violation_type TEXT CHECK(violation_type IN ('blacklist', 'banned_word', 'banned_image', 'recall')),
                content TEXT,
                matched_word TEXT,
                severity TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # 创建消息缓存表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS message_cache (
                message_id TEXT PRIMARY KEY,
                user_id TEXT,
                group_id TEXT,
                content TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # 创建图片缓存表：存储图片的base64，用于还原（按文件名唯一）
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS image_cache (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                file_name TEXT,
                image_base64 TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(file_name)
            )
        ''')
        
        # 创建权限管理表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS admin_users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT UNIQUE,
                user_level TEXT CHECK(user_level IN ('master', 'admin')),
                added_by TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                is_active BOOLEAN DEFAULT 1
            )
        ''')
        
        # 创建礼包绑定表（一个用户可以有多个URL，每个URL包含完整的请求地址和参数）
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS gift_bindings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT,
                gift_url TEXT,
                note TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                is_active BOOLEAN DEFAULT 1,
                UNIQUE(user_id, gift_url)
            )
        ''')
        
        # 创建Web用户登录表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS web_users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT UNIQUE,
                password_hash TEXT,
                email TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                is_active BOOLEAN DEFAULT 1
            )
        ''')
        
        # 创建验证码表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS verification_codes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT,
                email TEXT,
                code TEXT,
                code_type TEXT CHECK(code_type IN ('register', 'reset_password')),
                expires_at TIMESTAMP,
                is_used BOOLEAN DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # 创建索引
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_sessions_user_id ON sessions(user_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_sessions_group_id ON sessions(group_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_messages_session_id ON messages(session_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_messages_created_at ON messages(created_at)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_blacklist_user_id ON blacklist(user_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_blacklist_group_id ON blacklist(group_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_banned_words_word ON banned_words(word)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_banned_images_file ON banned_images(image_file)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_admin_groups_group_id ON admin_groups(group_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_violations_user_id ON violations(user_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_admin_users_user_id ON admin_users(user_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_gift_bindings_user_id ON gift_bindings(user_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_web_users_user_id ON web_users(user_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_verification_codes_user_id ON verification_codes(user_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_verification_codes_code ON verification_codes(code)')
        
        conn.commit()
        conn.close()
        
        # 初始化违禁图片数据库
        self.initialize_banned_images()
        
        # 初始化违禁词数据库
        self.initialize_banned_words()
        
        # 初始化管理员群聊数据库
        self.initialize_admin_groups()
        
        # 初始化权限管理数据库
        self.initialize_admin_users()
        
        # 标记为已初始化
        self._initialized = True
    
    def initialize_banned_images(self):
        """初始化违禁图片数据库，添加默认的违禁图片"""
        
        # 默认的违禁图片
        default_banned_images = [
            {
                'image_file': 'E675D11597050BAD002636525783163C.jpg',
                'violation_reason': 'NSFW内容 - 成人内容',
                'severity': 'block',
                'added_by': 'system'
            },
            {
                'image_file': 'E1296065A641E6263EEDA93F96722977.jpg',
                'violation_reason': 'NSFW内容 - 成人内容',
                'severity': 'block',
                'added_by': 'system'
            }
        ]
        
        # 添加违禁图片到数据库
        for img in default_banned_images:
            try:
                # 检查是否已存在
                if not self.is_banned_image(img['image_file']):
                    self.add_banned_image(
                        image_file=img['image_file'],
                        violation_reason=img['violation_reason'],
                        severity=img['severity'],
                        added_by=img['added_by']
                    )
            except Exception as e:
                logger.error(f"❌ 添加失败 {img['image_file']}: {e}", exc_info=True)
        
        # 返回数据库中的总数据行数
        total_count = len(self.get_all_banned_images())
        return total_count
    
    def initialize_banned_words(self):
        """初始化违禁词数据库，添加默认的违禁词"""
        
        # 默认的违禁词（设置为空）
        default_banned_words = []
        
        # 添加违禁词到数据库
        for word_info in default_banned_words:
            try:
                # 检查是否已存在
                existing_words = self.get_banned_words()
                word_exists = any(w['word'] == word_info['word'] and w['word_type'] == word_info['word_type'] 
                                 for w in existing_words)
                
                if not word_exists:
                    self.add_banned_word(
                        word=word_info['word'],
                        word_type=word_info['word_type'],
                        severity=word_info['severity'],
                        added_by=word_info['added_by']
                    )
                    logger.info(f"✅ 已添加默认违禁词: {word_info['word']} ({word_info['word_type']}, {word_info['severity']})")
            except Exception as e:
                logger.error(f"❌ 添加默认违禁词失败 {word_info['word']}: {e}", exc_info=True)
        
        # 返回数据库中的总违禁词数量
        total_count = len(self.get_banned_words())
        return total_count
    
    def initialize_admin_groups(self):
        """初始化管理员群聊数据库，添加默认的管理员群聊"""
        
        # 尝试从配置文件导入默认管理员群聊
        try:
            from config import DEFAULT_ADMIN_GROUPS
            default_admin_groups = [
                {
                    'group_id': group['group_id'],
                    'group_name': group['group_name'],
                    'added_by': 'system'
                }
                for group in DEFAULT_ADMIN_GROUPS
            ]
        except ImportError:
            # 如果配置文件不存在，使用硬编码的默认值
            default_admin_groups = [
                {
                    'group_id': '701192278',
                    'group_name': '默认管理员群聊',
                    'added_by': 'system'
                },
                {
                    'group_id': '334600759',
                    'group_name': '默认管理员群聊',
                    'added_by': 'system'
                }
            ]
        
        # 添加管理员群聊到数据库
        for group in default_admin_groups:
            try:
                # 检查是否已存在
                if not self.is_admin_group(group['group_id']):
                    self.add_admin_group(
                        group_id=group['group_id'],
                        group_name=group['group_name'],
                        added_by=group['added_by']
                    )
            except Exception as e:
                logger.error(f"❌ 添加管理员群聊失败 {group['group_id']}: {e}", exc_info=True)
        
        # 返回数据库中的总数据行数
        total_count = len(self.get_all_admin_groups())
        return total_count
    
    def initialize_admin_users(self):
        """初始化权限管理数据库，添加主人账号"""
        try:
            from config import MASTER_USER_ID
            master_id = MASTER_USER_ID
        except ImportError:
            master_id = "1529182157"
        
        # 检查主人是否已存在
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT id FROM admin_users 
                WHERE user_id = ? AND user_level = 'master' AND is_active = 1
            ''', (master_id,))
            
            if not cursor.fetchone():
                # 添加主人账号
                cursor.execute('''
                    INSERT INTO admin_users (user_id, user_level, added_by, created_at, is_active)
                    VALUES (?, ?, ?, ?, 1)
                ''', (master_id, 'master', 'system', get_current_timestamp()))
                conn.commit()
                logger.info(f"✅ 已初始化主人账号: {master_id}")
    def add_admin_group(self, group_id: str, group_name: str = None, added_by: str = "system"):
        """添加管理员群聊"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO admin_groups (group_id, group_name, added_by)
                VALUES (?, ?, ?)
            ''', (group_id, group_name, added_by))
            conn.commit()
    
    def remove_admin_group(self, group_id: str):
        """移除管理员群聊"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                UPDATE admin_groups SET is_active = 0 
                WHERE group_id = ?
            ''', (group_id,))
            conn.commit()
    
    def is_admin_group(self, group_id: str) -> bool:
        """检查群聊是否为管理员群聊"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT id FROM admin_groups 
                WHERE group_id = ? AND is_active = 1
            ''', (group_id,))
            return cursor.fetchone() is not None
    
    def get_admin_group_info(self, group_id: str) -> Optional[Dict]:
        """获取管理员群聊信息"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT group_id, group_name, added_by, created_at
                FROM admin_groups 
                WHERE group_id = ? AND is_active = 1
            ''', (group_id,))
            result = cursor.fetchone()
            if result:
                return {
                    'group_id': result[0],
                    'group_name': result[1],
                    'added_by': result[2],
                    'created_at': result[3]
                }
            return None
    
    def get_all_admin_groups(self) -> List[Dict]:
        """获取所有管理员群聊"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT group_id, group_name, added_by, created_at
                FROM admin_groups 
                WHERE is_active = 1
                ORDER BY created_at DESC
            ''')
            results = cursor.fetchall()
            return [
                {
                    'group_id': row[0],
                    'group_name': row[1],
                    'added_by': row[2],
                    'created_at': row[3]
                }
                for row in results
            ]
    
    def upsert_user(self, user_id: str, nickname: str = None, card: str = None, 
                   group_id: str = None):
        """插入或更新用户信息"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO users 
                (user_id, nickname, card, group_id, updated_at)
                VALUES (?, ?, ?, ?, ?)
            ''', (user_id, nickname, card, group_id, get_current_timestamp()))
            conn.commit()
    
    def create_session(self, user_id: str, group_id: str = None, 
                      session_type: str = 'private') -> str:
        """创建新会话"""
        import uuid
        session_id = str(uuid.uuid4())
        
        with self.get_connection() as conn:
            cursor = conn.cursor()
            
            # 将同一用户的其他会话设为非活跃
            cursor.execute('''
                UPDATE sessions SET is_active = 0, updated_at = ?
                WHERE user_id = ? AND group_id = ?
            ''', (get_current_timestamp(), user_id, group_id or ''))
            
            # 创建新会话
            current_time = get_current_timestamp()
            cursor.execute('''
                INSERT INTO sessions 
                (session_id, user_id, group_id, session_type, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (session_id, user_id, group_id, session_type, current_time, current_time))
            conn.commit()
        
        return session_id
    
    def get_or_create_group_conversation(self, group_id: str) -> str:
        """获取或创建群聊统一会话"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            
            # 查找群聊统一会话
            cursor.execute('''
                SELECT session_id FROM sessions 
                WHERE group_id = ? AND is_group_conversation = 1 AND is_active = 1
                ORDER BY updated_at DESC LIMIT 1
            ''', (group_id,))
            result = cursor.fetchone()
            
            if result:
                return result[0]
            
            # 创建新的群聊统一会话
            import uuid
            session_id = str(uuid.uuid4())
            current_time = get_current_timestamp()
            cursor.execute('''
                INSERT INTO sessions 
                (session_id, user_id, group_id, session_type, is_group_conversation, created_at, updated_at)
                VALUES (?, ?, ?, 'group', 1, ?, ?)
            ''', (session_id, 'group', group_id, current_time, current_time))
            conn.commit()
            
            return session_id
    
    def get_active_session(self, user_id: str, group_id: str = None) -> Optional[str]:
        """获取用户的活跃会话ID"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            
            # 如果是群聊统一会话，查找群聊的会话
            if group_id:
                cursor.execute('''
                    SELECT session_id FROM sessions 
                    WHERE group_id = ? AND is_group_conversation = 1 AND is_active = 1
                    ORDER BY updated_at DESC LIMIT 1
                ''', (group_id,))
            else:
                # 普通私聊会话
                cursor.execute('''
                    SELECT session_id FROM sessions 
                    WHERE user_id = ? AND group_id IS NULL AND is_active = 1
                    ORDER BY updated_at DESC LIMIT 1
                ''', (user_id,))
            
            result = cursor.fetchone()
            return result[0] if result else None
    
    def add_message(self, session_id: str, user_id: str, role: str, content: str,
                   message_type: str = 'text', image_urls: List[str] = None):
        """添加消息到会话"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            current_time = get_current_timestamp()
            cursor.execute('''
                INSERT INTO messages 
                (session_id, user_id, role, content, message_type, image_urls, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (session_id, user_id, role, content, message_type, 
                  json.dumps(image_urls or []), current_time))
            
            # 更新会话的更新时间
            cursor.execute('''
                UPDATE sessions SET updated_at = ?
                WHERE session_id = ?
            ''', (current_time, session_id))
            conn.commit()
    
    def get_session_messages(self, session_id: str, limit: int = 20) -> List[Dict]:
        """获取会话消息历史"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT role, content, message_type, image_urls, created_at
                FROM messages 
                WHERE session_id = ?
                ORDER BY created_at DESC
                LIMIT ?
            ''', (session_id, limit))
            
            messages = []
            for row in cursor.fetchall():
                messages.append({
                    'role': row[0],
                    'content': row[1],
                    'message_type': row[2],
                    'image_urls': json.loads(row[3]) if row[3] else [],
                    'created_at': row[4]
                })
            
            return list(reversed(messages))  # 按时间正序返回
    
    def get_group_conversation_messages(self, group_id: str, limit: int = 30) -> List[Dict]:
        """获取群聊统一会话的所有消息，包含用户信息"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT m.role, m.content, m.message_type, m.image_urls, m.created_at,
                       m.user_id, u.nickname, u.card
                FROM messages m
                LEFT JOIN users u ON m.user_id = u.user_id
                WHERE m.session_id IN (
                    SELECT session_id FROM sessions 
                    WHERE group_id = ? AND is_group_conversation = 1 AND is_active = 1
                )
                ORDER BY m.created_at DESC
                LIMIT ?
            ''', (group_id, limit))
            
            messages = []
            for row in cursor.fetchall():
                messages.append({
                    'role': row[0],
                    'content': row[1],
                    'message_type': row[2],
                    'image_urls': json.loads(row[3]) if row[3] else [],
                    'created_at': row[4],
                    'user_id': row[5],
                    'nickname': row[6],
                    'card': row[7]
                })
            
            return list(reversed(messages))  # 按时间正序返回
    
   
    
    def clear_session(self, session_id: str) -> bool:
        """清除指定会话及其消息（删除 messages 与 sessions 记录）"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('DELETE FROM messages WHERE session_id = ?', (session_id,))
                cursor.execute('DELETE FROM sessions WHERE session_id = ?', (session_id,))
                conn.commit()
            return True
        except Exception as e:
            logger.error(f"清除会话失败: {e}", exc_info=True)
            return False
    
    def get_user_sessions(self, user_id: str, limit: int = 10) -> List[Dict]:
        """获取用户的会话列表"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT s.session_id, s.group_id, s.session_type, s.created_at, s.updated_at,
                       COUNT(m.message_id) as message_count
                FROM sessions s
                LEFT JOIN messages m ON s.session_id = m.session_id
                WHERE s.user_id = ?
                GROUP BY s.session_id
                ORDER BY s.updated_at DESC
                LIMIT ?
            ''', (user_id, limit))
            
            sessions = []
            for row in cursor.fetchall():
                sessions.append({
                    'session_id': row[0],
                    'group_id': row[1],
                    'session_type': row[2],
                    'created_at': row[3],
                    'updated_at': row[4],
                    'message_count': row[5]
                })
            return sessions
    
    def cleanup_old_sessions(self, days: int = 30):
        """清理旧会话（超过指定天数的非活跃会话）"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                DELETE FROM sessions 
                WHERE updated_at < datetime('now', '-{} days') AND is_active = 0
            '''.format(days))
            conn.commit()
    
    # 黑名单管理方法
    def add_to_blacklist(self, user_id: str, group_id: str = None, reason: str = "", added_by: str = "", blacklist_type: str = "function"):
        """
        添加用户到黑名单
        - 如果 group_id 为 None，添加到全局黑名单
        - 如果 group_id 不为 None，添加到指定群聊的黑名单
        - blacklist_type: 'function' 功能黑名单（仅禁用功能）或 'account' 账号黑名单（拒绝加群和好友申请）
        """
        with self.get_connection() as conn:
            cursor = conn.cursor()
            # 先检查是否已存在该用户的黑名单记录（相同类型和群聊）
            cursor.execute('''
                SELECT id FROM blacklist 
                WHERE user_id = ? AND group_id = ? AND blacklist_type = ? AND is_active = 1
            ''', (user_id, group_id, blacklist_type))
            existing = cursor.fetchone()
            
            if existing:
                # 如果已存在，更新记录
                cursor.execute('''
                    UPDATE blacklist 
                    SET reason = ?, added_by = ?, created_at = ?
                    WHERE user_id = ? AND group_id = ? AND blacklist_type = ? AND is_active = 1
                ''', (reason, added_by, get_current_timestamp(), user_id, group_id, blacklist_type))
            else:
                # 如果不存在，插入新记录
                cursor.execute('''
                    INSERT INTO blacklist (user_id, group_id, reason, added_by, blacklist_type, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', (user_id, group_id, reason, added_by, blacklist_type, get_current_timestamp()))
            conn.commit()
    
    def remove_from_blacklist(self, user_id: str, group_id: str = None, blacklist_type: str = None):
        """
        从黑名单移除用户
        - 如果 group_id 为 None，从全局黑名单移除
        - 如果 group_id 不为 None，从指定群聊的黑名单移除
        - blacklist_type: 如果指定，只移除指定类型的黑名单；如果为 None，移除所有类型
        """
        with self.get_connection() as conn:
            cursor = conn.cursor()
            if blacklist_type:
                cursor.execute('''
                    UPDATE blacklist SET is_active = 0 
                    WHERE user_id = ? AND group_id = ? AND blacklist_type = ? AND is_active = 1
                ''', (user_id, group_id, blacklist_type))
            else:
                cursor.execute('''
                    UPDATE blacklist SET is_active = 0 
                    WHERE user_id = ? AND group_id = ? AND is_active = 1
                ''', (user_id, group_id))
            conn.commit()
    
    def is_blacklisted(self, user_id: str, group_id: str = None, blacklist_type: str = None) -> bool:
        """
        检查用户是否在黑名单中
        先检查全局黑名单（group_id 为 None），再检查群聊黑名单（如果提供了 group_id）
        
        Args:
            user_id: 用户ID
            group_id: 群聊ID（可选）
            blacklist_type: 黑名单类型（'function' 或 'account'），如果为 None 则检查所有类型
        
        Returns:
            bool: 如果用户在指定类型的黑名单中返回True
        """
        with self.get_connection() as conn:
            cursor = conn.cursor()
            # 构建查询条件
            if blacklist_type:
                type_condition = "AND blacklist_type = ?"
                params = [user_id, blacklist_type]
            else:
                type_condition = ""
                params = [user_id]
            
            # 先检查全局黑名单
            query = f'''
                SELECT COUNT(*) FROM blacklist 
                WHERE user_id = ? AND group_id IS NULL AND is_active = 1 {type_condition}
            '''
            cursor.execute(query, params)
            if cursor.fetchone()[0] > 0:
                return True
            
            # 如果提供了 group_id，再检查群聊黑名单
            if group_id:
                if blacklist_type:
                    query = f'''
                        SELECT COUNT(*) FROM blacklist 
                        WHERE user_id = ? AND group_id = ? AND is_active = 1 AND blacklist_type = ?
                    '''
                    params = [user_id, group_id, blacklist_type]
                else:
                    query = '''
                        SELECT COUNT(*) FROM blacklist 
                        WHERE user_id = ? AND group_id = ? AND is_active = 1
                    '''
                    params = [user_id, group_id]
                
                cursor.execute(query, params)
                if cursor.fetchone()[0] > 0:
                    return True
            
            return False
    
    def is_account_blacklisted(self, user_id: str, group_id: str = None) -> bool:
        """检查用户是否在账号黑名单中（用于拒绝加群和好友申请）"""
        return self.is_blacklisted(user_id, group_id, blacklist_type='account')
    
    def is_function_blacklisted(self, user_id: str, group_id: str = None) -> bool:
        """检查用户是否在功能黑名单中（用于禁用功能）"""
        return self.is_blacklisted(user_id, group_id, blacklist_type='function')
    
    def is_globally_blacklisted(self, user_id: str, blacklist_type: str = None) -> bool:
        """检查用户是否在全局黑名单中"""
        return self.is_blacklisted(user_id, None, blacklist_type)
    
    def is_group_blacklisted(self, user_id: str, group_id: str, blacklist_type: str = None) -> bool:
        """检查用户是否在指定群聊的黑名单中"""
        return self.is_blacklisted(user_id, group_id, blacklist_type)
    
    def get_blacklist(self, group_id: str = None, blacklist_type: str = None) -> List[Dict]:
        """
        获取黑名单列表
        - 如果 group_id 为 None，返回全局黑名单
        - 如果 group_id 不为 None，返回指定群聊的黑名单
        - blacklist_type: 如果指定，只返回指定类型的黑名单；如果为 None，返回所有类型
        """
        with self.get_connection() as conn:
            cursor = conn.cursor()
            if blacklist_type:
                type_condition = "AND blacklist_type = ?"
                if group_id is None:
                    cursor.execute(f'''
                        SELECT user_id, group_id, reason, added_by, blacklist_type, created_at
                        FROM blacklist 
                        WHERE group_id IS NULL AND is_active = 1 {type_condition}
                        ORDER BY created_at DESC
                    ''', (blacklist_type,))
                else:
                    cursor.execute(f'''
                        SELECT user_id, group_id, reason, added_by, blacklist_type, created_at
                        FROM blacklist 
                        WHERE group_id = ? AND is_active = 1 {type_condition}
                        ORDER BY created_at DESC
                    ''', (group_id, blacklist_type))
            else:
                if group_id is None:
                    cursor.execute('''
                        SELECT user_id, group_id, reason, added_by, blacklist_type, created_at
                        FROM blacklist 
                        WHERE group_id IS NULL AND is_active = 1
                        ORDER BY created_at DESC
                    ''')
                else:
                    cursor.execute('''
                        SELECT user_id, group_id, reason, added_by, blacklist_type, created_at
                        FROM blacklist 
                        WHERE group_id = ? AND is_active = 1
                        ORDER BY created_at DESC
                    ''', (group_id,))
            
            results = []
            for row in cursor.fetchall():
                results.append({
                    'user_id': row[0],
                    'group_id': row[1],
                    'reason': row[2],
                    'added_by': row[3],
                    'blacklist_type': row[4] if len(row) > 4 else 'function',
                    'created_at': row[5] if len(row) > 5 else row[4]
                })
            return results
    
    # 违禁词管理方法
    def add_banned_word(self, word: str, word_type: str = 'contains', 
                        severity: str = 'warning', added_by: str = ""):
        """添加违禁词"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO banned_words 
                (word, word_type, severity, added_by, created_at, is_active)
                VALUES (?, ?, ?, ?, ?, 1)
            ''', (word, word_type, severity, added_by, get_current_timestamp()))
            conn.commit()
    
    def remove_banned_word(self, word: str):
        """移除违禁词"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                UPDATE banned_words SET is_active = 0 WHERE word = ?
            ''', (word,))
            conn.commit()
    
    def get_banned_words(self) -> List[Dict]:
        """获取违禁词列表"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT word, word_type, severity, added_by, created_at
                FROM banned_words 
                WHERE is_active = 1
                ORDER BY created_at DESC
            ''')
            
            results = []
            for row in cursor.fetchall():
                results.append({
                    'word': row[0],
                    'word_type': row[1],
                    'severity': row[2],
                    'added_by': row[3],
                    'created_at': row[4]
                })
            return results
    
    def check_banned_words(self, content: str) -> List[Dict]:
        """检查内容是否包含违禁词"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT word, word_type, severity FROM banned_words 
                WHERE is_active = 1
            ''')
            
            matches = []
            for row in cursor.fetchall():
                word, word_type, severity = row
                
                if word_type == 'exact' and word.lower() == content.lower():
                    matches.append({'word': word, 'severity': severity})
                elif word_type == 'contains' and word.lower() in content.lower():
                    matches.append({'word': word, 'severity': severity})
                elif word_type == 'regex':
                    import re
                    if re.search(word, content, re.IGNORECASE):
                        matches.append({'word': word, 'severity': severity})
            
            return matches
    
    def add_banned_image(self, image_file: str, violation_reason: str, 
                        severity: str = "block", added_by: str = "system"):
        """添加违禁图片"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO banned_images (image_file, violation_reason, severity, added_by)
                VALUES (?, ?, ?, ?)
            ''', (image_file, violation_reason, severity, added_by))
            conn.commit()
    
    def is_banned_image(self, image_file: str) -> bool:
        """检查图片是否为违禁图片"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT id FROM banned_images 
                WHERE image_file = ? AND is_active = 1
            ''', (image_file,))
            return cursor.fetchone() is not None
    
    def get_banned_image_info(self, image_file: str) -> Optional[Dict]:
        """获取违禁图片信息"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT image_file, violation_reason, severity, added_by, created_at
                FROM banned_images 
                WHERE image_file = ? AND is_active = 1
            ''', (image_file,))
            result = cursor.fetchone()
            if result:
                return {
                    'image_file': result[0],
                    'violation_reason': result[1],
                    'severity': result[2],
                    'added_by': result[3],
                    'created_at': result[4]
                }
            return None
    
    def remove_banned_image(self, image_file: str):
        """移除违禁图片"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                UPDATE banned_images SET is_active = 0 
                WHERE image_file = ?
            ''', (image_file,))
            conn.commit()
    
    def get_all_banned_images(self) -> List[Dict]:
        """获取所有违禁图片"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT image_file, violation_reason, severity, added_by, created_at
                FROM banned_images 
                WHERE is_active = 1
                ORDER BY created_at DESC
            ''')
            results = cursor.fetchall()
            return [
                {
                    'image_file': row[0],
                    'violation_reason': row[1],
                    'severity': row[2],
                    'added_by': row[3],
                    'created_at': row[4]
                }
                for row in results
            ]
    
    def record_violation(self, user_id: str, group_id: str, violation_type: str, 
                        content: str, matched_word: str = "", severity: str = "warning"):
        """记录违规行为"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO violations 
                (user_id, group_id, violation_type, content, matched_word, severity, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (user_id, group_id, violation_type, content, matched_word, severity, get_current_timestamp()))
            conn.commit()
    
    def get_violations(self, user_id: str = None, group_id: str = None, limit: int = 50) -> List[Dict]:
        """获取违规记录"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            
            if user_id:
                cursor.execute('''
                    SELECT user_id, group_id, violation_type, content, matched_word, 
                           severity, created_at
                    FROM violations 
                    WHERE user_id = ?
                    ORDER BY created_at DESC
                    LIMIT ?
                ''', (user_id, limit))
            elif group_id:
                cursor.execute('''
                    SELECT user_id, group_id, violation_type, content, matched_word, 
                           severity, created_at
                    FROM violations 
                    WHERE group_id = ?
                    ORDER BY created_at DESC
                    LIMIT ?
                ''', (group_id, limit))
            else:
                cursor.execute('''
                    SELECT user_id, group_id, violation_type, content, matched_word, 
                           severity, created_at
                    FROM violations 
                    ORDER BY created_at DESC
                    LIMIT ?
                ''', (limit,))
            
            results = []
            for row in cursor.fetchall():
                results.append({
                    'user_id': row[0],
                    'group_id': row[1],
                    'violation_type': row[2],
                    'content': row[3],
                    'matched_word': row[4],
                    'severity': row[5],
                    'created_at': row[6]
                })
            return results
    
    def get_recall_by_message_id(self, message_id: str) -> Optional[Dict]:
        """通过消息ID查找撤回的消息内容"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT user_id, group_id, content, matched_word, created_at
                FROM violations 
                WHERE violation_type = 'recall' AND matched_word = ?
                ORDER BY created_at DESC
                LIMIT 1
            ''', (message_id,))
            row = cursor.fetchone()
            
            if row:
                return {
                    'user_id': row[0],
                    'group_id': row[1],
                    'content': row[2],
                    'message_id': row[3],
                    'created_at': row[4]
                }
            return None
    
    def get_all_recalls_by_user(self, user_id: str, group_id: str = None, limit: int = 50) -> List[Dict]:
        """获取用户的所有撤回记录"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            if group_id:
                cursor.execute('''
                    SELECT user_id, group_id, content, matched_word, created_at
                    FROM violations 
                    WHERE violation_type = 'recall' AND user_id = ? AND group_id = ?
                    ORDER BY created_at DESC
                    LIMIT ?
                ''', (user_id, group_id, limit))
            else:
                cursor.execute('''
                    SELECT user_id, group_id, content, matched_word, created_at
                    FROM violations 
                    WHERE violation_type = 'recall' AND user_id = ?
                    ORDER BY created_at DESC
                    LIMIT ?
                ''', (user_id, limit))
            
            results = []
            for row in cursor.fetchall():
                results.append({
                    'user_id': row[0],
                    'group_id': row[1],
                    'content': row[2],
                    'message_id': row[3],
                    'created_at': row[4]
                })
            return results
    
    def cache_message(self, message_id: str, user_id: str, group_id: str, content: str):
        """缓存消息内容"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO message_cache 
                (message_id, user_id, group_id, content, created_at)
                VALUES (?, ?, ?, ?, ?)
            ''', (message_id, user_id, group_id, content, get_current_timestamp()))
            conn.commit()

    def cache_image(self, file_name: str, image_base64: str):
        """缓存图片的base64内容，用于还原（按文件名唯一）"""
        if not file_name or not image_base64:
            return
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO image_cache
                (file_name, image_base64, created_at)
                VALUES (?, ?, ?)
            ''', (file_name or '', image_base64, get_current_timestamp()))
            conn.commit()
    
    # 权限管理方法
    def get_user_level(self, user_id: str) -> Optional[str]:
        """获取用户权限级别，返回 'master', 'admin', 或 None（普通用户）"""
        try:
            from config import MASTER_USER_ID
            if str(user_id) == str(MASTER_USER_ID):
                return 'master'
        except ImportError:
            if str(user_id) == "1529182157":
                return 'master'
        
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT user_level FROM admin_users 
                WHERE user_id = ? AND is_active = 1
            ''', (str(user_id),))
            result = cursor.fetchone()
            return result[0] if result else None
    
    def is_master(self, user_id: str) -> bool:
        """检查用户是否是主人"""
        return self.get_user_level(user_id) == 'master'
    
    def is_admin(self, user_id: str) -> bool:
        """检查用户是否是管理员（包括主人）"""
        level = self.get_user_level(user_id)
        return level in ['master', 'admin']
    
    def add_admin_user(self, user_id: str, user_level: str = 'admin', added_by: str = ""):
        """添加管理员用户"""
        if user_level not in ['master', 'admin']:
            raise ValueError("user_level must be 'master' or 'admin'")
        
        with self.get_connection() as conn:
            cursor = conn.cursor()
            # 如果已存在，更新；否则插入
            cursor.execute('''
                INSERT OR REPLACE INTO admin_users (user_id, user_level, added_by, created_at, is_active)
                VALUES (?, ?, ?, ?, 1)
            ''', (str(user_id), user_level, added_by, get_current_timestamp()))
            conn.commit()
    
    def remove_admin_user(self, user_id: str):
        """移除管理员用户（软删除）"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                UPDATE admin_users SET is_active = 0 
                WHERE user_id = ? AND user_level != 'master'
            ''', (str(user_id),))
            conn.commit()
    
    def get_all_admin_users(self) -> List[Dict]:
        """获取所有管理员用户列表"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT user_id, user_level, added_by, created_at
                FROM admin_users 
                WHERE is_active = 1
                ORDER BY 
                    CASE user_level 
                        WHEN 'master' THEN 1
                        WHEN 'admin' THEN 2
                    END,
                    created_at DESC
            ''')
            results = []
            for row in cursor.fetchall():
                results.append({
                    'user_id': row[0],
                    'user_level': row[1],
                    'added_by': row[2],
                    'created_at': row[3]
                })
            return results
    
    def get_cached_message(self, message_id: str) -> Optional[Dict]:
        """获取缓存的消息内容"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT message_id, user_id, group_id, content, created_at
                FROM message_cache 
                WHERE message_id = ?
            ''', (message_id,))
            row = cursor.fetchone()
            
            if row:
                return {
                    'message_id': row[0],
                    'user_id': row[1],
                    'group_id': row[2],
                    'content': row[3],
                    'created_at': row[4]
                }
            return None

    def get_cached_image_by_name(self, file_name: str) -> Optional[str]:
        """根据文件名获取图片base64"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    SELECT image_base64
                    FROM image_cache
                    WHERE file_name = ?
                    ORDER BY created_at DESC
                    LIMIT 1
                ''', (file_name,))
                row = cursor.fetchone()
                if row:
                    return row[0]
                return None
        except Exception as e:
            logger.error(f"获取图片缓存失败: {e}", exc_info=True)
            return None
    
    def delete_cached_message(self, message_id: str):
        """删除缓存的消息"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('DELETE FROM message_cache WHERE message_id = ?', (message_id,))
            conn.commit()

    def clear_cache_tables(self) -> tuple:
        """清空缓存消息表和图片表
        
        使用DROP TABLE + CREATE TABLE方式，避免DELETE操作占用大量空间
        
        Returns:
            tuple: (消息缓存删除数量, 图片缓存删除数量)
        """
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                # 获取删除前的数量
                cursor.execute('SELECT COUNT(*) FROM message_cache')
                message_count = cursor.fetchone()[0]
                cursor.execute('SELECT COUNT(*) FROM image_cache')
                image_count = cursor.fetchone()[0]
                
                # 使用DROP TABLE + CREATE TABLE方式，避免DELETE操作占用大量空间
                # 删除并重建消息缓存表
                cursor.execute('DROP TABLE IF EXISTS message_cache')
                cursor.execute('''
                    CREATE TABLE message_cache (
                        message_id TEXT PRIMARY KEY,
                        user_id TEXT,
                        group_id TEXT,
                        content TEXT,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                ''')
                
                # 删除并重建图片缓存表
                cursor.execute('DROP TABLE IF EXISTS image_cache')
                cursor.execute('''
                    CREATE TABLE image_cache (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        file_name TEXT,
                        image_base64 TEXT,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE(file_name)
                    )
                ''')
                
                conn.commit()
                
                return (message_count, image_count)
        except Exception as e:
            logger.error(f"清空缓存表失败: {e}", exc_info=True)
            return (0, 0)

    def clear_group_conversation_history(self, group_id: str) -> bool:
        """清除指定群聊的统一会话历史（删除 messages 表中对应记录）。"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    DELETE FROM messages 
                    WHERE session_id IN (
                        SELECT session_id FROM sessions 
                        WHERE group_id = ? AND is_group_conversation = 1
                    )
                ''', (group_id,))
                conn.commit()
            return True
        except Exception as e:
            logger.error(f"清除群聊会话失败: {e}", exc_info=True)
            return False
    
    def get_session_info(self, session_id: str) -> Dict:
        """获取会话信息"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT s.session_id, s.user_id, s.group_id, s.session_type, 
                       s.created_at, s.updated_at, u.nickname, u.card
                FROM sessions s
                LEFT JOIN users u ON s.user_id = u.user_id
                WHERE s.session_id = ?
            ''', (session_id,))
            
            result = cursor.fetchone()
            if result:
                return {
                    'session_id': result[0],
                    'user_id': result[1],
                    'group_id': result[2],
                    'session_type': result[3],
                    'created_at': result[4],
                    'updated_at': result[5],
                    'nickname': result[6],
                    'card': result[7]
                }
            return {}
    
    def clear_group_conversation(self, group_id: str) -> bool:
        """清除群聊统一会话（删除消息和会话记录）"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                # 删除群聊统一会话的所有消息
                cursor.execute('''
                    DELETE FROM messages 
                    WHERE session_id IN (
                        SELECT session_id FROM sessions 
                        WHERE group_id = ? AND is_group_conversation = 1
                    )
                ''', (group_id,))
                
                # 删除群聊统一会话记录
                cursor.execute('''
                    DELETE FROM sessions 
                    WHERE group_id = ? AND is_group_conversation = 1
                ''', (group_id,))
                
                conn.commit()
                return True
        except Exception as e:
            logger.error(f"清除群聊统一会话失败: {e}", exc_info=True)
            return False
    
    def clear_all_sessions_and_messages(self) -> Tuple[int, int]:
        """
        清空所有会话和消息记录（仅主人可用）
        
        Returns:
            tuple: (删除的消息数量, 删除的会话数量)
        """
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                
                # 先统计要删除的数量
                cursor.execute('SELECT COUNT(*) FROM messages')
                message_count = cursor.fetchone()[0]
                
                cursor.execute('SELECT COUNT(*) FROM sessions')
                session_count = cursor.fetchone()[0]
                
                # 删除所有消息
                cursor.execute('DELETE FROM messages')
                
                # 删除所有会话
                cursor.execute('DELETE FROM sessions')
                
                conn.commit()
                logger.info(f"✅ 已清空所有会话记录：删除 {message_count} 条消息，{session_count} 个会话")
                return (message_count, session_count)
        except Exception as e:
            logger.error(f"清空所有会话记录失败: {e}", exc_info=True)
            raise
    
    def get_session_stats(self, user_id: str) -> Dict:
        """获取用户会话统计信息"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            
            # 总会话数
            cursor.execute('''
                SELECT COUNT(*) FROM sessions WHERE user_id = ?
            ''', (user_id,))
            total_sessions = cursor.fetchone()[0]
            
            # 活跃会话数
            cursor.execute('''
                SELECT COUNT(*) FROM sessions WHERE user_id = ? AND is_active = 1
            ''', (user_id,))
            active_sessions = cursor.fetchone()[0]
            
            # 总消息数
            cursor.execute('''
                SELECT COUNT(*) FROM messages m
                JOIN sessions s ON m.session_id = s.session_id
                WHERE s.user_id = ?
            ''', (user_id,))
            total_messages = cursor.fetchone()[0]
            
            # 最近活跃时间
            cursor.execute('''
                SELECT MAX(updated_at) FROM sessions WHERE user_id = ?
            ''', (user_id,))
            last_active = cursor.fetchone()[0]
            
            return {
                'total_sessions': total_sessions,
                'active_sessions': active_sessions,
                'total_messages': total_messages,
                'last_active': last_active
            }
    
    def search_messages(self, user_id: str, keyword: str, limit: int = 20) -> List[Dict]:
        """搜索用户消息"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT m.content, m.created_at, s.session_id, s.group_id
                FROM messages m
                JOIN sessions s ON m.session_id = s.session_id
                WHERE s.user_id = ? AND m.content LIKE ?
                ORDER BY m.created_at DESC
                LIMIT ?
            ''', (user_id, f'%{keyword}%', limit))
            
            results = []
            for row in cursor.fetchall():
                results.append({
                    'content': row[0],
                    'created_at': row[1],
                    'session_id': row[2],
                    'group_id': row[3]
                })
            return results

    def get_message_content_by_id(self, message_id: str) -> Optional[str]:
        """通过消息ID获取缓存中的文本内容（便捷方法）。"""
        cached = self.get_cached_message(message_id)
        return cached.get('content') if cached else None

    def record_recall_action(self, user_id: str, group_id: str, recall_type: str,
                             operator_id: str, message_id: str, original_content: str = None):
        """记录撤回行为到违规表（violation_type='recall'）。
        matched_word 字段存放 message_id，content 优先存原文，缺省时写入占位。
        """
        try:
            # 若未提供原始内容，尝试从缓存读取
            if not original_content:
                original_content = self.get_message_content_by_id(str(message_id))
            content = original_content if original_content else f'撤回消息 ID:{message_id}'
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT INTO violations 
                    (user_id, group_id, violation_type, content, matched_word, severity, created_at)
                    VALUES (?, ?, 'recall', ?, ?, 'info', ?)
                ''', (str(user_id), group_id, content, str(message_id), get_current_timestamp()))
                conn.commit()
        except Exception as e:
            logger.error(f"记录撤回行为失败: {e}", exc_info=True)

    def get_recall_records(self, user_id: str = None, group_id: str = None, limit: int = 50) -> List[Dict]:
        """获取撤回记录列表（仅 violation_type='recall'）。"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                if user_id and group_id:
                    cursor.execute('''
                        SELECT user_id, group_id, content, matched_word, created_at
                        FROM violations 
                        WHERE user_id = ? AND group_id = ? AND violation_type = 'recall'
                        ORDER BY created_at DESC
                        LIMIT ?
                    ''', (str(user_id), group_id, limit))
                elif user_id:
                    cursor.execute('''
                        SELECT user_id, group_id, content, matched_word, created_at
                        FROM violations 
                        WHERE user_id = ? AND violation_type = 'recall'
                        ORDER BY created_at DESC
                        LIMIT ?
                    ''', (str(user_id), limit))
                elif group_id:
                    cursor.execute('''
                        SELECT user_id, group_id, content, matched_word, created_at
                        FROM violations 
                        WHERE group_id = ? AND violation_type = 'recall'
                        ORDER BY created_at DESC
                        LIMIT ?
                    ''', (group_id, limit))
                else:
                    cursor.execute('''
                        SELECT user_id, group_id, content, matched_word, created_at
                        FROM violations 
                        WHERE violation_type = 'recall'
                        ORDER BY created_at DESC
                        LIMIT ?
                    ''', (limit,))
                results = []
                for row in cursor.fetchall():
                    results.append({
                        'user_id': row[0],
                        'group_id': row[1],
                        'content': row[2],
                        'message_id': row[3],  # matched_word字段存储消息ID
                        'created_at': row[4]
                    })
                return results
        except Exception as e:
            logger.error(f"获取撤回记录失败: {e}", exc_info=True)
            return []
    
    # 礼包绑定管理方法
    def add_gift_binding(self, user_id: str, gift_url: str, note: str = '') -> bool:
        """
        添加礼包绑定
        
        Args:
            user_id: 用户ID
            gift_url: 完整的礼包URL（包含openid等所有参数）
            note: 备注信息
        
        Returns:
            bool: 是否成功添加（如果已存在则返回False）
        """
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                # 检查是否已存在
                cursor.execute('''
                    SELECT id FROM gift_bindings 
                    WHERE user_id = ? AND gift_url = ? AND is_active = 1
                ''', (user_id, gift_url))
                if cursor.fetchone():
                    return False
                
                # 如果存在但被标记为不活跃，重新激活
                cursor.execute('''
                    SELECT id FROM gift_bindings 
                    WHERE user_id = ? AND gift_url = ?
                ''', (user_id, gift_url))
                existing = cursor.fetchone()
                
                if existing:
                    cursor.execute('''
                        UPDATE gift_bindings 
                        SET is_active = 1, note = ?, created_at = ?
                        WHERE user_id = ? AND gift_url = ?
                    ''', (note, get_current_timestamp(), user_id, gift_url))
                else:
                    cursor.execute('''
                        INSERT INTO gift_bindings (user_id, gift_url, note, created_at)
                        VALUES (?, ?, ?, ?)
                    ''', (user_id, gift_url, note, get_current_timestamp()))
                conn.commit()
                return True
        except Exception as e:
            logger.error(f"添加礼包绑定失败: {e}", exc_info=True)
            return False
    
    def remove_gift_binding(self, user_id: str, gift_url: str = None, binding_id: int = None) -> bool:
        """
        移除礼包绑定
        
        Args:
            user_id: 用户ID
            gift_url: 礼包URL，如果为None且binding_id也为None则移除该用户的所有绑定
            binding_id: 绑定ID（编号），优先使用此参数
        
        Returns:
            bool: 是否成功移除
        """
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                if binding_id is not None:
                    # 根据编号解绑
                    cursor.execute('''
                        UPDATE gift_bindings SET is_active = 0 
                        WHERE id = ? AND user_id = ? AND is_active = 1
                    ''', (binding_id, user_id))
                elif gift_url:
                    # 根据URL解绑
                    cursor.execute('''
                        UPDATE gift_bindings SET is_active = 0 
                        WHERE user_id = ? AND gift_url = ? AND is_active = 1
                    ''', (user_id, gift_url))
                else:
                    # 解绑所有
                    cursor.execute('''
                        UPDATE gift_bindings SET is_active = 0 
                        WHERE user_id = ? AND is_active = 1
                    ''', (user_id,))
                conn.commit()
                return cursor.rowcount > 0
        except Exception as e:
            logger.error(f"移除礼包绑定失败: {e}", exc_info=True)
            return False
    
    def remove_gift_bindings_by_range(self, user_id: str, start_id: int, end_id: int) -> int:
        """
        批量移除礼包绑定（按编号范围）
        
        Args:
            user_id: 用户ID
            start_id: 起始编号（包含）
            end_id: 结束编号（包含）
        
        Returns:
            int: 成功移除的数量
        """
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                # 确保 start_id <= end_id
                if start_id > end_id:
                    start_id, end_id = end_id, start_id
                
                cursor.execute('''
                    UPDATE gift_bindings SET is_active = 0 
                    WHERE user_id = ? AND id >= ? AND id <= ? AND is_active = 1
                ''', (user_id, start_id, end_id))
                conn.commit()
                return cursor.rowcount
        except Exception as e:
            logger.error(f"批量移除礼包绑定失败: {e}", exc_info=True)
            return 0
    
    def remove_gift_binding_by_url_master(self, gift_url: str) -> int:
        """
        主人删除指定URL的绑定（不验证user_id，可以删除任何用户的绑定）
        
        Args:
            gift_url: 礼包URL
        
        Returns:
            int: 成功删除的数量
        """
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    UPDATE gift_bindings SET is_active = 0 
                    WHERE gift_url = ? AND is_active = 1
                ''', (gift_url,))
                conn.commit()
                return cursor.rowcount
        except Exception as e:
            logger.error(f"主人删除礼包绑定失败: {e}", exc_info=True)
            return 0
    
    def get_gift_bindings(self, user_id: str) -> List[Dict]:
        """
        获取用户的所有礼包绑定
        
        Args:
            user_id: 用户ID
        
        Returns:
            List[Dict]: 绑定列表，每个元素包含 id、gift_url、note 和 created_at
        """
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    SELECT id, gift_url, note, created_at, user_id
                    FROM gift_bindings 
                    WHERE user_id = ? AND is_active = 1
                    ORDER BY created_at DESC
                ''', (user_id,))
                results = []
                for row in cursor.fetchall():
                    results.append({
                        'id': row[0],
                        'gift_url': row[1],
                        'note': row[2] if len(row) > 2 and row[2] else '',
                        'created_at': row[3] if len(row) > 3 else '',
                        'user_id': row[4] if len(row) > 4 else user_id
                    })
                return results
        except Exception as e:
            logger.error(f"获取礼包绑定失败: {e}", exc_info=True)
            return []
    
    def get_all_gift_bindings(self) -> List[Dict]:
        """
        获取所有用户的所有礼包绑定（仅主人使用）
        
        Returns:
            List[Dict]: 绑定列表，每个元素包含 user_id、id、gift_url、note 和 created_at
        """
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    SELECT user_id, id, gift_url, note, created_at
                    FROM gift_bindings 
                    WHERE is_active = 1
                    ORDER BY created_at DESC
                ''')
                results = []
                for row in cursor.fetchall():
                    results.append({
                        'user_id': row[0],
                        'id': row[1],
                        'gift_url': row[2],
                        'note': row[3] if len(row) > 3 and row[3] else '',
                        'created_at': row[4] if len(row) > 4 else ''
                    })
                return results
        except Exception as e:
            logger.error(f"获取所有礼包绑定失败: {e}", exc_info=True)
            return []
    
    # ==================== Web用户登录相关方法 ====================
    
    def create_web_user(self, user_id: str, password_hash: str, email: str) -> bool:
        """创建Web用户账号"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT INTO web_users (user_id, password_hash, email, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                ''', (user_id, password_hash, email, get_current_timestamp(), get_current_timestamp()))
                conn.commit()
                return True
        except Exception as e:
            logger.error(f"创建Web用户失败: {e}", exc_info=True)
            return False
    
    def get_web_user(self, user_id: str) -> Optional[Dict]:
        """获取Web用户信息"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    SELECT user_id, password_hash, email, created_at, updated_at
                    FROM web_users
                    WHERE user_id = ? AND is_active = 1
                ''', (user_id,))
                row = cursor.fetchone()
                if row:
                    return {
                        'user_id': row[0],
                        'password_hash': row[1],
                        'email': row[2],
                        'created_at': row[3],
                        'updated_at': row[4]
                    }
                return None
        except Exception as e:
            logger.error(f"获取Web用户失败: {e}", exc_info=True)
            return None
    
    def update_web_user_password(self, user_id: str, password_hash: str) -> bool:
        """更新Web用户密码"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    UPDATE web_users
                    SET password_hash = ?, updated_at = ?
                    WHERE user_id = ? AND is_active = 1
                ''', (password_hash, get_current_timestamp(), user_id))
                conn.commit()
                return cursor.rowcount > 0
        except Exception as e:
            logger.error(f"更新Web用户密码失败: {e}", exc_info=True)
            return False
    
    def get_web_user_by_email(self, email: str) -> Optional[Dict]:
        """根据邮箱获取Web用户信息"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    SELECT user_id, password_hash, email, created_at, updated_at
                    FROM web_users
                    WHERE email = ? AND is_active = 1
                ''', (email,))
                row = cursor.fetchone()
                if row:
                    return {
                        'user_id': row[0],
                        'password_hash': row[1],
                        'email': row[2],
                        'created_at': row[3],
                        'updated_at': row[4]
                    }
                return None
        except Exception as e:
            logger.error(f"根据邮箱获取Web用户失败: {e}", exc_info=True)
            return None
    
    def save_verification_code(self, user_id: str, email: str, code: str, code_type: str, expires_at: str) -> bool:
        """保存验证码"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT INTO verification_codes (user_id, email, code, code_type, expires_at, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', (user_id, email, code, code_type, expires_at, get_current_timestamp()))
                conn.commit()
                return True
        except Exception as e:
            logger.error(f"保存验证码失败: {e}", exc_info=True)
            return False
    
    def verify_code(self, user_id: str, email: str, code: str, code_type: str) -> bool:
        """验证验证码"""
        try:
            from datetime import datetime
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    SELECT id, expires_at, is_used
                    FROM verification_codes
                    WHERE user_id = ? AND email = ? AND code = ? AND code_type = ?
                    ORDER BY created_at DESC
                    LIMIT 1
                ''', (user_id, email, code, code_type))
                row = cursor.fetchone()
                if row:
                    code_id, expires_at_str, is_used = row
                    if is_used:
                        return False
                    # 检查是否过期
                    expires_at = datetime.strptime(expires_at_str, '%Y-%m-%d %H:%M:%S')
                    if datetime.now() > expires_at:
                        return False
                    # 标记为已使用
                    cursor.execute('''
                        UPDATE verification_codes SET is_used = 1 WHERE id = ?
                    ''', (code_id,))
                    conn.commit()
                    return True
                return False
        except Exception as e:
            logger.error(f"验证验证码失败: {e}", exc_info=True)
            return False