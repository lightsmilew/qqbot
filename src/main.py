import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import web_socket_api as ws_api
import asyncio
import threading
from config import *
from logger_config import get_logger

# 获取日志记录器
logger = get_logger('main')

def create_message_handler(ws_api_instance):
    """创建消息处理函数，绑定 ws_api 实例"""
    async def handle_web_message(data):
        # 处理心跳信息防止连接断开
        if data.get('post_type') == 'meta_event':
            return
        # 处理通知消息
        elif data.get('post_type') == 'notice':   
            # 为通知消息创建任务，允许并发处理
            async def handle_notice():
                try:
                    await ws_api_instance.handle_notice_message(data)
                except Exception as e:
                    logger.error(f"处理通知消息时出错: {e}", exc_info=True)
            asyncio.create_task(handle_notice())
        elif data.get('post_type') == 'request':
            # 处理请求消息（如加群请求、好友请求等）
            async def handle_request():
                try:
                    await ws_api_instance.handle_request_message(data)
                except Exception as e:
                    logger.error(f"处理请求消息时出错: {e}", exc_info=True)
            asyncio.create_task(handle_request())
        elif data.get('message_type') == 'private':
            # 为私聊消息创建任务，允许并发处理
            async def handle_private():
                try:
                    await ws_api_instance.handle_private_message(data)
                except Exception as e:
                    logger.error(f"处理私聊消息时出错: {e}", exc_info=True)
            asyncio.create_task(handle_private())
        elif data.get('message_type') == 'group':
            # 为群聊消息创建任务，允许并发处理
            async def handle_group():
                try:
                    await ws_api_instance.handle_group_message(data)
                except Exception as e:
                    logger.error(f"处理群聊消息时出错: {e}", exc_info=True)
            asyncio.create_task(handle_group())
        #print("收到消息：", data)
    
    return handle_web_message

if __name__ == "__main__":
    logger.info(f"🤖 启动QQ机器人...")
    logger.info(f"📡 WebSocket URI: {WEBSOCKET_URI}")
    logger.info(f"👑 主人账号: {MASTER_USER_ID}")
    logger.info(f"💬 群聊统一会话: {'启用' if ENABLE_GROUP_CONVERSATION else '禁用'}")
    
    # 启动Web服务器（在单独线程中运行）
    try:
        # 检查是否启用Web服务器（从config导入）
        try:
            enable_web_server = ENABLE_WEB_SERVER
        except NameError:
            # 如果配置不存在，默认启用
            enable_web_server = True
        
        if enable_web_server:
            import web_server
            web_server_thread = threading.Thread(target=web_server.run_web_server, daemon=True)
            web_server_thread.start()
            logger.info("✅ Web服务器已启动")
        else:
            logger.info("ℹ️ Web服务器已禁用（ENABLE_WEB_SERVER=False）")
    except Exception as e:
        logger.error(f"❌ Web服务器启动失败: {e}", exc_info=True)
       
    ws_api_instance = ws_api.WebSocketAPI(
        uri=WEBSOCKET_URI, 
        deepseek_api_key=DEEPSEEK_API_KEY,
        doubao_api_key=DOUBAO_API_KEY
    )
    
    # 创建绑定实例的消息处理函数
    handle_web_message = create_message_handler(ws_api_instance)
    
    # 使用WebSocket内置keepalive机制（ping_interval=60秒）
    
    asyncio.run(ws_api_instance.listen(handle_web_message))