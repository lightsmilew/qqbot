import requests
import json
BASE_URL = "http://120.48.44.110:3000"

def get_group_msg_history(group_id, message_seq=0, count=20, reverseOrder=False):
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

def get_bot_card(group_id=0, user_id=3826354253, no_cache=True):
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
            print(f"获取机器人群名片失败: {result.get('msg', '未知错误')}")
            return '智能体'
    except Exception as e:
        print(f"获取机器人群名片时出错: {e}")
        return '智能体'