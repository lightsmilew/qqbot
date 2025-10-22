import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import web_socket_api as ws_api
import asyncio

async def handle_web_message(data):
    # 忽略心跳等 meta_event 消息
    if data.get('post_type') == 'meta_event':
        return
    elif data.get('post_type') == 'notice':
        # 处理通知消息（如撤回消息）
        await ws_api.handle_notice_message(data)
    elif data.get('message_type') == 'private':
        await ws_api.handle_private_message(data)
    elif data.get('message_type') == 'group':
        await ws_api.handle_group_message(data)
    print("收到消息：", data)

if __name__ == "__main__":
    ws_api = ws_api.WebSocketAPI(uri="ws://120.48.44.110:3001", deepseek_api="sk-926cb69d2ef9457fa581fd6eb8fe9444")
    asyncio.run(ws_api.listen(handle_web_message))