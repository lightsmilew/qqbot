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
