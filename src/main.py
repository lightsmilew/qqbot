import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import web_socket_api as ws_api
import asyncio
from config import *
from logger_config import get_logger

# 获取日志记录器
logger = get_logger('main')

async def handle_web_message(data):
    # 处理心跳信息防止连接断开
    if data.get('post_type') == 'meta_event':
        return
        # 处理通知消息
    elif data.get('post_type') == 'notice':   
        # 为通知消息创建任务，允许并发处理
        async def handle_notice():
            try:
                await ws_api.handle_notice_message(data)
            except Exception as e:
                logger.error(f"处理通知消息时出错: {e}", exc_info=True)
        asyncio.create_task(handle_notice())
    elif data.get('message_type') == 'private':
        # 为私聊消息创建任务，允许并发处理
        async def handle_private():
            try:
                await ws_api.handle_private_message(data)
            except Exception as e:
                logger.error(f"处理私聊消息时出错: {e}", exc_info=True)
        asyncio.create_task(handle_private())
    elif data.get('message_type') == 'group':
        # 为群聊消息创建任务，允许并发处理
        async def handle_group():
            try:
                await ws_api.handle_group_message(data)
            except Exception as e:
                logger.error(f"处理群聊消息时出错: {e}", exc_info=True)
        asyncio.create_task(handle_group())
    #print("收到消息：", data)

if __name__ == "__main__":
    logger.info(f"🤖 启动QQ机器人...")
    logger.info(f"📡 WebSocket URI: {WEBSOCKET_URI}")
    logger.info(f"👑 主人账号: {MASTER_USER_ID}")
    logger.info(f"🎭 默认群名片: {DEFAULT_BOT_CARD}")
    logger.info(f"💬 群聊统一会话: {'启用' if ENABLE_GROUP_CONVERSATION else '禁用'}")
       
    ws_api = ws_api.WebSocketAPI(
        uri=WEBSOCKET_URI, 
        deepseek_api_key=DEEPSEEK_API_KEY,
        doubao_api_key=DOUBAO_API_KEY,
        master_user_id=MASTER_USER_ID
    )
    
    # 使用WebSocket内置keepalive机制（ping_interval=60秒）
    
    asyncio.run(ws_api.listen(handle_web_message))