import requests
import json
from logger_config import get_logger
from config import MAX_CONTEXT_LENGTH, HTTP_URL, DEFAULT_BOT_CARD
# 获取日志记录器
logger = get_logger('http_api')

def get_msg(message_id):
    """通过消息ID获取完整原始消息（可能包含非文本片段）"""
    url = f"{HTTP_URL}/get_msg"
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
    url = f"{HTTP_URL}/get_group_msg_history"
    payload = json.dumps({
       "group_id": group_id,
       "message_seq": message_seq,
       "count": count,
       "reverseOrder": reverseOrder
    })
    headers = {
       'Content-Type': 'application/json'
    }
    try:
        response = requests.request("POST", url, headers=headers, data=payload)
        return response.json()
    except Exception as e:
        logger.error(f"获取群消息历史失败: {e}", exc_info=True)
        return {"status": "error", "message": str(e)}

def get_bot_card(group_id, user_id=3826354253, no_cache=True):
    """获取机器人的群名片"""
    url = f"{HTTP_URL}/get_group_member_info"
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
            error_msg = result.get('message', result.get('msg', '获取机器人群名片失败'))
            logger.warning(f"获取机器人群名片失败: {result}")
            return {"status": "error", "message": error_msg}
    except Exception as e:
        logger.error(f"获取机器人群名片时出错: {e}", exc_info=True)
        return {"status": "error", "message": str(e)}

def get_group_list(no_cache=False):
    """获取群列表"""
    url = f"{HTTP_URL}/get_group_list"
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
            error_msg = result.get('message', result.get('msg', '获取群列表失败'))
            logger.warning(f"获取群列表失败: {result}")
            return {"status": "error", "message": error_msg}
    except Exception as e:
        logger.error(f"获取群列表时出错: {e}", exc_info=True)
        return {"status": "error", "message": str(e)}

def initialize_group_cards():
    """初始化所有群的群名片"""
  
    # 获取群列表
    groups = get_group_list(no_cache=False)
    # 如果获取群列表失败（返回错误格式），返回空字典
    if isinstance(groups, dict) and groups.get('status') == 'error':
        logger.warning(f"初始化群名片失败: {groups.get('message', '获取群列表失败')}")
        return {}
    if not groups:
        return {}
    
    group_cards = {}
    for group in groups:
        group_id = str(group.get('group_id', ''))
        
        if group_id:
            try:
                # 获取该群的机器人群名片
                card = get_bot_card(group_id)
                # 检查是否是错误返回
                if isinstance(card, dict) and card.get('status') == 'error':
                    logger.warning(f"获取群名片失败，群ID: {group_id}, 错误: {card.get('message', '未知错误')}")
                    group_cards[group_id] = DEFAULT_BOT_CARD
                else:
                    group_cards[group_id] = card
            except Exception as e:
                logger.warning(f"初始化群名片失败，群ID: {group_id}, 错误: {e}")
                group_cards[group_id] = DEFAULT_BOT_CARD
    
    return group_cards

def get_group_member_info(group_id, user_id, no_cache=True):
    """获取群成员信息"""
    url = f"{HTTP_URL}/get_group_member_info"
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
            error_msg = result.get('message', result.get('msg', '获取群成员信息失败'))
            logger.warning(f"获取群成员信息失败: {result}")
            return {"status": "error", "message": error_msg}
    except Exception as e:
        logger.error(f"获取群成员信息时出错: {e}", exc_info=True)
        return {"status": "error", "message": str(e)}
def set_group_ban(group_id, user_id, duration=60):
    url = f"{HTTP_URL}/set_group_ban"
    payload = json.dumps({
        "group_id": group_id,
        "user_id": user_id,
        "duration": duration
    })
    headers = {
        'Content-Type': 'application/json'
    }
    try:
        response = requests.request("POST", url, headers=headers, data=payload)
        return response.json()
    except Exception as e:
        logger.error(f"设置群禁言失败: {e}", exc_info=True)
        return {"status": "error", "message": str(e)}

def group_poke(group_id, user_id):
    """发送群戳一戳"""
    url = f"{HTTP_URL}/group_poke"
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

def get_ai_characters(group_id: int = 0, chat_type: int = 0):
    """调用 HTTP 服务获取 AI 音色/角色列表，返回原始文本或错误信息。"""
    url = f"{HTTP_URL}/get_ai_characters"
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
        return {"status": "error", "message": str(e)}

def send_group_ai_record(group_id: int, character: str, text: str):
    """发送群AI语音。
    请求体: {"group_id": <int>, "character": <str>, "text": <str>}
    返回原始文本或错误信息由上层处理。
    """
    url = f"{HTTP_URL}/send_group_ai_record"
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
        return {"status": "error", "message": str(e)}

def set_group_add_request(flag: str, approve: bool = True, reason: str = ''):
    """处理加群请求/邀请
    
    Args:
        flag: 请求标识符
        approve: True 表示同意，False 表示拒绝
        reason: 拒绝理由（可选）
    
    Returns:
        API响应结果
    """
    url = f"{HTTP_URL}/set_group_add_request"
    payload = json.dumps({
        "flag": flag,
        "approve": approve,
        "reason": reason
    })
    headers = {
        'Content-Type': 'application/json'
    }
    try:
        response = requests.request("POST", url, headers=headers, data=payload)
        result = response.json()
        return result
    except Exception as e:
        logger.error(f"处理加群请求失败: {e}", exc_info=True)
        return {"status": "error", "message": str(e)}
def set_friend_add_request(flag: str, approve: bool = True, reason: str = ''):
    """处理好友添加请求"""
    url = f"{HTTP_URL}/set_friend_add_request"
    payload = json.dumps({
        "flag": flag,
        "approve": approve,
        "reason": reason
    })
    headers = { 'Content-Type': 'application/json' }
    try:
        response = requests.request("POST", url, headers=headers, data=payload)
        result = response.json()
        return result
    except Exception as e:
        logger.error(f"处理好友添加请求失败: {e}", exc_info=True)
        return {"status": "error", "message": str(e)}

def set_group_card(group_id: int, user_id: int, card: str):
    """设置群名片
    
    Args:
        group_id: 群组ID
        user_id: 用户ID
        card: 群名片（为空字符串表示删除群名片）
    
    Returns:
        API响应结果
    """
    url = f"{HTTP_URL}/set_group_card"
    payload = json.dumps({
        "group_id": group_id,
        "user_id": user_id,
        "card": card
    })
    headers = {
        'Content-Type': 'application/json'
    }
    try:
        response = requests.request("POST", url, headers=headers, data=payload)
        result = response.json()
        return result
    except Exception as e:
        logger.error(f"设置群名片失败: {e}", exc_info=True)
        return {"status": "error", "message": str(e)}