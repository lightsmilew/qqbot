import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from typing import List, Dict
from data.database import DatabaseManager
from datetime import datetime, timezone, timedelta
from logger_config import get_logger
from config import MAX_CONTEXT_LENGTH
# 定义东八区
CST = timezone(timedelta(hours=8))

# 获取日志记录器
logger = get_logger('session_manager')

class SessionManager:
    def __init__(self, db_path: str = "qqbot_sessions.db", db_instance: DatabaseManager = None):
        if db_instance:
            self.db = db_instance
        else:
            self.db = DatabaseManager(db_path)
        self.max_context_length = MAX_CONTEXT_LENGTH  # 最大上下文消息数量
    
    def get_or_create_session(self, user_id: str, group_id: str = None, 
                             session_type: str = 'private') -> str:
        """获取或创建会话"""
        # 更新用户信息
        self.db.upsert_user(user_id, group_id=group_id)
        
        # 查找活跃会话
        session_id = self.db.get_active_session(user_id, group_id)
        
        if not session_id:
            # 创建新会话
            session_id = self.db.create_session(user_id, group_id, session_type)
        
        return session_id
    
    def add_user_message(self, user_id: str, content: str, group_id: str = None,
                        image_urls: List[str] = None, session_type: str = 'private'):
        """添加用户消息"""
        session_id = self.get_or_create_session(user_id, group_id, session_type)
        
        self.db.add_message(
            session_id=session_id,
            user_id=user_id,
            role='user',
            content=content,
            message_type='text',
            image_urls=image_urls
        )
        
        return session_id
    
    def add_assistant_message(self, session_id: str, user_id: str, content: str):
        """添加助手回复"""
        self.db.add_message(
            session_id=session_id,
            user_id=user_id,
            role='assistant',
            content=content,
            message_type='text'
        )
    
    def get_conversation_context(self, session_id: str) -> List[Dict]:
        """获取对话上下文，用于AI模型"""
        messages = self.db.get_session_messages(session_id, self.max_context_length)
        
        # 转换为AI模型需要的格式
        context = []
        for msg in messages:
            context.append({
                'role': msg['role'],
                'content': msg['content']
            })
        
        return context
    
    def get_group_conversation_context(self, group_id: str) -> List[Dict]:
        """获取群聊统一会话的对话上下文，包含多用户消息"""
        messages = self.db.get_group_conversation_messages(group_id, self.max_context_length)
        
        # 应用内容过滤
        from content_filter import ContentFilter
        content_filter = ContentFilter()
        filtered_messages = content_filter.filter_group_conversation(group_id, messages)
        
        # 转换为AI模型需要的格式，包含用户身份信息
        context = []
        for msg in filtered_messages:
            if msg['role'] == 'user':
                # 为用户消息添加身份标识
                user_name = msg.get('card') or msg.get('nickname') or f"用户{msg.get('user_id', '')}"
                content = f"[{user_name}]: {msg['content']}"
                
                # 如果消息被过滤，添加标记
                if msg.get('filtered'):
                    content += f" [已过滤: {msg.get('filter_reason', '')}]"
                
                # 构建用户消息，将图片URL附加在文本后面
                user_content = content
                
                # 如果有图片URL，附加到文本后面
                image_urls = msg.get('image_urls', [])
                if image_urls:
                    if user_content:
                        user_content += "\n\n[图片链接："
                        user_content += ", ".join(image_urls)
                        user_content += "]"
                    else:
                        user_content = f"[图片链接：{', '.join(image_urls)}]"
                
                context.append({
                    'role': 'user',
                    'content': user_content
                })
            else:
                # 助手消息保持原样
                context.append({
                    'role': msg['role'],
                    'content': msg['content']
                })
        
        return context
    
    def add_group_message(self, user_id: str, content: str, group_id: str, 
                         image_urls: List[str] = None, nickname: str = None, card: str = None):
        """添加群聊消息到统一会话"""
        # 更新用户信息
        self.db.upsert_user(user_id, nickname=nickname, card=card, group_id=group_id)
        
        # 获取或创建群聊统一会话
        session_id = self.db.get_or_create_group_conversation(group_id)
        
        # 添加消息
        self.db.add_message(
            session_id=session_id,
            user_id=user_id,
            role='user',
            content=content,
            message_type='text',
            image_urls=image_urls
        )
        
        return session_id
    
    def add_group_assistant_message(self, group_id: str, content: str):
        """添加群聊助手回复到统一会话"""
        session_id = self.db.get_or_create_group_conversation(group_id)
        
        self.db.add_message(
            session_id=session_id,
            user_id='assistant',
            role='assistant',
            content=content,
            message_type='text'
        )
    
    def get_session_info(self, session_id: str) -> Dict:
        """获取会话信息"""
        with self.db.get_connection() as conn:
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
    
    def clear_session(self, user_id: str, group_id: str = None):
        """清除用户会话"""
        try:
            # 如果是群聊统一会话模式，清除整个群聊的会话
            if group_id and self.enable_group_conversation:
                return self.clear_group_conversation(group_id)
            
            # 普通会话清除
            session_id = self.db.get_active_session(user_id, group_id)
            if session_id:
                self.db.clear_session(session_id)
                return True
            return False
        except Exception as e:
            logger.error(f"❌ 清除会话失败: {e}", exc_info=True)
            return False
    
    def clear_group_conversation(self, group_id: str):
        """清除群聊统一会话"""
        try:
            with self.db.get_connection() as conn:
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
            logger.error(f"❌ 清除群聊统一会话失败: {e}", exc_info=True)
            return False
    
    def get_user_sessions(self, user_id: str, limit: int = 10) -> List[Dict]:
        """获取用户会话列表"""
        return self.db.get_user_sessions(user_id, limit)
    
    def switch_session(self, user_id: str, group_id: str = None):
        """切换会话（创建新会话）"""
        return self.db.create_session(user_id, group_id, 'private' if not group_id else 'group')
    
    def get_session_stats(self, user_id: str) -> Dict:
        """获取用户会话统计信息"""
        with self.db.get_connection() as conn:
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
        with self.db.get_connection() as conn:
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
    
    def cleanup_old_data(self, days: int = 30):
        """清理旧数据"""
        self.db.cleanup_old_sessions(days)
    
    def export_session(self, session_id: str) -> Dict:
        """导出会话数据"""
        session_info = self.get_session_info(session_id)
        messages = self.db.get_session_messages(session_id, 1000)  # 导出更多消息
        
        return {
            'session_info': session_info,
            'messages': messages,
            'export_time': datetime.now(CST).isoformat()
        }
