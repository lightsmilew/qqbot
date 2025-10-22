#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
机器人触发词配置模块
"""

import re
from typing import List, Dict, Optional

class TriggerConfig:
    """触发词配置类"""
    
    def __init__(self):
        # 默认触发词配置（名称触发）
        self.trigger_words = [
            "小喵", "喵喵", "机器人", "bot", "AI", "助手",
            "小雅", "小乐", "小暴", "小专", "小助手"
        ]
        
        # 命令触发词（以/开头）
        self.command_triggers = [
            "/help", "/clear", "/sessions", "/stats", "/search", "/new",
            "/blacklist", "/word", "/violations", "/recalls", "/filter", "/persona"
        ]
        
        # 是否启用@触发
        self.enable_at_trigger = True
        
        # 是否启用关键词触发（名称触发）
        self.enable_keyword_trigger = False
        
        # 是否启用命令触发
        self.enable_command_trigger = True
        
    
    def add_trigger_word(self, word: str):
        """添加触发词"""
        if word not in self.trigger_words:
            self.trigger_words.append(word)
    
    def remove_trigger_word(self, word: str):
        """移除触发词"""
        if word in self.trigger_words:
            self.trigger_words.remove(word)
    
    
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
    
    def should_trigger(self, message_segments: List[Dict], content: str, self_id: str, bot_card: str = None) -> Dict[str, bool]:
        """检查是否应该触发机器人回复"""
        results = {
            'at_trigger': self.check_at_trigger(message_segments, self_id, bot_card),
            'keyword_trigger': self.check_keyword_trigger(content),
            'command_trigger': self.check_command_trigger(content)
        }
        
        # 判断是否应该触发
        should_trigger = (
            results['at_trigger'] or 
            results['keyword_trigger'] or 
            results['command_trigger']
        )
        
        results['should_trigger'] = should_trigger
        return results
    
    def get_trigger_info(self) -> str:
        """获取触发词信息"""
        info = f"""🤖 机器人触发词配置

💬 @触发：{'✅' if self.enable_at_trigger else '❌'}

📝 名称触发：{'✅' if self.enable_keyword_trigger else '❌'}
触发词：{', '.join(self.trigger_words[:5])}{'...' if len(self.trigger_words) > 5 else ''}

⚡ 命令触发：{'✅' if self.enable_command_trigger else '❌'}"""
        
        return info
    
    def update_config(self, config_dict: Dict):
        """更新配置"""
        if 'trigger_words' in config_dict:
            self.trigger_words = config_dict['trigger_words']
        if 'enable_at_trigger' in config_dict:
            self.enable_at_trigger = config_dict['enable_at_trigger']
        if 'enable_keyword_trigger' in config_dict:
            self.enable_keyword_trigger = config_dict['enable_keyword_trigger']
        if 'enable_command_trigger' in config_dict:
            self.enable_command_trigger = config_dict['enable_command_trigger']
