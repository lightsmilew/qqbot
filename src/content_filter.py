#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
内容过滤和黑名单管理模块
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from typing import List, Dict
from data.database import DatabaseManager

class ContentFilter:
    def __init__(self, db_path: str = "qqbot_sessions.db", db_instance: DatabaseManager = None):
        if db_instance:
            self.db = db_instance
        else:
            self.db = DatabaseManager(db_path)
    
    def check_user_blacklist(self, user_id: str, group_id: str = None, blacklist_type: str = 'function') -> bool:
        """
        检查用户是否在黑名单中（默认检查功能黑名单）
        先检查全局黑名单，再检查群聊黑名单（如果提供了 group_id）
        
        Args:
            user_id: 用户ID
            group_id: 群聊ID（可选，如果提供则也会检查群聊黑名单）
            blacklist_type: 黑名单类型，'function' 功能黑名单 或 'account' 账号黑名单，默认 'function'
        
        Returns:
            bool: 如果用户在指定类型的黑名单中返回True
        """
        return self.db.is_blacklisted(user_id, group_id, blacklist_type)
    
    def check_account_blacklist(self, user_id: str, group_id: str = None) -> bool:
        """检查用户是否在账号黑名单中（用于拒绝加群和好友申请）"""
        return self.db.is_account_blacklisted(user_id, group_id)
    
    def check_function_blacklist(self, user_id: str, group_id: str = None) -> bool:
        """检查用户是否在功能黑名单中（用于禁用功能）"""
        return self.db.is_function_blacklisted(user_id, group_id)
    
    def check_banned_words(self, content: str) -> List[Dict]:
        """检查内容是否包含违禁词"""
        return self.db.check_banned_words(content)
    
    def filter_content(self, user_id: str, content: str, group_id: str = None) -> Dict:
        """
        综合内容过滤
        
        Args:
            user_id: 用户ID
            content: 消息内容（仅包含当前消息内容，不包含被回复的消息内容）
            group_id: 群聊ID（可选）
        
        Returns:
            {
                'allowed': bool,           # 是否允许通过
                'reason': str,            # 拒绝原因
                'severity': str,          # 严重程度
                'matched_words': List,    # 匹配的违禁词
                'action': str            # 建议操作
            }
        """
        result = {
            'allowed': True,
            'reason': '',
            'severity': 'info',
            'matched_words': [],
            'action': 'pass'
        }
        
        # 检查功能黑名单（只检查功能黑名单，不影响加群和好友申请）
        if self.check_function_blacklist(user_id, group_id):
            # 先检查是否为全局功能黑名单
            if self.db.is_globally_blacklisted(user_id, 'function'):
                result.update({
                    'allowed': False,
                    'reason': '用户已被加入全局功能黑名单',
                    'severity': 'block',
                    'action': 'ignore'
                })
            elif group_id and self.db.is_group_blacklisted(user_id, group_id, 'function'):
                result.update({
                    'allowed': False,
                    'reason': '用户已被加入当前群聊功能黑名单',
                    'severity': 'block',
                    'action': 'ignore'
                })
            else:
                result.update({
                    'allowed': False,
                    'reason': '用户已被加入功能黑名单',
                    'severity': 'block',
                    'action': 'ignore'
                })
            return result
        
        # 检查违禁词（只检测当前消息的内容，不包括被回复的内容）
        # content 参数已经只包含当前消息内容，不包含被回复的消息内容
        if content:
            banned_matches = self.check_banned_words(content)
            if banned_matches:
                result['matched_words'] = [match['word'] for match in banned_matches]
                
                # 获取最高严重程度
                severities = [match['severity'] for match in banned_matches]
                if 'block' in severities:
                    result.update({
                        'allowed': False,
                        'reason': f'包含违禁词: {", ".join(result["matched_words"])}',
                        'severity': 'block',
                        'action': 'ignore'
                    })
                elif 'mute' in severities:
                    result.update({
                        'allowed': False,
                        'reason': f'包含敏感词: {", ".join(result["matched_words"])}',
                        'severity': 'mute',
                        'action': 'warn'
                    })
                else:  # warning
                    result.update({
                        'allowed': True,
                        'reason': f'包含警告词: {", ".join(result["matched_words"])}',
                        'severity': 'warning',
                        'action': 'monitor'
                    })
        
        return result
    
    def filter_group_conversation(self, group_id: str, messages: List[Dict]) -> List[Dict]:
        """
        过滤群聊统一会话中的消息
        
        Args:
            group_id: 群聊ID
            messages: 消息列表，每个消息包含 user_id, content, nickname, card 等字段
            
        Returns:
            过滤后的消息列表
        """
        filtered_messages = []
        
        for msg in messages:
            user_id = msg.get('user_id')
            content = msg.get('content', '')
            
            # 对每个用户的消息进行过滤
            filter_result = self.filter_content(user_id, content, group_id)
            
            if filter_result['allowed']:
                # 允许通过的消息
                filtered_messages.append(msg)
            else:
                # 记录违规行为
                self.record_violation(
                    user_id, group_id, content,
                    'banned_word', ','.join(filter_result['matched_words']),
                    filter_result['severity']
                )
                
                # 根据严重程度决定是否包含在上下文中
                if filter_result['severity'] == 'warning':
                    # 警告级别的消息仍然包含，但标记
                    msg['filtered'] = True
                    msg['filter_reason'] = filter_result['reason']
                    filtered_messages.append(msg)
                # block 和 mute 级别的消息直接过滤掉
        
        return filtered_messages
    
    def check_banned_image(self, image_file: str, user_id: str, group_id: str = None) -> Dict:
        """
        检查图片是否为违禁图
        
        Args:
            image_file: 图片文件名
            user_id: 用户ID
            group_id: 群聊ID
            
        Returns:
            {
                'is_banned': bool,      # 是否为违禁图
                'severity': str,        # 严重程度
                'reason': str,         # 违禁原因
                'action': str          # 建议操作
            }
        """
        # 首先检查数据库中的违禁图片
        if self.db.is_banned_image(image_file):
            banned_info = self.db.get_banned_image_info(image_file)
            if banned_info:
                return {
                    'is_banned': True,
                    'severity': banned_info['severity'],
                    'reason': banned_info['violation_reason'],
                    'action': 'delete' if banned_info['severity'] in ['block', 'mute'] else 'warning'
                }
        
        
        return {
            'is_banned': False,
            'severity': 'info',
            'reason': '',
            'action': 'pass'
        }
    
    def record_image_violation(self, user_id: str, group_id: str, image_file: str, 
                              violation_reason: str, severity: str = "block"):
        """记录图片违规行为"""
        self.db.record_violation(
            user_id, group_id, 'banned_image', 
            f'违禁图片: {image_file}', violation_reason, severity
        )
    
    def record_violation(self, user_id: str, group_id: str, content: str, 
                       violation_type: str, matched_word: str = "", severity: str = "warning"):
        """记录违规行为"""
        self.db.record_violation(user_id, group_id, violation_type, content, matched_word, severity)
    
    def add_to_blacklist(self, user_id: str, group_id: str = None, reason: str = "", added_by: str = "", blacklist_type: str = "function"):
        """添加用户到黑名单"""
        self.db.add_to_blacklist(user_id, group_id, reason, added_by, blacklist_type)
    
    def remove_from_blacklist(self, user_id: str, group_id: str = None, blacklist_type: str = None):
        """从黑名单移除用户"""
        self.db.remove_from_blacklist(user_id, group_id, blacklist_type)
    
    def get_blacklist(self, group_id: str = None, blacklist_type: str = None) -> List[Dict]:
        """获取黑名单列表"""
        return self.db.get_blacklist(group_id, blacklist_type)
    
    def add_banned_word(self, word: str, word_type: str = 'contains', 
                       severity: str = 'warning', added_by: str = ""):
        """添加违禁词"""
        self.db.add_banned_word(word, word_type, severity, added_by)
    
    def remove_banned_word(self, word: str):
        """移除违禁词"""
        self.db.remove_banned_word(word)
    
    def get_banned_words(self) -> List[Dict]:
        """获取违禁词列表"""
        return self.db.get_banned_words()
    
    def get_violations(self, user_id: str = None, group_id: str = None, limit: int = 50) -> List[Dict]:
        """获取违规记录"""
        return self.db.get_violations(user_id, group_id, limit)
    
    def get_user_violation_stats(self, user_id: str, group_id: str = None) -> Dict:
        """获取用户违规统计"""
        violations = self.get_violations(user_id, group_id, 1000)
        
        stats = {
            'total_violations': len(violations),
            'banned_word_violations': len([v for v in violations if v['violation_type'] == 'banned_word']),
            'blacklist_violations': len([v for v in violations if v['violation_type'] == 'blacklist']),
            'severity_counts': {
                'warning': len([v for v in violations if v['severity'] == 'warning']),
                'mute': len([v for v in violations if v['severity'] == 'mute']),
                'block': len([v for v in violations if v['severity'] == 'block'])
            },
            'recent_violations': violations[:10]  # 最近10条违规记录
        }
        
        return stats
    
    def auto_blacklist_user(self, user_id: str, group_id: str = None, 
                          violation_threshold: int = 5, severity_threshold: str = 'mute'):
        """根据违规记录自动拉黑用户"""
        stats = self.get_user_violation_stats(user_id, group_id)
        
        # 检查是否达到拉黑条件
        should_blacklist = False
        reason = ""
        
        if stats['total_violations'] >= violation_threshold:
            should_blacklist = True
            reason = f"违规次数过多({stats['total_violations']}次)"
        elif stats['severity_counts']['block'] >= 2:
            should_blacklist = True
            reason = f"严重违规次数过多({stats['severity_counts']['block']}次)"
        elif stats['severity_counts']['mute'] >= 5:
            should_blacklist = True
            reason = f"敏感词违规次数过多({stats['severity_counts']['mute']}次)"
        
        if should_blacklist:
            self.add_to_blacklist(user_id, group_id, reason, "system")
            return True, reason
        
        return False, ""
    
    def get_filter_stats(self) -> Dict:
        """获取过滤统计信息"""
        with self.db.get_connection() as conn:
            cursor = conn.cursor()
            
            # 黑名单统计
            cursor.execute("SELECT COUNT(*) FROM blacklist WHERE is_active = 1")
            blacklist_count = cursor.fetchone()[0]
            
            # 违禁词统计
            cursor.execute("SELECT COUNT(*) FROM banned_words WHERE is_active = 1")
            banned_words_count = cursor.fetchone()[0]
            
            # 违规记录统计
            cursor.execute("SELECT COUNT(*) FROM violations")
            violations_count = cursor.fetchone()[0]
            
            # 今日违规统计
            cursor.execute("""
                SELECT COUNT(*) FROM violations 
                WHERE date(created_at) = date('now')
            """)
            today_violations = cursor.fetchone()[0]
            
            return {
                'blacklist_count': blacklist_count,
                'banned_words_count': banned_words_count,
                'total_violations': violations_count,
                'today_violations': today_violations
            }
