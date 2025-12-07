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
    try:
        # 获取群列表
        groups = get_group_list(no_cache=False)
        
        # 如果获取群列表失败（返回错误格式），返回空字典
        if isinstance(groups, dict) and groups.get('status') == 'error':
            error_msg = groups.get('message', '获取群列表失败')
            logger.error(f"❌ 初始化群名片失败: {error_msg}")
            return {}
        
        if not groups:
            logger.warning("⚠️ 群列表为空，可能机器人还没有加入任何群组")
            return {}
        
        group_cards = {}
        success_count = 0
        fail_count = 0
        
        for group in groups:
            group_id = str(group.get('group_id', ''))
            group_name = group.get('group_name', '未知')
            
            if group_id:
                try:
                    # 获取该群的机器人群名片
                    card = get_bot_card(group_id)
                    # 检查是否是错误返回
                    if isinstance(card, dict) and card.get('status') == 'error':
                        error_msg = card.get('message', '未知错误')
                        logger.warning(f"⚠️ 获取群名片失败，群ID: {group_id} ({group_name}), 错误: {error_msg}")
                        group_cards[group_id] = DEFAULT_BOT_CARD
                        fail_count += 1
                    else:
                        group_cards[group_id] = card
                        logger.debug(f"✅ 群 {group_id} ({group_name}): {card}")
                        success_count += 1
                except Exception as e:
                    logger.error(f"❌ 初始化群名片异常，群ID: {group_id} ({group_name}), 错误: {e}", exc_info=True)
                    group_cards[group_id] = DEFAULT_BOT_CARD
                    fail_count += 1
        
        return group_cards
    except Exception as e:
        logger.error(f"❌ 初始化群名片时发生异常: {e}", exc_info=True)
        return {}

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

def claim_gift(gift_url: str):
    """领取礼包
    
    Args:
        gift_url: 完整的礼包URL（包含openid等所有参数）
    
    Returns:
        API响应结果，格式: {"ret": int, "msg": str}
        ret: 0 表示成功，1 表示已领取过或未绑定账号，其他值表示失败
    """
    try:
        response = requests.get(gift_url, timeout=10)
        # 尝试解析JSON响应（无论状态码是什么）
        try:
            result = response.json()
            response.close()
            return result
        except (ValueError, requests.exceptions.JSONDecodeError):
            # 无法解析为JSON，根据状态码判断
            response.close()
            if response.status_code == 200:
                # 状态码200但无法解析JSON，可能是已领取过
                logger.warning(f"领取礼包: HTTP状态码 200，但无法解析JSON, URL: {gift_url}")
                return {"ret": 1, "msg": "已领取过"}
            else:
                logger.warning(f"领取礼包失败: HTTP状态码 {response.status_code}，且无法解析JSON, URL: {gift_url}")
                return {"ret": -1, "msg": f"请求失败: HTTP {response.status_code}"}
            
    except requests.exceptions.Timeout:
        logger.error(f"领取礼包失败: 请求超时, URL: {gift_url}")
        return {"ret": -1, "msg": "请求超时，请稍后再试"}
    except requests.exceptions.RequestException as e:
        logger.error(f"领取礼包失败: 网络请求异常, URL: {gift_url}, 错误: {e}", exc_info=True)
        return {"ret": -1, "msg": f"网络请求失败: {str(e)}"}
    except Exception as e:
        logger.error(f"领取礼包失败: 未知错误, URL: {gift_url}, 错误: {e}", exc_info=True)
        return {"ret": -1, "msg": f"请求失败: {str(e)}"}

def send_private_file(user_id: str, file_path: str, file_name: str = None):
    """发送文件到私聊
    
    Args:
        user_id: 接收用户ID
        file_path: 文件路径（本地路径）
        file_name: 文件名（可选，默认使用文件路径中的文件名）
    
    Returns:
        API响应结果
    """
    import os
    import base64
    
    # 如果没有提供文件名，从路径中提取
    if not file_name:
        file_name = os.path.basename(file_path)
    
    # 检查文件是否存在
    if not os.path.exists(file_path):
        logger.error(f"文件不存在: {file_path}")
        return {"status": "error", "message": f"文件不存在: {file_path}"}
    
  
    try:
        # 读取文件并转换为 base64
        with open(file_path, 'rb') as f:
            file_data = f.read()
            base64_data = base64.b64encode(file_data).decode('ascii')
        
        # 使用 base64:// 协议发送文件
        file_url = f"base64://{base64_data}"
        
        url = f"{HTTP_URL}/send_private_msg"
        payload = json.dumps({
            "user_id": str(user_id),
            "message": [
                {
                    "type": "file",
                    "data": {
                        "file": file_url,
                        "name": file_name
                    }
                }
            ]
        })
        headers = {
            'Content-Type': 'application/json'
        }
        response = requests.request("POST", url, headers=headers, data=payload)
        result = response.json()
        return result
    except Exception as e:
        logger.error(f"发送私聊文件失败: {e}", exc_info=True)
        return {"status": "error", "message": str(e)}