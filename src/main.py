import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import web_socket_api as ws_api
import asyncio
from config import *
from logger_config import get_logger
from music_web_server import start_music_web_server

# 获取日志记录器
logger = get_logger('main')


def _spawn_ws_task(label: str, coro):
    """并发执行 WebSocket 消息处理协程，统一捕获异常写日志。"""
    async def _run():
        try:
            await coro
        except Exception as e:
            logger.error(f"处理{label}时出错: {e}", exc_info=True)

    asyncio.create_task(_run())


def create_message_handler(ws_api_instance):
    """创建消息处理函数，绑定 ws_api 实例"""
    async def handle_web_message(data):
        if data.get('post_type') == 'meta_event':
            return
        if data.get('post_type') == 'notice':
            _spawn_ws_task("通知消息", ws_api_instance.handle_notice_message(data))
            return
        if data.get('post_type') == 'request':
            _spawn_ws_task("请求消息", ws_api_instance.handle_request_message(data))
            return
        if data.get('message_type') == 'private':
            _spawn_ws_task("私聊消息", ws_api_instance.handle_private_message(data))
            return
        if data.get('message_type') == 'group':
            _spawn_ws_task("群聊消息", ws_api_instance.handle_group_message(data))
            return

    return handle_web_message

if __name__ == "__main__":
    logger.info(f"🤖 启动QQ机器人...")
    logger.info(f"📡 WebSocket URI: {WEBSOCKET_URI}")
    if ACCESS_TOKEN:
        logger.info("🔑 已配置 OneBot 访问令牌（HTTP Bearer + WS access_token）")
    logger.info(f"👑 主人账号: {MASTER_USER_ID}")
    logger.info(f"💬 群聊统一会话: {'启用' if ENABLE_GROUP_CONVERSATION else '禁用'}")
    try:
        from modules.gift import gift_bot_available, gift_auto_claim_available
        logger.info(
            f"🎁 礼包模块: 机器人指令={gift_bot_available()} 定时领取={gift_auto_claim_available()}"
        )
    except Exception as e:
        logger.warning(f"读取礼包模块配置失败: {e}")
    
    start_music_web_server(MUSIC_WEB_BIND, MUSIC_WEB_PORT)
    logger.info(
        "音乐网页: 对外链接前缀 %s （监听 %s:%s，请确保防火墙放行端口）",
        MUSIC_WEB_PUBLIC_BASE,
        MUSIC_WEB_BIND,
        MUSIC_WEB_PORT,
    )

    ws_api_instance = ws_api.WebSocketAPI(
        uri=WEBSOCKET_URI,
        deepseek_api_key=DEEPSEEK_API_KEY,
        doubao_api_key=DOUBAO_API_KEY,
        access_token=ACCESS_TOKEN,
    )
    
    # 创建绑定实例的消息处理函数
    handle_web_message = create_message_handler(ws_api_instance)
    
    # 使用WebSocket内置keepalive机制（ping_interval=60秒）
    
    asyncio.run(ws_api_instance.listen(handle_web_message))