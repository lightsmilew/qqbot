#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
机器人触发词配置模块
"""

import re
import os
import sys
from typing import List, Dict

# 获取当前文件所在目录
_current_dir = os.path.dirname(os.path.abspath(__file__))
_config_path = os.path.join(_current_dir, 'config.py')

class TriggerConfig:
    """触发词配置类"""
    
    def __init__(self):
        # 从config.py读取配置
        self.load_from_config()
    
    def load_from_config(self):
        """从config.py加载配置"""
        try:
            from config import (
                TRIGGER_WORDS, ENABLE_AT_TRIGGER, ENABLE_KEYWORD_TRIGGER,
                ENABLE_COMMAND_TRIGGER, ENABLE_USER_ID_TRIGGER, ALLOWED_USER_IDS
            )
            self.trigger_words = list(TRIGGER_WORDS)
            self.enable_at_trigger = ENABLE_AT_TRIGGER
            self.enable_keyword_trigger = ENABLE_KEYWORD_TRIGGER
            self.enable_command_trigger = ENABLE_COMMAND_TRIGGER
            self.enable_user_id_trigger = ENABLE_USER_ID_TRIGGER
            self.allowed_user_ids = [str(uid) for uid in ALLOWED_USER_IDS]
        except ImportError:
            # 如果导入失败，使用默认值
            self.trigger_words = ["小喵", "bot"]
            self.enable_at_trigger = True
            self.enable_keyword_trigger = True
            self.enable_command_trigger = True
            self.enable_user_id_trigger = False
            self.allowed_user_ids = []
    
    def save_to_config(self):
        """保存配置到config.py"""
        try:
            # 读取config.py文件
            with open(_config_path, 'r', encoding='utf-8') as f:
                lines = f.readlines()
            
            # 逐行处理，保留注释和格式
            new_lines = []
            for line in lines:
                # 更新TRIGGER_WORDS（保留注释）
                if line.strip().startswith('TRIGGER_WORDS'):
                    trigger_words_str = '[' + ', '.join([f'"{word}"' for word in self.trigger_words]) + ']'
                    # 保留注释
                    comment_match = re.search(r'#.*$', line)
                    comment = comment_match.group(0) if comment_match else '  # 关键词触发词'
                    new_lines.append(f'TRIGGER_WORDS = {trigger_words_str} {comment}\n')
                # 更新ENABLE_AT_TRIGGER（保留注释）
                elif line.strip().startswith('ENABLE_AT_TRIGGER'):
                    comment_match = re.search(r'#.*$', line)
                    comment = comment_match.group(0) if comment_match else '  # 启用@触发'
                    new_lines.append(f'ENABLE_AT_TRIGGER = {self.enable_at_trigger} {comment}\n')
                # 更新ENABLE_KEYWORD_TRIGGER（保留注释）
                elif line.strip().startswith('ENABLE_KEYWORD_TRIGGER'):
                    comment_match = re.search(r'#.*$', line)
                    comment = comment_match.group(0) if comment_match else '  # 启用关键词触发'
                    new_lines.append(f'ENABLE_KEYWORD_TRIGGER = {self.enable_keyword_trigger} {comment}\n')
                # 更新ENABLE_COMMAND_TRIGGER（保留注释）
                elif line.strip().startswith('ENABLE_COMMAND_TRIGGER'):
                    comment_match = re.search(r'#.*$', line)
                    comment = comment_match.group(0) if comment_match else '  # 启用命令触发'
                    new_lines.append(f'ENABLE_COMMAND_TRIGGER = {self.enable_command_trigger} {comment}\n')
                # 更新ENABLE_USER_ID_TRIGGER（保留注释）
                elif line.strip().startswith('ENABLE_USER_ID_TRIGGER'):
                    comment_match = re.search(r'#.*$', line)
                    comment = comment_match.group(0) if comment_match else '  # 启用用户ID触发'
                    new_lines.append(f'ENABLE_USER_ID_TRIGGER = {self.enable_user_id_trigger} {comment}\n')
                # 更新ALLOWED_USER_IDS（保留注释）
                elif line.strip().startswith('ALLOWED_USER_IDS'):
                    if self.allowed_user_ids:
                        allowed_ids_str = '[' + ', '.join([f'"{uid}"' for uid in self.allowed_user_ids]) + ']'
                    else:
                        allowed_ids_str = '[]'
                    comment_match = re.search(r'#.*$', line)
                    comment = comment_match.group(0) if comment_match else '  # 允许触发回复的用户ID列表'
                    new_lines.append(f'ALLOWED_USER_IDS = {allowed_ids_str} {comment}\n')
                else:
                    # 保留其他行不变
                    new_lines.append(line)
            
            # 写入文件
            with open(_config_path, 'w', encoding='utf-8') as f:
                f.writelines(new_lines)
                
        except Exception as e:
            import traceback
            print(f"保存配置到config.py失败: {e}")
            traceback.print_exc()
    
    def add_trigger_word(self, word: str):
        """添加触发词"""
        if word not in self.trigger_words:
            self.trigger_words.append(word)
            self.save_to_config()
    
    def remove_trigger_word(self, word: str):
        """移除触发词"""
        if word in self.trigger_words:
            self.trigger_words.remove(word)
            self.save_to_config()
    
    
    def check_at_trigger(self, message_segments: List[Dict], self_id: str, bot_card: str = None) -> bool:
        """检查@触发"""
        if not self.enable_at_trigger:
            return False
            
        for seg in message_segments:
            # 检查@类型的消息段
            if seg.get('type') == 'at' and str(seg.get('data', {}).get('qq')) == str(self_id):
                return True
            # 检查文本类型的消息段，看是否包含@机器人群名片
            elif seg.get('type') == 'text':
                text_content = seg.get('data', {}).get('text', '')
                # 检查是否包含@机器人群名片的格式
                if '@' in text_content and bot_card:
                    # 检查是否包含@机器人群名片的模式
                    # 匹配@后面跟着机器人群名片的模式
                    at_pattern = r'@[^\s@]+'
                    at_matches = re.findall(at_pattern, text_content)
                    for match in at_matches:
                        # 如果@的内容包含机器人的实际群名片
                        if bot_card in match:
                            return True
        return False
    
    def check_keyword_trigger(self, content: str) -> bool:
        """检查关键词触发"""
        if not self.enable_keyword_trigger:
            return False
            
        content_lower = content.lower()
        for word in self.trigger_words:
            if word.lower() in content_lower:
                return True
        return False
    
    def check_command_trigger(self, content: str) -> bool:
        """检查命令触发"""
        if not self.enable_command_trigger:
            return False
        
        return content.startswith('/')
    
    def check_user_id_trigger(self, user_id: str) -> bool:
        """检查user_id触发"""
        if not self.enable_user_id_trigger:
            return False
        
        return str(user_id) in [str(uid) for uid in self.allowed_user_ids]
    
    def add_allowed_user_id(self, user_id: str):
        """添加允许触发回复的用户ID"""
        user_id_str = str(user_id)
        if user_id_str not in [str(uid) for uid in self.allowed_user_ids]:
            self.allowed_user_ids.append(user_id_str)
            self.save_to_config()
    
    def remove_allowed_user_id(self, user_id: str):
        """移除允许触发回复的用户ID"""
        user_id_str = str(user_id)
        self.allowed_user_ids = [uid for uid in self.allowed_user_ids if str(uid) != user_id_str]
        self.save_to_config()
    
    def should_trigger(self, message_segments: List[Dict], content: str, self_id: str, bot_card: str = None, user_id: str = None) -> Dict[str, bool]:
        """检查是否应该触发机器人回复"""
        results = {
            'at_trigger': self.check_at_trigger(message_segments, self_id, bot_card),
            'keyword_trigger': self.check_keyword_trigger(content),
            'command_trigger': self.check_command_trigger(content),
            'user_id_trigger': self.check_user_id_trigger(user_id) if user_id else False
        }
        # 判断是否应该触发
        should_trigger = (
            results['at_trigger'] or 
            results['keyword_trigger'] or 
            results['command_trigger'] or
            results['user_id_trigger']
        )
        results['should_trigger'] = should_trigger
        return results
    
    def get_trigger_info(self) -> str:
        """获取触发词信息"""
        info = f"""🤖 机器人触发词配置

