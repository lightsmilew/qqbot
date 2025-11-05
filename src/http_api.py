import requests
import json
from logger_config import get_logger
from config import MAX_CONTEXT_LENGTH
# 获取日志记录器
logger = get_logger('http_api')

BASE_URL = "http://120.48.44.110:3000"

def get_msg(message_id):
    """通过消息ID获取完整原始消息（可能包含非文本片段）"""
    url = f"{BASE_URL}/get_msg"
    payload = json.dumps({
       "message_id": message_id
    })
    headers = {
       'Content-Type': 'application/json'
    }
    try:
        response = requests.request("POST", url, headers=headers, data=payload)
        return response.json()
    except Exception as e:
        logger.error(f"获取原始消息失败: {e}", exc_info=True)
        return {"status": "error", "message": str(e)}

def get_group_msg_history(group_id, message_seq=0, count=MAX_CONTEXT_LENGTH, reverseOrder=False):
    url = f"{BASE_URL}/get_group_msg_history"
    payload = json.dumps({
       "group_id": group_id,
       "message_seq": message_seq,
       "count": count,
       "reverseOrder": reverseOrder
    })
    headers = {
       'Content-Type': 'application/json'
    }
    response = requests.request("POST", url, headers=headers, data=payload)
    return response.json()

def get_bot_card(group_id, user_id=3826354253, no_cache=True):
    """获取机器人的群名片"""
    url = f"{BASE_URL}/get_group_member_info"
    payload = json.dumps({
       "group_id": group_id,
       "user_id": user_id,
       "no_cache": no_cache
    })
    headers = {
       'Content-Type': 'application/json'
    }
    try:
        response = requests.request("POST", url, headers=headers, data=payload)
        result = response.json()
        if result.get('status') == 'ok':
            return result.get('data', {}).get('card') or result.get('data', {}).get('nickname') or '智能体'
        else:
            logger.warning(f"获取机器人群名片失败: {result}")
            return '智能体'
    except Exception as e:
        logger.error(f"获取机器人群名片时出错: {e}", exc_info=True)
        return '智能体'

def get_group_list(no_cache=False):
    """获取群列表"""
    url = f"{BASE_URL}/get_group_list"
    payload = json.dumps({
        "no_cache": no_cache
    })
    headers = {
        'Content-Type': 'application/json'
    }
    try:
        response = requests.request("POST", url, headers=headers, data=payload)
        result = response.json()
        
        if result.get('status') == 'ok':
            return result.get('data', [])
        else:
            logger.warning(f"获取群列表失败: {result}")
            return []
    except Exception as e:
        logger.error(f"获取群列表时出错: {e}", exc_info=True)
        return []

def initialize_group_cards():
    """初始化所有群的群名片"""
  
    # 获取群列表
    groups = get_group_list(no_cache=False)
    # 如果获取群列表失败，返回空字典
    if not groups:
        return {}
    
    group_cards = {}
    for group in groups:
        group_id = str(group.get('group_id', ''))
        
        if group_id:
            try:
                # 获取该群的机器人群名片
                card = get_bot_card(group_id)
                group_cards[group_id] = card
            except Exception as e:
                logger.warning(f"初始化群名片失败，群ID: {group_id}, 错误: {e}")
                group_cards[group_id] = '智能体'
    
    return group_cards

def get_group_member_info(group_id, user_id, no_cache=True):
    """获取群成员信息"""
    url = f"{BASE_URL}/get_group_member_info"
    payload = json.dumps({
        "group_id": group_id,
        "user_id": user_id,
        "no_cache": no_cache
    })
    headers = {
        'Content-Type': 'application/json'
    }
    try:
        response = requests.request("POST", url, headers=headers, data=payload)
        result = response.json()
        if result.get('status') == 'ok':
            return result.get('data', {})
        else:
            logger.warning(f"获取群成员信息失败: {result}")
            return None
    except Exception as e:
        logger.error(f"获取群成员信息时出错: {e}", exc_info=True)
        return None
def set_group_ban(group_id, user_id, duration=60):
    url = f"{BASE_URL}/set_group_ban"
    payload = json.dumps({
        "group_id": group_id,
        "user_id": user_id,
        "duration": duration
    })
    headers = {
        'Content-Type': 'application/json'
    }
    response = requests.request("POST", url, headers=headers, data=payload)
    return response.json()

def group_poke(group_id, user_id):
    """发送群戳一戳"""
    url = f"{BASE_URL}/group_poke"
    payload = json.dumps({
        "group_id": group_id,
        "user_id": user_id
    })
    headers = {
        'Content-Type': 'application/json'
    }
    try:
        response = requests.request("POST", url, headers=headers, data=payload)
        return response.json()
    except Exception as e:
        logger.error(f"发送戳一戳失败: {e}", exc_info=True)
        return {"status": "error", "message": str(e)}

def get_ai_characters(group_id: int = 0, chat_type: int = 0) -> str:
    """调用 HTTP 服务获取 AI 音色/角色列表，返回原始文本。"""
    url = f"{BASE_URL}/get_ai_characters"
    payload = json.dumps({
        "group_id": group_id,
        "chat_type": chat_type
    })
    headers = {
        'Content-Type': 'application/json'
    }
    try:
        response = requests.request("POST", url, headers=headers, data=payload, timeout=15)
        try:
            return response.text or ''
        finally:
            response.close()
    except Exception as e:
        logger.error(f"获取AI音色失败: {e}", exc_info=True)
        return ''

def send_group_ai_record(group_id: int, character: str, text: str) -> str:
    """发送群AI语音。
    请求体: {"group_id": <int>, "character": <str>, "text": <str>}
    返回原始文本由上层处理。
    """
    url = f"{BASE_URL}/send_group_ai_record"
    payload = json.dumps({
        "group_id": group_id,
        "character": character,
        "text": text
    })
    headers = { 'Content-Type': 'application/json' }
    try:
        response = requests.request("POST", url, headers=headers, data=payload, timeout=30)
        try:
            return response.text or ''
        finally:
            response.close()
    except Exception as e:
        logger.error(f"发送AI语音失败: {e}", exc_info=True)
        return ''