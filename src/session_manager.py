import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from typing import List, Dict, Tuple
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
        # 查找活跃会话
        session_id = self.db.get_active_session(user_id, group_id)
        
        if not session_id:
            # 创建新会话
            session_id = self.db.create_session(user_id, group_id, session_type)
        
        return session_id
    
    def add_user_message(self, user_id: str, content: str, group_id: str = None,
                        image_urls: List[str] = None, session_type: str = 'private',
                        nickname: str = None, card: str = None):
        """添加用户消息"""
        # 更新用户信息
        self.db.upsert_user(user_id, nickname=nickname, card=card, group_id=group_id)
        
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
        # 转换为AI模型需要的格式，包含用户身份信息
        context = []
        for msg in messages:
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
        return self.db.get_session_info(session_id)
    
    def clear_session(self, user_id: str, group_id: str = None):
        """清除用户会话"""
        try:
            # 如果是群聊，清除整个群聊的会话
            if group_id:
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
            return self.db.clear_group_conversation(group_id)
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
        return self.db.get_session_stats(user_id)
    
    def search_messages(self, user_id: str, keyword: str, limit: int = 20) -> List[Dict]:
        """搜索用户消息"""
        return self.db.search_messages(user_id, keyword, limit)
    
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
    
    def clear_all_sessions(self) -> Tuple[int, int]:
        """
        清空所有会话和消息记录（仅主人可用）
        
        Returns:
            tuple: (删除的消息数量, 删除的会话数量)
        """
        try:
            return self.db.clear_all_sessions_and_messages()
        except Exception as e:
            logger.error(f"清空所有会话记录失败: {e}", exc_info=True)
            raise