💬 @触发：{'✅' if self.enable_at_trigger else '❌'}

📝 名称触发：{'✅' if self.enable_keyword_trigger else '❌'}
触发词：{', '.join(self.trigger_words[:5])}{'...' if len(self.trigger_words) > 5 else ''}

⚡ 命令触发：{'✅' if self.enable_command_trigger else '❌'}

👤 用户ID触发：{'✅' if self.enable_user_id_trigger else '❌'}
已允许用户数：{len(self.allowed_user_ids)}个
用户列表：{', '.join(self.allowed_user_ids[:10])}{'...' if len(self.allowed_user_ids) > 10 else ''}"""
        
        return info
    
    def update_config(self, config_dict: Dict):
        """更新配置"""
        modified = False
        if 'trigger_words' in config_dict:
            self.trigger_words = config_dict['trigger_words']
            modified = True
        if 'enable_at_trigger' in config_dict:
            self.enable_at_trigger = config_dict['enable_at_trigger']
            modified = True
        if 'enable_keyword_trigger' in config_dict:
            self.enable_keyword_trigger = config_dict['enable_keyword_trigger']
            modified = True
        if 'enable_command_trigger' in config_dict:
            self.enable_command_trigger = config_dict['enable_command_trigger']
            modified = True
        if 'enable_user_id_trigger' in config_dict:
            self.enable_user_id_trigger = config_dict['enable_user_id_trigger']
            modified = True
        if 'allowed_user_ids' in config_dict:
            self.allowed_user_ids = config_dict['allowed_user_ids']
            modified = True
        
        if modified:
            self.save_to_config()
    
    def set_enable_at_trigger(self, value: bool):
        """设置@触发开关"""
        self.enable_at_trigger = value
        self.save_to_config()
    
    def set_enable_keyword_trigger(self, value: bool):
        """设置关键词触发开关"""
        self.enable_keyword_trigger = value
        self.save_to_config()
    
    def set_enable_command_trigger(self, value: bool):
        """设置命令触发开关"""
        self.enable_command_trigger = value
        self.save_to_config()
    
    def set_enable_user_id_trigger(self, value: bool):
        """设置用户ID触发开关"""
        self.enable_user_id_trigger = value
        self.save_to_config()
