import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import web_socket_api as ws_api
import asyncio
from config import *

async def handle_web_message(data):
    # 处理心跳信息防止连接断开
    if data.get('post_type') == 'meta_event':
        return
        # 处理通知消息
    elif data.get('post_type') == 'notice':   
        await ws_api.handle_notice_message(data)
    elif data.get('message_type') == 'private':
        await ws_api.handle_private_message(data)
    elif data.get('message_type') == 'group':
        await ws_api.handle_group_message(data)
    #print("收到消息：", data)

if __name__ == "__main__":
    print(f"🤖 启动QQ机器人...")
    print(f"📡 WebSocket URI: {WEBSOCKET_URI}")
    print(f"👑 主人账号: {MASTER_USER_ID}")
    print(f"🎭 默认群名片: {DEFAULT_BOT_CARD}")
    print(f"💬 群聊统一会话: {'启用' if ENABLE_GROUP_CONVERSATION else '禁用'}")
    
    ws_api = ws_api.WebSocketAPI(
        uri=WEBSOCKET_URI, 
        deepseek_api=DEEPSEEK_API_KEY,
        master_user_id=MASTER_USER_ID
    )
    
    # 使用WebSocket内置keepalive机制（ping_interval=60秒）
    
    asyncio.run(ws_api.listen(handle_web_message))