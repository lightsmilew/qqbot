import re
from typing import List, Tuple, Optional
import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

def extract_group_messages_for_summary(history_response):
    messages = history_response.get('data', {}).get('messages', [])
    summary_texts = []
    for msg in messages:
        sender = msg.get('sender', {})
        nickname = sender.get('card') or sender.get('nickname') or str(sender.get('user_id', ''))
        content = ''
        for seg in msg.get('message', []):
            if seg.get('type') == 'text':
                content += seg.get('data', {}).get('text', '')
        if content:
            summary_texts.append(f"[{nickname}]: {content}")
    # 拼接为一个字符串
    return "\n\n".join(summary_texts)

def parse_message_segments(message_value) -> Tuple[str, List[str]]:
    """将 OneBot 消息（字符串或段数组）格式化为可读文本，并提取图片URL列表。
    
    Args:
        message_value: 消息值，可以是字符串或消息段数组
    
    Returns:
        Tuple[str, List[str]]: (文本内容, 图片URL列表)
    """
    try:
        text_parts = []
        image_urls = []
        if isinstance(message_value, list):
            for seg in message_value:
                seg_type = seg.get('type')
                seg_data = seg.get('data', {})
                if seg_type == 'text':
                    text_parts.append(seg_data.get('text', ''))
                elif seg_type == 'image':
                    url = seg_data.get('url') or seg_data.get('file') or ''
                    if url:
                        image_urls.append(url)
                    text_parts.append('[图片]')
                elif seg_type == 'face':
                    text_parts.append('[表情]')
                elif seg_type == 'reply':
                    # 避免嵌套解析，这里仅标注
                    text_parts.append(f"[回复:{seg_data.get('id')}]")
                elif seg_type == 'at':
                    qq = seg_data.get('qq', '')
                    text_parts.append(f"@{qq}")
                else:
                    text_parts.append(f"[{seg_type}]")
            return ''.join(text_parts).strip(), image_urls
        elif isinstance(message_value, str):
            return message_value.strip(), []
        else:
            return '', []
    except Exception:
        return '', []

def extract_at_users_from_message(data: dict, self_id: str = None) -> List[str]:
    """从消息数据中提取被@的用户ID列表（不包括机器人自己）
    
    Args:
        data: 消息数据字典
        self_id: 机器人自己的ID，如果提供则排除
    
    Returns:
        List[str]: 被@的用户ID列表
    """
    at_users = []
    if not data:
        return at_users
    
    if self_id is None:
        self_id = data.get('self_id')
    
    message_segments = data.get('message', [])
    
    for seg in message_segments:
        if seg.get('type') == 'at':
            at_qq = seg.get('data', {}).get('qq', '')
            if at_qq and str(at_qq) != str(self_id):
                at_users.append(str(at_qq))
    
    return at_users

def is_management_command(content: str) -> bool:
    """检查是否是管理命令
    
    Args:
        content: 消息内容
    
    Returns:
        bool: 是否是管理命令
    """
    if not content.startswith('/'):
        return False
    
    # 获取命令部分
    parts = content.split()
    if not parts:
        return False
    
    command = parts[0].lower()
    
    # 管理命令列表
    management_commands = [
        '/help', '/clear', '/sessions', '/stats', '/new', '/voices', '/replymode',
        '/blacklist', '/word', '/violations', '/recalls', '/filter', 
        '/persona', '/trigger', '/group', '/banned', '/admin', '/mute', '/unmute', '/manager'
    ]
    
    return command in management_commands

def extract_card_from_comment(comment: str) -> str:
    """从验证消息中提取群名片
    
    格式: <群名片> <其他内容>
    分隔符可能是: 空格、逗号、/、。、|
    
    如果验证消息包含换行符，则忽略换行符之前的内容（通常为问题），
    只从换行符之后的内容中提取群名片（通常为答案）。
    
    Args:
        comment: 验证消息
    
    Returns:
        提取的群名片，如果提取失败返回空字符串
    """
    if not comment:
        return ''
    
    # 去除首尾空白
    comment = comment.strip()
    
    # 如果包含换行符，忽略换行符之前的内容（问题部分），只处理换行符之后的内容（答案部分）
    if '\n' in comment:
        # 找到最后一个换行符，取换行符之后的内容
        # 如果有多个换行符，取最后一个换行符之后的内容
        parts = comment.split('\n')
        # 取最后一部分（答案部分）
        answer_part = parts[-1].strip()
        
        if not answer_part:
            return ''
        
        # 去除"答案："、"答："等常见前缀（不单独匹配"答"，避免"答案："被错误处理）
        answer_part = re.sub(r'^(答案[：:]|答[：:])\s*', '', answer_part)
        answer_part = answer_part.strip()
        
        if not answer_part:
            return ''
        
        # 从答案部分提取群名片（提取第一个部分，以空格、逗号等分隔；支持中文逗号，忽略前导多空格）
        pattern = r'^\s*([^\s,，/。|\t]+)'
        match = re.match(pattern, answer_part)
        
        if match:
            card = match.group(1).strip()
            if card:
                return card
        
        # 如果没有匹配到，返回答案部分的第一部分（去除前缀后）
        return answer_part.split()[0] if answer_part.split() else ''
    
    # 如果没有换行符，按原来的逻辑处理
    # 使用正则表达式匹配第一个部分（群名片）
    # 分隔符：空格、逗号（含中文逗号），/、。、|、制表符；忽略前导多空格
    # 匹配模式：提取第一个非分隔符的连续字符
    pattern = r'^\s*([^\s,，/。|\t]+)'
    match = re.match(pattern, comment)
    
    if match:
        card = match.group(1).strip()
        if card:
            return card
    
    # 如果没有匹配到，返回原comment（去除首尾空白）
    return comment

def get_original_message_content(message_id: str) -> Tuple[Optional[str], List[str]]:
    """调用 HTTP 接口获取原始消息并格式化返回 (text, image_urls)。
    
    Args:
        message_id: 消息ID
    
    Returns:
        Tuple[Optional[str], List[str]]: (文本内容, 图片URL列表)
    """
    try:
        import http_api
        result = http_api.get_msg(int(message_id))
        if isinstance(result, dict) and result.get('status') == 'ok':
            data = result.get('data', {})
            message_value = data.get('message')
            text, imgs = parse_message_segments(message_value)
            return text, imgs
        return None, []
    except Exception:
        return None, []