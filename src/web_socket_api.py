import websockets
import json
import sys
import os
import asyncio
from urllib.parse import parse_qsl, quote, urlencode, urlparse, urlunparse
import random
import base64
import requests
import re
from contextlib import asynccontextmanager
from contextvars import ContextVar
from datetime import datetime, timezone, timedelta
from PIL import Image, ImageDraw, ImageFont
import io
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import model_api as model_api
import http_api as http_api
import tools as tl
from session_manager import SessionManager
from content_filter import ContentFilter
from trigger_config import TriggerConfig
from data.database import DatabaseManager
from data.image_file_cache import cache_image_file, get_cached_image_base64
from typing import Any, Dict, List, Optional
from logger_config import get_logger
from config import MASTER_USER_ID
from config import MASTER_USER_CARD
from config import ENABLE_MASTER_BUSY_AUTO_REPLY
from config import MASTER_BUSY_REPLY_TIMEOUT_SECONDS
from config import MASTER_BUSY_REPLY_TEXT
from config import MASTER_BUSY_REPLY_HINT
from config import MASTER_BUSY_REPLY_HINT_IN_CONTEXT
from config import SUMMARY_MAX_CONTEXT_LENGTH
from config import MAX_CONTEXT_LENGTH
from config import ACCESS_TOKEN
from config import MUSIC_WEB_PUBLIC_BASE
from music_web_server import register_music_play
from modules.gift import gift_bot_available, gift_auto_claim_available
# 获取日志记录器
logger = get_logger('websocket')

# 当前正在处理的入站消息 message_id，供 send_reply 统一发「引用回复」
_REPLY_ANCHOR_MSG_ID: ContextVar[Optional[str]] = ContextVar('_REPLY_ANCHOR_MSG_ID', default=None)
# send_reply 未显式传入 reply_to_message_id 时使用上下文中的锚点
_SEND_REPLY_ANCHOR_AUTO = object()


def _websocket_uri_with_access_token(uri: str, token: Optional[str]) -> str:
    """在 WebSocket URI 上合并 access_token 查询参数（与 NapCat / OneBot 正向 WS 常见约定一致）。"""
    if not token:
        return uri
    parsed = urlparse(uri)
    pairs = [(k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=True) if k != "access_token"]
    pairs.append(("access_token", token))
    new_query = urlencode(pairs)
    return urlunparse(parsed._replace(query=new_query))


@asynccontextmanager
async def _reply_anchor_scope(message_id):
    token = _REPLY_ANCHOR_MSG_ID.set(str(message_id) if message_id is not None else None)
    try:
        yield
    finally:
        _REPLY_ANCHOR_MSG_ID.reset(token)


class WebSocketAPI:
    def __init__(self, uri, deepseek_api_key=None, doubao_api_key=None, access_token=None):
        self.uri = uri
        self.access_token = access_token if access_token is not None else ACCESS_TOKEN
        self.connection = None
        self.master_user_id = MASTER_USER_ID  # 主人账号ID
        self.model_api = model_api.MODELAPI(deepseek_api_key=deepseek_api_key, doubao_api_key=doubao_api_key)
        # 创建共享的数据库实例
        self.db = DatabaseManager()
        # 创建组件实例，传入共享的数据库实例
        self.session_manager = SessionManager(db_instance=self.db)
        self.content_filter = ContentFilter(db_instance=self.db)
        self.trigger_config = TriggerConfig()
        self.enable_group_conversation = True  # 启用群聊统一会话
        self._send_lock = asyncio.Lock()  # 添加发送锁，确保并发安全
        self._response_queue = asyncio.Queue()  # API响应队列
        self._message_queue = asyncio.Queue()  # 消息通知队列
        self._listen_task = None  # 监听任务
        self._message_handler = None  # 消息处理回调
        # 机器人自我禁言状态：开启后仅响应解禁命令
        self.self_muted = False
        # 回复模式与AI语音音色
        self.reply_mode = 'text'  # 可选：'text' 或 'voice'
        self.voice_character = 'lucy-voice-suxinjiejie'
        # 待审批的好友请求 {flag: {'user_id': str, 'comment': str, 'time': str}}
        self.pending_friend_requests = {}
        self._scheduled_task = None  # 定时任务
        # 群聊中 @ 主人后的「主人在忙」延时回复：key = f"{group_id}:{trigger_message_id}" -> Task
        # 主人在该群任意发言会取消该群全部待触发任务（不要求引用触发消息）
        self._master_busy_tasks = {}
        logger.info("✅ WebSocketAPI 初始化完成")
    
    
    async def connect(self):
        # 使用WebSocket的keepalive机制
        connect_uri = _websocket_uri_with_access_token(self.uri, self.access_token)
        self.connection = await websockets.connect(
            connect_uri,
            ping_interval=60,  # 每60秒发送ping
            ping_timeout=10,   # ping超时时间
            close_timeout=10   # 关闭超时时间
        )

    async def send(self, message):
        """发送消息（从队列获取响应）"""
        async with self._send_lock:  # 使用锁确保并发安全
            try:
                if self.connection is None:
                    await self.connect()
                # 确保监听任务已启动
                if self._listen_task is None or self._listen_task.done():
                    self._listen_task = asyncio.create_task(self._listen_loop())
                
                await self.connection.send(json.dumps(message))
                # 从响应队列获取响应
                response = await self._response_queue.get()
                return json.loads(response)
            except (websockets.ConnectionClosed, websockets.ConnectionClosedError) as e:
                logger.warning(f"WebSocket 连接已关闭，尝试重新连接: {e}")
                # 标记连接为 None，下次发送时会重新连接
                self.connection = None
                # 重新连接并重试
                await self.connect()
                if self._listen_task is None or self._listen_task.done():
                    self._listen_task = asyncio.create_task(self._listen_loop())
                await self.connection.send(json.dumps(message))
                response = await self._response_queue.get()
                return json.loads(response)

    async def _listen_loop(self):
        """内部监听循环，将消息分类放入不同队列"""
        try:
            async for msg in self.connection:
                try:
                    data = json.loads(msg)
                    # 检查是否是消息通知（有post_type字段）
                    if data.get('post_type') is not None:
                        # 这是消息通知，放入消息队列
                        await self._message_queue.put(msg)
                    else:
                        # 这是API响应，放入响应队列
                        await self._response_queue.put(msg)
                except json.JSONDecodeError:
                    # 如果无法解析JSON，可能不是标准的API响应或消息
                    # 尝试放入响应队列（让调用者处理）
                    await self._response_queue.put(msg)
                except Exception as e:
                    logger.error(f"处理消息时出错: {e}", exc_info=True)
        except websockets.ConnectionClosed:
            logger.warning("WebSocket 连接已关闭")
        except asyncio.CancelledError:
            logger.info("监听循环被取消")
        except Exception as e:
            logger.error(f"监听循环出错: {e}", exc_info=True)
    
    async def listen(self, handle_message):
        """
        持续监听服务端消息，并根据消息内容调用 handle_message 回调处理。
        handle_message: 一个异步函数，接收消息内容作为参数。
        """
        if self.connection is None:
            await self.connect()
        
        self._message_handler = handle_message
        
        # 启动监听任务
        self._listen_task = asyncio.create_task(self._listen_loop())
        
        # 礼包定时自动领取（可关）
        if gift_auto_claim_available():
            self._scheduled_task = asyncio.create_task(self._scheduled_claim_all_gifts())
            logger.info("⏰ 礼包定时自动领取已启用（每日凌晨执行）")
        else:
            self._scheduled_task = None
            logger.info("ℹ️ 礼包定时自动领取已禁用（config: GIFT_AUTO_CLAIM_ENABLED / GIFT_MODULE_ENABLED）")
        
        try:
            # 从消息队列消费并处理
            while True:
                try:
                    msg = await asyncio.wait_for(self._message_queue.get(), timeout=1.0)
                    data = json.loads(msg)
                    await handle_message(data)
                except asyncio.TimeoutError:
                    # 超时继续循环
                    continue
        except websockets.ConnectionClosed:
            logger.warning("WebSocket 连接已关闭")
            # 取消监听任务
            if self._listen_task and not self._listen_task.done():
                self._listen_task.cancel()
            # 取消定时任务
            if self._scheduled_task and not self._scheduled_task.done():
                self._scheduled_task.cancel()
        except asyncio.CancelledError:
            # 正常取消
            pass
        except Exception as e:
            logger.error(f"监听消息时出错: {e}", exc_info=True)
            if self._listen_task and not self._listen_task.done():
                self._listen_task.cancel()
            if self._scheduled_task and not self._scheduled_task.done():
                self._scheduled_task.cancel()

    
    
    
    async def _claim_all_gifts_auto(self):
        """自动领取所有用户绑定的礼包（定时任务调用，不发送回复消息）"""
        if not gift_auto_claim_available():
            return
        try:
            # 获取所有用户的礼包绑定
            all_bindings = self.db.get_all_gift_bindings()
            if not all_bindings:
                logger.info("⏰ 定时任务：系统中还没有任何绑定的URL")
                return
            
            success_count = 0
            already_claimed_count = 0
            failed_count = 0
            unbound_count = 0  # 未绑定账号的数量
            user_stats = {}  # 统计每个用户的领取情况
            
            logger.info(f"⏰ 定时领取：{len(all_bindings)}个URL")
            
            for binding in all_bindings:
                index_url = binding['gift_url']
                binding_user_id = binding['user_id']
                
                # 初始化用户统计
                if binding_user_id not in user_stats:
                    user_stats[binding_user_id] = {
                        'success': 0,
                        'already_claimed': 0,
                        'failed': 0,
                        'unbound': 0
                    }
                
                result = http_api.claim_gift(index_url)
                ret = result.get('ret', -1)
                msg = result.get('msg', '')
                
                if ret == 0:
                    success_count += 1
                    user_stats[binding_user_id]['success'] += 1
                elif ret == 1:
                    # 检查是否是未绑定账号的情况
                    if "请先绑定游戏角色" in msg:
                        # 从数据库中删除该URL绑定
                        if self.db.remove_gift_binding(binding_user_id, gift_url=index_url):
                            unbound_count += 1
                            user_stats[binding_user_id]['unbound'] += 1
                            logger.info(f"⏰ 定时任务：URL{index_url}未绑定已删除")
                        else:
                            failed_count += 1
                            user_stats[binding_user_id]['failed'] += 1
                            logger.warning(f"⏰ 定时任务：URL{index_url} 删除绑定失败")
                    else:
                        already_claimed_count += 1
                        user_stats[binding_user_id]['already_claimed'] += 1
                else:
                    failed_count += 1
                    user_stats[binding_user_id]['failed'] += 1
                
                # 避免请求过快，稍作延迟
                await asyncio.sleep(0.5)
            
            logger.info(f"⏰ 定时领取完成：成功{success_count} 已领{already_claimed_count} 删除{unbound_count} 失败{failed_count} 用户{len(user_stats)}")
            
        except Exception as e:
            logger.error(f"⏰ 定时任务执行失败: {e}", exc_info=True)
    
    async def _scheduled_claim_all_gifts(self):
        """定时任务：每天凌晨2点执行 gift getall"""
        # 定义东八区
        CST = timezone(timedelta(hours=8))
        
        while True:
            try:
                # 获取当前时间（东八区）
                now = datetime.now(CST)
                # 计算今天凌晨2点
                target_time = now.replace(hour=2, minute=0, second=0, microsecond=0)
                
                # 如果今天凌晨2点已过，则计算明天凌晨2点
                if now >= target_time:
                    target_time += timedelta(days=1)
                
                # 计算需要等待的秒数
                wait_seconds = (target_time - now).total_seconds()
                
                logger.info(f"⏰ 定时任务：{target_time.strftime('%m-%d %H:%M')} 执行（等待{wait_seconds:.0f}秒）")
                
                # 等待到目标时间
                await asyncio.sleep(wait_seconds)
                
                # 执行领取任务
                logger.info("⏰ 定时任务触发")
                await self._claim_all_gifts_auto()
                
                # 执行完成后，继续循环计算下一次执行时间
                
            except asyncio.CancelledError:
                logger.info("⏰ 定时任务已取消")
                break
            except Exception as e:
                logger.error(f"⏰ 定时任务出错: {e}", exc_info=True)
                # 出错后等待1小时再重试
                await asyncio.sleep(3600)
    

    async def close(self):
        if self.connection is not None:
            await self.connection.close()
            self.connection = None
    async def handle_private_message(self, data):
        if data.get('sub_type') != 'friend':
            return
        sender = data.get('sender', {})
        user_id = data.get('user_id')
        if self.check_function_blacklist(str(user_id), None):
            logger.info(f"黑名单用户{user_id} 已拒绝")
            return
        async with _reply_anchor_scope(data.get('message_id')):
            await self._handle_private_message_scoped(data)

    async def _handle_private_message_scoped(self, data):
        sender = data.get('sender', {})
        user_id = data.get('user_id')
        nickname = sender.get('nickname') or str(sender.get('user_id', ''))
        content = ''
        image_urls = []
        image_names = []
        replied_message_id = None
        replied_message_content = None
        
        # 提取消息内容和图片
        self_id = data.get('self_id')
        for seg in data.get('message', []):
            if seg.get('type') == 'text':
                content += tl.strip_plain_at_mentions_from_text(seg.get('data', {}).get('text', ''))
            elif seg.get('type') == 'image':
                img_data = seg.get('data', {})
                # 必须存在 file 字段，否则报错并跳过
                img_file = img_data.get('file', '')
                if not img_file:
                    logger.warning("图片消息缺少 file 字段，已跳过该图片")
                    continue
                # 使用 url 字段获取 base64，file 字段作为文件名
                img_url = img_data.get('url', '')
                if img_url:
                    image_urls.append(img_url)
                    image_names.append(img_file)
                else:
                    logger.warning(f"图片消息缺少 url 字段，无法获取图片 {img_file}")
            elif seg.get('type') == 'reply':
                # 处理回复消息（通过HTTP获取原始消息，支持非文本）
                replied_message_id = seg.get('data', {}).get('id')
                if replied_message_id:
                    rep_text, rep_imgs = tl.get_original_message_content(str(replied_message_id))
                    replied_message_content = rep_text
                    # 回复消息中的图片不计入当前消息的图片列表，避免日志误报 [图片]
                    if replied_message_content:
                        logger.debug(f"[私聊回复] 用户回复了消息 {replied_message_id}: {replied_message_content}")
        
        # 保存当前消息内容（不包含被回复的消息内容），用于过滤检测
        current_content = content
        
        # 如果存在被回复的消息，将其内容附加到当前消息前（用于日志和记录）
        if replied_message_content:
            content = f"[回复消息: {tl.strip_plain_at_mentions_from_text(replied_message_content)}] {content}".strip()
        
        # 获取消息ID
        message_id = data.get('message_id')
        
        # 构建显示内容，如果有图片则添加占位符与文件名
        display_content = content
        if image_urls:
            name_part = f" ({', '.join(image_names)})" if image_names else ""
            display_content += f" [图片{name_part}]"
        # 如果有被回复的消息ID，在显示内容中添加
        if replied_message_id:
            display_content = f"[回复:{replied_message_id}] {display_content}"
        # 在日志中记录：私聊ID置于 [私聊:xxx]，消息ID置于其后并置于中括号
        private_tag = f"[私聊:{user_id}]" if user_id else "[私聊]"
        msg_tag = f"[消息:{message_id}]" if message_id else ""
        logger.info(f"{private_tag}{msg_tag} {nickname}: {display_content}")
        
        # 自我禁言：除了解禁命令外全部忽略
        if getattr(self, 'self_muted', False):
            text = (current_content or '').strip()
            allow_cmds = ['/botmute']
            if not (text.startswith('/') and text.split()[0].lower() in allow_cmds):
                return

        # 内容过滤检查（跳过命令）
        # 只检测当前消息的内容，不包括被回复的消息内容
        if not tl.is_management_command(current_content):
            filter_result = self.content_filter.filter_content(
                user_id, current_content, None
            )
            if not filter_result['allowed']:
                logger.warning(f"内容被过滤: {filter_result['reason']}")
                # 记录违规行为（记录完整内容，包含被回复的消息）
                self.content_filter.record_violation(
                    user_id, None, content, 'banned_word', 
                    ','.join(filter_result['matched_words']), filter_result['severity']
                )
                
                # 根据严重程度决定是否回复
                if filter_result['severity'] == 'block':
                    return  # 直接忽略
                elif filter_result['severity'] == 'mute':
                    await self.send_reply(user_id, "消息包含敏感内容，已被过滤喵~", None)
                    return
        
        # 图片违禁检测
        # extract_image_files_from_message 只从消息段中提取图片
        # 回复消息中的图片不会出现在消息段中，所以这里只会提取当前消息的图片
        image_files = tl.extract_image_files_from_message(data)
        for image_file in image_files:
            if image_file:
                # 检查是否为违禁图
                image_check = self.content_filter.check_banned_image(
                    image_file, user_id, None
                )
                
                if image_check['is_banned']:
                    logger.warning(f"检测到违禁图片: {image_file}, 原因: {image_check['reason']}")
                    
                    # 记录图片违规行为
                    self.content_filter.record_image_violation(
                        user_id, None, image_file,
                        image_check['reason'], image_check['severity']
                    )
                    
                    # 发送警告消息
                    if image_check['severity'] == 'block':
                        await self.send_reply(user_id, 
                            "检测到违禁图片！请遵守使用规范喵~", None)
                    elif image_check['severity'] == 'mute':
                        await self.send_reply(user_id, 
                            "图片内容不当，请注意喵~", None)
                    else:
                        await self.send_reply(user_id, 
                            "图片内容需要审核喵~", None)
                    
                    return  # 检测到违禁图后直接返回，不继续处理
        
        # 缓存图片（即使不触发对话也缓存）
        if image_urls and message_id:
            for img_src, img_name in zip(image_urls, image_names):
                img_b64 = tl.fetch_image_base64(img_src)
                if img_b64:
                    cache_image_file(img_name or '', img_b64)
        
        # 处理会话管理命令（使用当前消息内容，不包含被回复的消息内容）
        if current_content.startswith('/'):
            await self.handle_session_command(user_id, current_content, nickname, None, data)
            return
        
        # 检查是否是主人，如果是主人则替换card为配置的主人群名片
        is_master = str(user_id) == self.master_user_id
        user_card = MASTER_USER_CARD if is_master else None
        
        # 添加用户消息到会话（使用完整内容，包含被回复的消息）
        session_id = self.session_manager.add_user_message(
            user_id=user_id,
            content=content,
            image_urls=image_urls,
            session_type='private',
            nickname=nickname,
            card=user_card
        )
        
        # 获取对话上下文
        session_messages = self.session_manager.get_conversation_context(session_id)
        
        # 调用模型API
        try:
            # 检查是否有图片，如果有图片则调用识图功能
            reply_with_emotion = self._invoke_chat_model(
                image_urls, session_messages, content, None
            )
            
            reply_content, emotion, _reply_method, add_sticker = self._parse_group_model_reply_metadata(
                reply_with_emotion
            )
            self.session_manager.add_assistant_message(session_id, user_id, reply_content)
            await self.send_reply(user_id, reply_content, None, add_sticker=add_sticker, emotion=emotion)
            
        except Exception as e:
            logger.error(f"处理私聊消息时出错: {e}", exc_info=True)
            # 发送错误回复
            await self.send_reply(user_id, "抱歉，我现在有点忙，请稍后再试喵~", None)

    def _segments_contain_at_qq(self, message_segments, target_qq: str, self_id) -> bool:
        for seg in message_segments or []:
            if seg.get('type') != 'at':
                continue
            qq = seg.get('data', {}).get('qq')
            if qq is None:
                continue
            if self_id is not None and str(qq) == str(self_id):
                continue
            if str(qq) == str(target_qq):
                return True
        return False

    def _cancel_master_busy_on_master_group_speech(self, group_id):
        """主人在该群任意发言时，取消本群所有待触发的「主人在忙」定时回复。"""
        if not group_id:
            return
        prefix = f"{group_id}:"
        for key in list(self._master_busy_tasks.keys()):
            if not key.startswith(prefix):
                continue
            task = self._master_busy_tasks.pop(key, None)
            if task and not task.done():
                task.cancel()

    @staticmethod
    def _segments_with_reply_anchor(segments: list, anchor: Optional[str]) -> list:
        if not anchor or not segments:
            return segments
        if segments[0].get('type') == 'reply':
            return segments
        return [{"type": "reply", "data": {"id": str(anchor)}}] + list(segments)

    @staticmethod
    def _parse_group_model_reply_metadata(reply_with_metadata: str):
        """解析 内容|情绪|回复方式|表情包（第三段仅兼容旧数据；群聊发送不再依赖模型选 at/reply）。"""
        parts = reply_with_metadata.rsplit('|', 3)
        if len(parts) == 4:
            reply_content, emotion, reply_method, sticker = parts
        elif len(parts) == 3:
            reply_content, emotion, reply_method = parts
            sticker = 'no'
        elif len(parts) == 2:
            reply_content, emotion = parts
            reply_method = 'reply'
            sticker = 'no'
        else:
            reply_content = reply_with_metadata
            emotion = 'happy'
            reply_method = 'reply'
            sticker = 'no'
        if reply_method == '@':
            reply_method = 'at'
        elif reply_method not in ['at', 'reply']:
            reply_method = 'reply'
        add_sticker = sticker.lower() == 'yes'
        return reply_content, emotion, reply_method, add_sticker

    def _invoke_chat_model(
        self,
        image_urls,
        session_messages,
        text: str,
        current_message_id,
    ) -> str:
        if image_urls:
            return self.model_api.analyze_images_with_session(
                image_urls=image_urls,
                session_messages=session_messages,
                text=text,
                current_message_id=current_message_id,
            )
        return self.model_api.send_message_with_session(
            message=text,
            session_messages=session_messages,
            current_message_id=current_message_id,
        )

    def _group_session_after_user_turn(
        self,
        *,
        group_id: str,
        user_id: str,
        content: str,
        image_urls,
        nickname,
        card,
        record_user: bool,
    ):
        """
        写入用户群消息（可选）并返回 (session_messages, session_id)。
        群统一会话时 session_id 为 None；独立会话时为 add_user_message / get_or_create 的 session_id。
        """
        session_id = None
        if record_user:
            if self.enable_group_conversation:
                self.session_manager.add_group_message(
                    user_id=user_id,
                    content=content,
                    group_id=group_id,
                    image_urls=image_urls or None,
                    nickname=nickname,
                    card=card,
                )
                session_messages = self.session_manager.get_group_conversation_context(group_id)
            else:
                session_id = self.session_manager.add_user_message(
                    user_id=user_id,
                    content=content,
                    group_id=group_id,
                    image_urls=image_urls or None,
                    session_type='group',
                    nickname=nickname,
                    card=card,
                )
                session_messages = self.session_manager.get_conversation_context(session_id)
        else:
            if self.enable_group_conversation:
                session_messages = self.session_manager.get_group_conversation_context(group_id)
            else:
                session_id = self.session_manager.get_or_create_session(user_id, group_id, 'group')
                session_messages = self.session_manager.get_conversation_context(session_id)
        return session_messages, session_id

    @staticmethod
    def _master_busy_content_in_session(session_messages: List[Dict[str, Any]], content: str) -> bool:
        """判断会话里是否已包含本次 @ 主人的那条用户正文，避免再拼进当前轮导致重复、模型只回忙。"""
        needle = (content or "").strip()
        if not needle:
            return False
        for msg in session_messages:
            if msg.get("role") != "user":
                continue
            hay = (msg.get("content") or "").strip()
            if hay == needle or needle in hay or hay in needle:
                return True
        return False

    def _append_group_assistant_message(
        self, group_id: str, session_id, at_user_id: str, reply_content: str
    ):
        if self.enable_group_conversation:
            self.session_manager.add_group_assistant_message(group_id, reply_content)
        else:
            sid = session_id or self.session_manager.get_or_create_session(at_user_id, group_id, 'group')
            self.session_manager.add_assistant_message(sid, at_user_id, reply_content)

    async def _send_group_model_reply_to_chat(
        self,
        group_id: str,
        at_user_id: str,
        reply_anchor_message_id,
        reply_content: str,
        emotion: str,
        add_sticker: bool,
        *,
        voice_log_prefix: str = "",
    ):
        """按 reply_mode 发送群聊模型回复（语音或图文段）；有消息 ID 时统一使用引用回复，否则 @。"""
        prefix = voice_log_prefix or ""

        if self.reply_mode == 'voice':
            try:
                _ = http_api.send_group_ai_record(group_id, self.voice_character, reply_content)
                try:
                    parsed = json.loads(_) if _ else {}
                except Exception:
                    parsed = {}
                if isinstance(parsed, dict) and (
                    (parsed.get('status') and str(parsed.get('status')).lower() != 'ok')
                    or (parsed.get('retcode') not in [None, 0])
                ):
                    logger.error(f"{prefix}发送AI语音返回失败: {_}")
                    await self.send_reply(
                        at_user_id,
                        f"❌ AI语音发送失败：请检查AI语音音色是否正确",
                        group_id,
                    )
            except Exception as e:
                logger.error(f"{prefix}发送AI语音失败: {e}", exc_info=True)
                await self.send_reply(
                    at_user_id,
                    "❌ AI语音发送失败，请稍后再试",
                    group_id,
                )
            return

        reply_message = []
        if reply_anchor_message_id:
            reply_message.append({
                "type": "reply",
                "data": {"id": str(reply_anchor_message_id)},
            })
        else:
            reply_message.append({
                "type": "at",
                "data": {"qq": str(at_user_id)},
            })
        reply_message.append({
            "type": "text",
            "data": {"text": reply_content},
        })
        await self.send_reply(
            at_user_id,
            group_id=group_id,
            segments=reply_message,
            add_sticker=add_sticker,
            emotion=emotion,
        )

    def _maybe_schedule_master_busy_auto_reply(
        self,
        message_segments,
        message_id,
        group_id,
        user_id,
        self_id,
        content: str,
        image_urls,
        nickname,
        card,
        already_in_session: bool,
    ):
        if not ENABLE_MASTER_BUSY_AUTO_REPLY or not message_id or not group_id:
            return
        if str(user_id) == str(self.master_user_id):
            return
        if self_id is not None and str(user_id) == str(self_id):
            return
        if not self._segments_contain_at_qq(message_segments, self.master_user_id, self_id):
            return
        key = f"{group_id}:{message_id}"
        if key in self._master_busy_tasks:
            return

        async def _wait_and_send():
            try:
                await asyncio.sleep(MASTER_BUSY_REPLY_TIMEOUT_SECONDS)
            except asyncio.CancelledError:
                return
            if self._master_busy_tasks.pop(key, None) is None:
                return
            try:
                await self._deliver_master_busy_model_reply(
                    group_id=group_id,
                    reply_to_message_id=message_id,
                    reply_target_user_id=user_id,
                    content=content,
                    image_urls=image_urls,
                    nickname=nickname,
                    card=card,
                    already_in_session=already_in_session,
                )
            except Exception as e:
                logger.error(f"主人在忙自动回复发送失败: {e}", exc_info=True)

        t = asyncio.create_task(_wait_and_send())
        self._master_busy_tasks[key] = t

    async def _deliver_master_busy_model_reply(
        self,
        group_id,
        reply_to_message_id,
        reply_target_user_id,
        content: str,
        image_urls,
        nickname,
        card,
        already_in_session: bool,
    ):
        """与正常群聊相同的大模型与会话流程，仅在用户消息末尾附加「主人在忙」说明提示。"""
        is_master = str(reply_target_user_id) == str(self.master_user_id)
        user_card = MASTER_USER_CARD if is_master else card
        current_msg_id = str(reply_to_message_id) if reply_to_message_id else None

        try:
            session_messages, session_id = self._group_session_after_user_turn(
                group_id=group_id,
                user_id=reply_target_user_id,
                content=content,
                image_urls=image_urls,
                nickname=nickname,
                card=user_card,
                record_user=not already_in_session,
            )
            # 人设里多处写「和主人对话」，模型易把当前阅读者当成主人；此处明确听众，避免对群友称呼「主人」
            audience_block = (
                "\n\n【听众（必遵）】本条回复会发给「刚才 @ 主人的那位群友」，阅读者不是 "
                f"{MASTER_USER_CARD}，禁止用「主人」称呼对方，用「你」或中性问候即可。"
                f"「主人」一词仅用于指代 {MASTER_USER_CARD}（例如说明他可能正忙、稍后才能看消息）。"
            )
            if self._master_busy_content_in_session(session_messages, content):
                message_for_model = audience_block + MASTER_BUSY_REPLY_HINT_IN_CONTEXT
            else:
                message_for_model = audience_block + (content or "") + MASTER_BUSY_REPLY_HINT
            reply_with_metadata = await asyncio.to_thread(
                self._invoke_chat_model,
                image_urls,
                session_messages,
                message_for_model,
                current_msg_id,
            )
            reply_content, emotion, _, add_sticker = self._parse_group_model_reply_metadata(
                reply_with_metadata
            )
            self._append_group_assistant_message(
                group_id, session_id, reply_target_user_id, reply_content
            )
            await self._send_group_model_reply_to_chat(
                group_id,
                str(reply_target_user_id),
                reply_to_message_id,
                reply_content,
                emotion,
                add_sticker,
                voice_log_prefix="主人在忙：",
            )
        except Exception as e:
            logger.error(f"主人在忙：大模型回复处理失败: {e}", exc_info=True)
            await self.send_reply(
                str(reply_target_user_id),
                group_id=group_id,
                segments=[
                    {"type": "reply", "data": {"id": str(reply_to_message_id)}},
                    {"type": "text", "data": {"text": MASTER_BUSY_REPLY_TEXT}},
                ],
            )

    async def handle_group_message(self, data):
        sender = data.get('sender', {})
        user_id = sender.get('user_id')
        group_id = data.get('group_id')
        if self.check_function_blacklist(str(user_id), str(group_id)):
            logger.info(f"黑名单用户{user_id} 群{group_id} 已拒绝")
            return
        async with _reply_anchor_scope(data.get('message_id')):
            await self._handle_group_message_scoped(data)

    async def _handle_group_message_scoped(self, data):
        # 使用新的触发词配置系统
        sender = data.get('sender', {})
        user_id = sender.get('user_id')
        group_id = data.get('group_id')
        self_id = data.get('self_id')
        content = ''
        image_urls = []
        image_names = []
        message_segments = data.get('message', [])
        if ENABLE_MASTER_BUSY_AUTO_REPLY and str(user_id) == str(self.master_user_id):
            self._cancel_master_busy_on_master_group_speech(group_id)
        replied_message_id = None
        replied_message_content = None
        
        # 提取消息内容和图片
        for seg in message_segments:
            if seg.get('type') == 'text':
                content += tl.strip_plain_at_mentions_from_text(seg.get('data', {}).get('text', ''))
            elif seg.get('type') == 'image':
                img_data = seg.get('data', {})
                # 必须存在 file 字段，否则报错并跳过
                img_file = img_data.get('file', '')
                if not img_file:
                    logger.warning("图片消息缺少 file 字段，已跳过该图片")
                    continue
                # 使用 url 字段获取，file 字段作为文件名
                img_url = img_data.get('url', '')
                if img_url:
                    image_urls.append(img_url)
                    image_names.append(img_file)
                else:
                    logger.warning(f"图片消息缺少 url 字段，无法获取  {img_file}")
            elif seg.get('type') == 'reply':
                # 处理回复消息（通过HTTP获取原始消息，支持非文本）
                replied_message_id = seg.get('data', {}).get('id')
                if replied_message_id:
                    # 传入群ID和主人ID，让函数内部处理@消息时获取群名片
                    rep_text, rep_imgs = tl.get_original_message_content(
                        str(replied_message_id), 
                        group_id=group_id, 
                        master_user_id=self.master_user_id
                    )
                    replied_message_content = rep_text
                    # 回复消息中的图片不计入当前消息的图片列表，避免日志误报 [图片]
                    if replied_message_content:
                        logger.debug(f"[群聊回复] 用户回复了消息 {replied_message_id}: {replied_message_content}")
            elif seg.get('type') == 'at':
                # 处理@消息（不包含@符号，只使用群名片或昵称）
                at_qq = seg.get('data', {}).get('qq', '')
                if at_qq and str(at_qq) != str(self_id):
                    # 如果@的不是机器人自己，获取群名片并添加到消息内容中
                    try:
                        # 如果@的是主人，直接使用主人群名片
                        if str(at_qq) == str(self.master_user_id):
                            content += f"{MASTER_USER_CARD} "
                        else:
                            member_info = http_api.get_group_member_info(group_id, at_qq)
                            if member_info:
                                # 优先使用群名片，其次使用昵称，最后使用QQ号
                                display_name = member_info.get('card') or member_info.get('nickname') or str(at_qq)
                                content += f"{display_name} "
                            else:
                                # 如果获取失败，使用QQ号
                                content += f"{at_qq} "
                    except Exception as e:
                        # 如果获取群成员信息失败，使用QQ号
                        logger.warning(f"获取群成员信息失败: {e}")
                        content += f"{at_qq} "
        
        # 保存当前消息内容（不包含被回复的消息内容），用于过滤检测
        current_content = content
        
        # 如果存在被回复的消息，将其内容附加到当前消息前（用于日志和记录）
        if replied_message_content:
            content = f"[回复消息: {tl.strip_plain_at_mentions_from_text(replied_message_content)}] {content}".strip()

        nickname = sender.get('card') or sender.get('nickname') or str(sender.get('user_id', ''))
        group_name = data.get('group_name', '')
        message_id = data.get('message_id')
        # 构建显示内容，如果有图片则添加占位符与文件名
        display_content = content
        if image_urls:
            name_part = f" ({', '.join(image_names)})" if image_names else ""
            display_content += f" [图片{name_part}]"
        if replied_message_id:
            display_content = f"[回复:{replied_message_id}] {display_content}"
        # 在日志中记录：群聊ID置于 [群聊:xxx]，消息ID置于其后并置于中括号
        group_tag = f"[群聊:{group_id}]" if group_id else "[群聊]"
        msg_tag = f"[消息:{message_id}]" if message_id else ""
        logger.info(f"{group_tag}{msg_tag} {group_name} {nickname}: {display_content}")

        # 检查是否为管理员群聊，只有管理员群聊才进行内容过滤
        is_admin_group = self.session_manager.db.is_admin_group(group_id)
        
        if is_admin_group:
            # 内容过滤检查（仅管理员群聊，跳过命令）
            # 只检测当前消息的内容，不包括被回复的消息内容
            # current_content 只包含当前消息内容，不包含被回复的消息内容
            if not tl.is_management_command(current_content):
                filter_result = self.content_filter.filter_content(
                    sender.get('user_id'), current_content, group_id
                )
                if not filter_result['allowed']:
                    await self.delete_message(data.get('message_id'))
                    logger.warning(f"内容被过滤: {filter_result['reason']}")
                    # 记录违规行为（记录完整内容，包含被回复的消息）
                    self.content_filter.record_violation(
                        sender.get('user_id'), group_id, content, 'banned_word', 
                        ','.join(filter_result['matched_words']), filter_result['severity']
                    )
                    
                    # 根据严重程度决定是否回复
                    if filter_result['severity'] == 'block':
                        http_api.set_group_ban(group_id, sender.get('user_id'), 180)
                        await self.send_reply(sender.get('user_id'), "消息包含敏感内容(180秒)，已被过滤喵~", group_id)
                    elif filter_result['severity'] == 'mute':
                        http_api.set_group_ban(group_id, sender.get('user_id'), 60)
                        await self.send_reply(sender.get('user_id'), "消息包含敏感内容(60秒)，已被过滤喵~", group_id)
                    elif filter_result['severity'] == 'warning':
                        await self.send_reply(sender.get('user_id'), "消息包含敏感内容，已被过滤,请注意喵~", group_id)
                    return
            
            # 图片违禁检测（仅管理员群聊，只检测当前消息的图片，不包括被回复消息中的图片）
            # extract_image_files_from_message 只从消息段中提取图片
            # 回复消息中的图片不会出现在消息段中，所以这里只会提取当前消息的图片
            image_files = tl.extract_image_files_from_message(data)
            for image_file in image_files:
                if image_file:
                    # 检查是否为违禁图
                    image_check = self.content_filter.check_banned_image(
                        image_file, sender.get('user_id'), group_id
                    )
                    
                    if image_check['is_banned']:
                        logger.warning(f"检测到违禁图片: {image_file}, 原因: {image_check['reason']}")
                        
                        # 记录图片违规行为
                        self.content_filter.record_image_violation(
                            sender.get('user_id'), group_id, image_file,
                            image_check['reason'], image_check['severity']
                        )
                        
                        # 撤回消息
                        await self.delete_message(data.get('message_id'))
                        
                        # 根据严重程度发送相应回复
                        if image_check['severity'] == 'block':
                            await self.send_reply(sender.get('user_id'), 
                                "检测到违禁图片，消息已撤回！请遵守群规喵~", group_id)
                        elif image_check['severity'] == 'mute':
                            await self.send_reply(sender.get('user_id'), 
                                "图片内容不当，消息已撤回，请注意喵~", group_id)
                        else:
                            await self.send_reply(sender.get('user_id'), 
                                "图片内容需要审核，消息已撤回喵~", group_id)
                        
                        return  # 撤回后直接返回，不继续处理
        
        # 缓存图片（即使不触发对话也缓存）
        if image_urls and message_id:
            for img_src, img_name in zip(image_urls, image_names):
                img_b64 = tl.fetch_image_base64(img_src)
                if img_b64:
                    cache_image_file(img_name or '', img_b64)

        trigger_results = self.trigger_config.should_trigger(message_segments, content, self_id, sender.get('user_id'))
        text_cmd = (current_content or '').strip()
        allow_cmds = ['/botmute']
        self_muted_block = getattr(self, 'self_muted', False) and not (
            text_cmd.startswith('/') and text_cmd.split()[0].lower() in allow_cmds
        )
        already_in_session = trigger_results['should_trigger'] and not self_muted_block
        self._maybe_schedule_master_busy_auto_reply(
            message_segments,
            message_id,
            group_id,
            user_id,
            self_id,
            content=content,
            image_urls=image_urls,
            nickname=sender.get('nickname'),
            card=sender.get('card'),
            already_in_session=already_in_session,
        )

        if self_muted_block:
            return

        # 检查触发条件（与上方 trigger_results 共用）
        
        # 处理会话管理命令（不@也能触发，但只对特定用户生效）
        if trigger_results['command_trigger']:
            await self.handle_session_command(sender.get('user_id'), content, nickname, group_id, data)
            return
        
        
        # 检查是否应该触发机器人回复
        if trigger_results['should_trigger']:
            is_master = str(sender.get('user_id')) == self.master_user_id
            user_card = MASTER_USER_CARD if is_master else sender.get('card')

            session_messages, session_id = self._group_session_after_user_turn(
                group_id=group_id,
                user_id=sender.get('user_id'),
                content=content,
                image_urls=image_urls,
                nickname=sender.get('nickname'),
                card=user_card,
                record_user=True,
            )

            try:
                current_msg_id = str(message_id) if message_id else None
                reply_with_metadata = self._invoke_chat_model(
                    image_urls,
                    session_messages,
                    content,
                    current_msg_id,
                )
                reply_content, emotion, _, add_sticker = self._parse_group_model_reply_metadata(
                    reply_with_metadata
                )
                self._append_group_assistant_message(
                    group_id, session_id, sender.get('user_id'), reply_content
                )
                await self._send_group_model_reply_to_chat(
                    group_id,
                    sender.get('user_id'),
                    message_id,
                    reply_content,
                    emotion,
                    add_sticker,
                )
            except Exception as e:
                logger.error(f"处理群聊消息时出错: {e}", exc_info=True)
                await self.send_reply(
                    sender.get('user_id'),
                    "抱歉，我现在有点忙，请稍后再试喵~",
                    group_id=group_id,
                )
    
    def check_permission(self, user_id: str, permission: str) -> bool:
        """
        检查用户权限
        
        Args:
            user_id: 用户ID
            permission: 权限类型
                - 'master': 主人权限（所有权限）
                - 'admin': 管理员权限（违禁词、禁言等）
                - 'word': 违禁词管理
                - 'ban': 禁言管理
                - 'blacklist': 黑名单管理
                - 'banned': 违禁图片管理
        
        Returns:
            bool: 是否有权限
        """
        user_level = self.db.get_user_level(str(user_id))
        
        # 主人拥有所有权限
        if user_level == 'master':
            return True
        
        # 管理员权限检查
        if permission in ['admin', 'word', 'ban', 'blacklist', 'banned']:
            return user_level == 'admin'
        
        # 其他权限默认拒绝
        return False
    
    def get_permission_denied_message(self, permission: str) -> str:
        """
        获取权限不足的提示信息
        
        Args:
            permission: 权限类型
        
        Returns:
            str: 权限不足的提示信息
        """
        if permission == 'master':
            return '❌ 权限不足，此操作需要主人权限\n💡 使用 /help permission 查看权限说明'
        else:
            return '❌ 权限不足，此操作需要管理员或主人权限\n💡 使用 /help permission 查看权限说明'
    
    def check_function_blacklist(self, user_id: str, group_id: str = None) -> bool:
        """
        检查用户是否在功能黑名单中（用于禁用功能）
        先检查全局黑名单，再检查群聊黑名单（如果提供了 group_id）
        
        Args:
            user_id: 用户ID
            group_id: 群聊ID（可选，如果提供则也会检查群聊黑名单）
        
        Returns:
            bool: 如果用户在功能黑名单中返回True，否则返回False
        """
        return self.content_filter.check_function_blacklist(str(user_id), str(group_id) if group_id else None)
    
    def check_account_blacklist(self, user_id: str, group_id: str = None) -> bool:
        """
        检查用户是否在账号黑名单中（用于拒绝加群和好友申请）
        
        Args:
            user_id: 用户ID
            group_id: 群聊ID（可选）
        
        Returns:
            bool: 如果用户在账号黑名单中返回True，否则返回False
        """
        return self.content_filter.check_account_blacklist(str(user_id), str(group_id) if group_id else None)

    async def _ensure_permission(self, user_id: str, group_id, permission: str) -> bool:
        if self.check_permission(user_id, permission):
            return True
        await self.send_reply(user_id, self.get_permission_denied_message(permission), group_id)
        return False

    async def _cmd_sessions(self, user_id: str, parts: List[str], group_id: str = None):
        if len(parts) > 1:
            sub_cmd = parts[1].lower()
            if sub_cmd == 'clear':
                await self.handle_cleanup_session_command(user_id, parts, group_id)
            elif sub_cmd == 'context':
                await self.handle_sessions_context_command(user_id, group_id)
            else:
                await self.send_reply(
                    user_id,
                    "用法：/sessions [clear [all] | context]\n示例：/sessions context",
                    group_id,
                )
            return
        sessions = self.session_manager.get_user_sessions(user_id, 5)
        if sessions:
            session_list = "📋 最近的会话：\n"
            for i, session in enumerate(sessions, 1):
                session_type = "群聊" if session['group_id'] else "私聊"
                session_list += f"{i}. {session_type} - {session['message_count']}条消息\n"
        else:
            session_list = "没有找到会话记录喵~"
        await self.send_reply(user_id, session_list, group_id)

    async def _cmd_voices(self, user_id: str, parts: List[str], group_id: str = None):
        if not await self._ensure_permission(user_id, group_id, 'master'):
            return
        if len(parts) >= 2 and parts[1].lower() == 'set':
            if len(parts) < 3:
                await self.send_reply(
                    user_id,
                    f"用法：/voices set <音色名>\n当前音色：{self.voice_character}",
                    group_id,
                )
                return
            self.voice_character = ' '.join(parts[2:])
            await self.send_reply(
                user_id, f"✅ 已切换AI语音音色为：{self.voice_character}", group_id
            )
            return
        if len(parts) >= 2 and parts[1].lower() in ('current', 'status'):
            await self.send_reply(
                user_id,
                f"当前AI语音音色：{self.voice_character}\n"
                f"用法：/voices set <音色名>，发送 /voices 查看可用列表",
                group_id,
            )
            return
        try:
            chat_type = 1 if group_id else 0
            gid = int(group_id) if group_id else 0
            text = http_api.get_ai_characters(group_id=gid, chat_type=chat_type)
            await self.send_reply(user_id, text or '（空响应）', group_id)
        except Exception as e:
            logger.error(f"获取AI音色失败: {e}", exc_info=True)
            await self.send_reply(user_id, "❌ 获取AI音色失败，请稍后再试", group_id)

    async def _cmd_replymode(self, user_id: str, parts: List[str], group_id: str = None):
        if not await self._ensure_permission(user_id, group_id, 'master'):
            return
        mode = parts[1].lower() if len(parts) > 1 else ''
        if mode not in ['text', 'voice']:
            await self.send_reply(user_id, "用法：/replymode text|voice", group_id)
            return
        self.reply_mode = mode
        await self.send_reply(user_id, f"✅ 已切换回复模式为：{mode}", group_id)

    async def _cmd_gsearch(self, user_id: str, parts: List[str], group_id: str = None):
        try:
            if len(parts) < 2:
                await self.send_reply(user_id, "用法：/gsearch <关键词> [群号] [条数]", group_id)
                return
            keyword = parts[1]
            target_group_id = group_id
            count = 100
            if len(parts) >= 3:
                if parts[2].isdigit() and len(parts[2]) >= 5:
                    target_group_id = parts[2]
                elif parts[2].isdigit():
                    count = max(10, min(int(parts[2]), 200))
            if len(parts) >= 4 and parts[3].isdigit():
                count = max(10, min(int(parts[3]), 200))
            if not target_group_id:
                await self.send_reply(
                    user_id, "请在群聊中使用或显式提供群号：/gsearch 关键词 群号 [条数]", group_id
                )
                return
            response = http_api.get_group_msg_history(target_group_id, count=count)
            messages = response.get('data', {}).get('messages', [])
            matches = []
            for msg in messages:
                sender = msg.get('sender', {})
                nickname = sender.get('card') or sender.get('nickname') or str(sender.get('user_id', ''))
                content = tl.text_from_segments(msg.get('message', []))
                if content and (keyword.lower() in content.lower()):
                    matches.append(f"[{nickname}] {content}")
            if not matches:
                result_text = f"🔍 未在最近{count}条中找到包含『{keyword}』的消息"
            else:
                show = matches[:20]
                result_text = "🔍 关键词匹配（最多显示20条）：\n" + "\n".join(show)
                if len(matches) > 20:
                    result_text += f"\n... 还有 {len(matches)-20} 条未显示"
            await self.send_reply(user_id, result_text, group_id)
        except Exception as e:
            logger.error(f"群聊搜索失败: {e}", exc_info=True)
            await self.send_reply(user_id, "❌ 搜索失败，请稍后再试喵~", group_id)

    async def _cmd_summary(self, user_id: str, parts: List[str], group_id: str = None):
        try:
            target_group_id = group_id
            count = SUMMARY_MAX_CONTEXT_LENGTH
            if len(parts) > 1:
                if parts[1].isdigit() and len(parts[1]) >= 5:
                    target_group_id = parts[1]
                    if len(parts) > 2 and parts[2].isdigit():
                        count = max(1, min(int(parts[2]), 100))
                elif parts[1].isdigit():
                    count = max(1, min(int(parts[1]), 100))
            if not target_group_id:
                await self.send_reply(
                    user_id, "用法：/summary [群号] [条数]\n示例：/summary 123456789 50", group_id
                )
                return
            await self.send_reply(user_id, "⏳ 正在总结消息，请稍候喵~", group_id)

            async def process_summary():
                try:
                    response = http_api.get_group_msg_history(target_group_id, count=count)
                    history_message = tl.extract_group_messages_for_summary(response)
                    model_response = self.model_api.summarize_group_messages(history_message)
                    await self.send_reply(
                        user_id,
                        group_id=group_id,
                        segments=[{"type": "text", "data": {"text": model_response}}],
                    )
                except (websockets.ConnectionClosed, websockets.ConnectionClosedError) as e:
                    logger.warning(f"总结命令执行时连接已关闭: {e}")
                except Exception as e:
                    logger.error(f"总结命令失败: {e}", exc_info=True)
                    try:
                        await self.send_reply(user_id, "❌ 总结失败，请稍后再试喵~", group_id)
                    except (websockets.ConnectionClosed, websockets.ConnectionClosedError):
                        logger.warning("发送错误消息时连接已关闭，跳过发送")

            asyncio.create_task(process_summary())
        except Exception as e:
            logger.error(f"总结命令初始化失败: {e}", exc_info=True)
            try:
                await self.send_reply(user_id, "❌ 总结命令初始化失败，请稍后再试喵~", group_id)
            except (websockets.ConnectionClosed, websockets.ConnectionClosedError):
                logger.warning("发送错误消息时连接已关闭，跳过发送")

    async def _cmd_donate(self, user_id: str, group_id: str = None):
        current_dir = os.path.dirname(os.path.abspath(__file__))
        image_path = os.path.join(current_dir, "images", "WeChatPay.jpg")
        if not os.path.exists(image_path):
            logger.error(f"打赏图片文件不存在: {image_path}")
            await self.send_reply(user_id, "❌ 打赏图片文件不存在，请联系管理员喵~", group_id)
            return
        try:
            with open(image_path, 'rb') as f:
                b64 = base64.b64encode(f.read()).decode('ascii')
            file_value = f"base64://{b64}"
        except Exception as e:
            logger.error(f"读取打赏图片失败: {e}", exc_info=True)
            await self.send_reply(user_id, "❌ 打赏图片读取失败，请稍后再试喵~", group_id)
            return
        msg_payload = [
            {"type": "image", "data": {"file": file_value, "summary": "[图片]"}},
            {"type": "text", "data": {"text": "\n💝 感谢打赏喵~"}},
        ]
        await self.send_reply(user_id, group_id=group_id, segments=msg_payload)

    async def _cmd_draw(self, user_id: str, command: str, parts: List[str], group_id: str = None):
        if len(parts) < 2:
            await self.send_reply(user_id, "使用方法：/draw <提示词>", group_id)
            return
        prompt = command[len('/draw'):].strip()
        if not prompt:
            await self.send_reply(user_id, "请提供提示词，例如：/draw 可爱猫娘头像，二次元", group_id)
            return
        image_result = self.model_api.generate_image(prompt)
        if isinstance(image_result, str) and (
            image_result.startswith("http://") or image_result.startswith("https://")
        ):
            await self.send_reply(
                user_id,
                group_id=group_id,
                segments=[{"type": "image", "data": {"file": image_result, "summary": "[图片]"}}],
            )
        else:
            await self.send_reply(user_id, f"❌ 生成图片失败：{image_result}", group_id)

    async def _cmd_violations(self, user_id: str, parts: List[str], group_id: str = None):
        target_user = parts[1] if len(parts) > 1 else None
        violations = self.content_filter.get_violations(target_user, group_id, 50)
        if violations:
            if target_user:
                title = f"📋 违规记录（用户: {target_user}）：\n"
            else:
                scope = f"群 {group_id}" if group_id else "全部范围"
                title = f"📋 违规记录（所有人，{scope}）：\n"
            lines = []
            for i, v in enumerate(violations[:20], 1):
                user_part = f"用户:{v.get('user_id','?')} " if not target_user else ""
                time_part = f" 时间:{v.get('created_at','')}" if v.get('created_at') else ""
                lines.append(f"{i}. {user_part}[{v['violation_type']}] {v['content']}{time_part}")
            violation_text = title + "\n".join(lines)
            if len(violations) > 20:
                violation_text += f"\n... 还有 {len(violations)-20} 条未显示"
        else:
            violation_text = "没有找到违规记录喵~"
        await self.send_reply(user_id, violation_text, group_id)

    async def _cmd_recall(self, user_id: str, parts: List[str], group_id: str = None):
        if len(parts) < 2:
            target_user = None
            target_group = group_id
            recalls = self.db.get_recall_records(target_user, target_group, 20)
            if recalls:
                recall_text = f"📋 撤回记录（群组: {target_group or '私聊'}）：\n"
                for i, r in enumerate(recalls[:10], 1):
                    recall_text += f"{i}. 用户: {r['user_id']}, 消息ID: {r['message_id']}\n"
                    recall_text += f"   内容: {r['content']}\n"
                    recall_text += f"   时间: {r['created_at']}\n\n"
            else:
                recall_text = "没有找到撤回记录喵~"
            await self.send_reply(user_id, recall_text, group_id)
            return
        action = parts[1].lower()
        if action in ('msg', 'message'):
            if len(parts) < 3:
                await self.send_reply(user_id, "使用方法：/recall msg <消息ID>", group_id)
                return
            message_id = parts[2]
            recall_info = self.session_manager.db.get_recall_by_message_id(message_id)
            if recall_info:
                recall_text = "📋 撤回消息详情：\n"
                recall_text += f"消息ID: {message_id}\n"
                recall_text += f"用户ID: {recall_info['user_id']}\n"
                recall_text += f"群组ID: {recall_info['group_id'] or '私聊'}\n"
                recall_text += f"撤回时间: {recall_info['created_at']}\n"
                recall_text += f"原始内容: {recall_info['content']}"
            else:
                recall_text = f"未找到消息ID {message_id} 的撤回记录喵~"
            await self.send_reply(user_id, recall_text, group_id)
        elif action == 'user':
            if len(parts) < 3:
                await self.send_reply(user_id, "使用方法：/recall user <用户ID>", group_id)
                return
            target_user = parts[2]
            target_group = group_id
            recalls = self.db.get_recall_records(target_user, target_group, 20)
            if recalls:
                recall_text = f"📋 撤回记录（用户: {target_user}, 群组: {target_group or '私聊'}）：\n"
                for i, r in enumerate(recalls[:10], 1):
                    recall_text += f"{i}. 用户: {r['user_id']}, 消息ID: {r['message_id']}\n"
                    recall_text += f"   内容: {r['content']}\n"
                    recall_text += f"   时间: {r['created_at']}\n\n"
            else:
                recall_text = "没有找到撤回记录喵~"
            await self.send_reply(user_id, recall_text, group_id)
        else:
            await self.send_reply(user_id, "使用方法：/recall [msg <消息ID>|user <用户ID>]", group_id)

    async def _cmd_filter_stats(self, user_id: str, parts: List[str], group_id: str = None):
        if len(parts) > 1 and parts[1] == 'stats':
            stats = self.content_filter.get_filter_stats()
            stats_text = f"""📊 过滤统计：
黑名单用户：{stats['blacklist_count']}人
违禁词数量：{stats['banned_words_count']}个
总违规记录：{stats['total_violations']}条
今日违规：{stats['today_violations']}条"""
            await self.send_reply(user_id, stats_text, group_id)
        else:
            await self.send_reply(user_id, "使用 /filter stats 查看统计信息", group_id)

    async def _cmd_push(self, user_id: str, parts: List[str], group_id: str = None):
        if len(parts) < 2:
            return
        if not await self._ensure_permission(user_id, group_id, 'master'):
            return
        sub_cmd = parts[1].lower()
        if sub_cmd == 'delete' and len(parts) > 2:
            delete_type = parts[2].lower()
            if delete_type == 'cache':
                await self.handle_push_delete_command(user_id, group_id)
            elif delete_type == 'logs':
                await self.handle_cleanup_logs_command(user_id, parts, group_id)
            else:
                await self.send_reply(
                    user_id,
                    "❌ 未知的删除类型，使用 /push delete cache 清空缓存 或 /push delete logs [天数] 清理日志",
                    group_id,
                )
        elif sub_cmd == 'delete':
            await self.send_reply(
                user_id, "❌ 请指定删除类型：/push delete cache 或 /push delete logs [天数]", group_id
            )
        elif sub_cmd == 'cookie':
            await self.handle_push_cookie_command(user_id, parts, group_id)
        else:
            await self.send_reply(
                user_id,
                "❌ 未知的子命令，使用 /push delete cache 清空缓存、/push delete logs [天数] 清理日志 或 /push cookie <cookie值> 更新Cookie",
                group_id,
            )

    async def _cmd_pull(self, user_id: str, parts: List[str], group_id: str = None):
        if len(parts) < 2:
            return
        if not await self._ensure_permission(user_id, group_id, 'master'):
            return
        sub_cmd = parts[1].lower()
        if sub_cmd == 'logs':
            date_param = parts[2] if len(parts) > 2 else None
            await self.handle_pull_logs_command(user_id, date_param, group_id)
        elif sub_cmd == 'message':
            if len(parts) < 3:
                await self.send_reply(user_id, "❌ 请提供消息ID，格式：/pull message [消息ID]", group_id)
                return
            await self.handle_pull_message_command(user_id, parts[2], group_id)
        elif sub_cmd == 'image':
            if len(parts) < 3:
                await self.send_reply(user_id, "❌ 请提供文件名，格式：/pull image [文件名]", group_id)
                return
            await self.handle_pull_image_command(user_id, parts[2], group_id)
        else:
            await self.send_reply(user_id, "❌ 未知的子命令，使用 /pull logs /pull message 或 /pull image", group_id)

    async def _cmd_stats(self, user_id: str, group_id: str = None):
        stats = self.session_manager.get_session_stats(user_id)
        stats_text = f"""📊 会话统计：
总会话数：{stats['total_sessions']}
活跃会话：{stats['active_sessions']}
总消息数：{stats['total_messages']}
最后活跃：{stats['last_active'] or '无'}"""
        await self.send_reply(user_id, stats_text, group_id)

    async def _cmd_botmute(self, user_id: str, parts: List[str], group_id: str = None):
        if not await self._ensure_permission(user_id, group_id, 'master'):
            return
        mode = parts[1].lower() if len(parts) > 1 else ''
        turn_on = mode == 'on'
        turn_off = mode == 'off'
        if not (turn_on or turn_off):
            await self.send_reply(user_id, "用法：/botmute on|off", group_id)
            return
        if turn_on:
            self.self_muted = True
            await self.send_reply(user_id, "🔇 已开启自我禁言：除了解禁命令外不再响应", group_id)
        else:
            self.self_muted = False
            await self.send_reply(user_id, "🔔 已关闭自我禁言，恢复正常响应", group_id)

    async def _cmd_blacklist(self, user_id: str, parts: List[str], group_id: str = None, data: dict = None):
        if not await self._ensure_permission(user_id, group_id, 'blacklist'):
            return
        await self.handle_blacklist_command(user_id, parts, group_id, data)

    async def _cmd_word(self, user_id: str, parts: List[str], group_id: str = None):
        if not await self._ensure_permission(user_id, group_id, 'word'):
            return
        await self.handle_word_command(user_id, parts, group_id)

    async def _cmd_trigger(self, user_id: str, parts: List[str], group_id: str = None):
        if not await self._ensure_permission(user_id, group_id, 'master'):
            return
        await self.handle_trigger_command(user_id, parts, group_id)

    async def _cmd_group(self, user_id: str, parts: List[str], group_id: str = None):
        if not await self._ensure_permission(user_id, group_id, 'master'):
            return
        await self.handle_group_command(user_id, parts, group_id)

    async def _cmd_banned(self, user_id: str, parts: List[str], group_id: str = None, data: dict = None):
        if not await self._ensure_permission(user_id, group_id, 'banned'):
            return
        await self.handle_banned_image_command(user_id, parts, group_id, data)

    async def _cmd_admin(self, user_id: str, parts: List[str], group_id: str = None):
        if not await self._ensure_permission(user_id, group_id, 'master'):
            return
        await self.handle_admin_group_command(user_id, parts, group_id)

    async def _cmd_mute(self, user_id: str, parts: List[str], group_id: str = None, data: dict = None):
        is_self_mute = False
        if len(parts) > 1:
            target_token = parts[1]
            is_self_mute = (target_token.lower() == 'me') or (target_token == str(user_id))
        if not is_self_mute and not await self._ensure_permission(user_id, group_id, 'ban'):
            return
        await self.handle_mute_command(user_id, parts, group_id, data)

    async def _cmd_unmute(self, user_id: str, parts: List[str], group_id: str = None, data: dict = None):
        if not await self._ensure_permission(user_id, group_id, 'ban'):
            return
        await self.handle_unmute_command(user_id, parts, group_id, data)

    async def _cmd_manager(self, user_id: str, parts: List[str], group_id: str = None, data: dict = None):
        if not await self._ensure_permission(user_id, group_id, 'master'):
            return
        await self.handle_manager_command(user_id, parts, group_id, data)

    async def _cmd_friend(self, user_id: str, parts: List[str], group_id: str = None):
        if not await self._ensure_permission(user_id, group_id, 'master'):
            return
        await self.handle_friend_command(user_id, parts, group_id)

    async def _cmd_gift(self, user_id: str, parts: List[str], group_id: str = None):
        if not gift_bot_available():
            await self.send_reply(user_id, "❌ 礼包功能未开启。", group_id)
            return
        await self.handle_gift_command(user_id, parts, group_id)

    async def _cmd_music(self, user_id: str, parts: List[str], group_id: str = None):
        await self.handle_music_command(user_id, parts, group_id)

    async def _dispatch_session_command(
        self, cmd: str, user_id: str, command: str, parts: List[str], group_id, data: dict
    ) -> bool:
        """已知命令返回 True；未知命令返回 False（由上层决定是否静默忽略）。"""
        if cmd in ('/recall', '/recalls'):
            recall_parts = ['/recall'] + parts[1:] if cmd == '/recalls' else parts
            await self._cmd_recall(user_id, recall_parts, group_id)
            return True

        routes = {
            '/help': lambda: self.handle_help_command(user_id, parts, group_id),
            '/botmute': lambda: self._cmd_botmute(user_id, parts, group_id),
            '/sessions': lambda: self._cmd_sessions(user_id, parts, group_id),
            '/stats': lambda: self._cmd_stats(user_id, group_id),
            '/voices': lambda: self._cmd_voices(user_id, parts, group_id),
            '/replymode': lambda: self._cmd_replymode(user_id, parts, group_id),
            '/gsearch': lambda: self._cmd_gsearch(user_id, parts, group_id),
            '/summary': lambda: self._cmd_summary(user_id, parts, group_id),
            '/donate': lambda: self._cmd_donate(user_id, group_id),
            '/draw': lambda: self._cmd_draw(user_id, command, parts, group_id),
            '/blacklist': lambda: self._cmd_blacklist(user_id, parts, group_id, data),
            '/word': lambda: self._cmd_word(user_id, parts, group_id),
            '/violations': lambda: self._cmd_violations(user_id, parts, group_id),
            '/filter': lambda: self._cmd_filter_stats(user_id, parts, group_id),
            '/trigger': lambda: self._cmd_trigger(user_id, parts, group_id),
            '/group': lambda: self._cmd_group(user_id, parts, group_id),
            '/banned': lambda: self._cmd_banned(user_id, parts, group_id, data),
            '/admin': lambda: self._cmd_admin(user_id, parts, group_id),
            '/mute': lambda: self._cmd_mute(user_id, parts, group_id, data),
            '/unmute': lambda: self._cmd_unmute(user_id, parts, group_id, data),
            '/manager': lambda: self._cmd_manager(user_id, parts, group_id, data),
            '/friend': lambda: self._cmd_friend(user_id, parts, group_id),
            '/gift': lambda: self._cmd_gift(user_id, parts, group_id),
            '/music': lambda: self._cmd_music(user_id, parts, group_id),
            '/push': lambda: self._cmd_push(user_id, parts, group_id),
            '/pull': lambda: self._cmd_pull(user_id, parts, group_id),
        }
        fn = routes.get(cmd)
        if fn is None:
            return False
        await fn()
        return True

    async def handle_session_command(self, user_id: str, command: str, nickname: str, group_id: str = None, data: dict = None):
        """处理会话管理命令"""
        # 检查黑名单（黑名单用户禁用所有功能）
        if self.check_function_blacklist(str(user_id), str(group_id) if group_id else None):
            logger.info(f"黑名单用户{user_id} 命令已拒绝")
            await self.send_reply(user_id, "❌ 您已被加入黑名单，无法使用此功能", group_id)
            return
        
        try:
            parts = command.split()
            cmd = parts[0].lower()

            # 自我禁言状态下，仅允许处理解禁命令
            if getattr(self, 'self_muted', False) and cmd not in ['/botmute']:
                return

            if not await self._dispatch_session_command(cmd, user_id, command, parts, group_id, data):
                if command.startswith('/'):
                    return
                
        except (websockets.ConnectionClosed, websockets.ConnectionClosedError) as e:
            logger.warning(f"处理会话命令时连接已关闭: {e}")
            # 连接已关闭，不再尝试发送错误消息
        except Exception as e:
            logger.error(f"处理会话命令时出错: {e}", exc_info=True)
            try:
                await self.send_reply(user_id, "命令处理出错，请稍后再试喵~", group_id)
            except (websockets.ConnectionClosed, websockets.ConnectionClosedError):
                logger.warning("发送错误消息时连接已关闭，跳过发送")
    
    
    async def delete_message(self, message_id: int):
        """撤回消息"""
        try:
            delete_payload = {
                "action": "delete_msg",
                "params": {
                    "message_id": message_id
                }
            }
            await self.send(delete_payload)
            logger.info(f"撤回消息: ID{message_id}")
        except Exception as e:
            logger.error(f"撤回消息失败: {e}", exc_info=True)
    
    async def send_reply(
        self,
        user_id: str,
        message: str = "",
        group_id: str = None,
        segments: list = None,
        add_sticker: bool = False,
        emotion: str = 'happy',
        reply_to_message_id=_SEND_REPLY_ANCHOR_AUTO,
    ):
        """发送回复。群/私聊在存在入站 message_id 上下文（或显式 reply_to_message_id）时优先使用引用回复。"""
        if reply_to_message_id is _SEND_REPLY_ANCHOR_AUTO:
            anchor = _REPLY_ANCHOR_MSG_ID.get()
        elif reply_to_message_id is None:
            anchor = None
        else:
            anchor = str(reply_to_message_id)
        try:
            if segments is not None:
                out = self._segments_with_reply_anchor(segments, anchor)
                if group_id:
                    payload = {
                        "action": "send_group_msg",
                        "params": {"group_id": group_id, "message": out},
                    }
                else:
                    payload = {
                        "action": "send_private_msg",
                        "params": {"user_id": user_id, "message": out},
                    }
                await self.send(payload)
                if add_sticker:
                    await self._send_random_sticker(user_id=user_id, group_id=group_id, emotion=emotion)
                return

            if group_id:
                if anchor:
                    text_segments = [
                        {"type": "reply", "data": {"id": str(anchor)}},
                        {"type": "text", "data": {"text": message}},
                    ]
                else:
                    text_segments = [
                        {"type": "at", "data": {"qq": user_id}},
                        {"type": "text", "data": {"text": message}},
                    ]
                text_reply = {
                    "action": "send_group_msg",
                    "params": {"group_id": group_id, "message": text_segments},
                }
                await self.send(text_reply)
                if add_sticker:
                    await self._send_random_sticker(user_id=user_id, group_id=group_id, emotion=emotion)
            else:
                if anchor:
                    text_reply = {
                        "action": "send_private_msg",
                        "params": {
                            "user_id": user_id,
                            "message": [
                                {"type": "reply", "data": {"id": str(anchor)}},
                                {"type": "text", "data": {"text": message}},
                            ],
                        },
                    }
                else:
                    text_reply = {
                        "action": "send_private_msg",
                        "params": {"user_id": user_id, "message": message},
                    }
                await self.send(text_reply)
                if add_sticker:
                    await self._send_random_sticker(user_id=user_id, group_id=group_id, emotion=emotion)
        except (websockets.ConnectionClosed, websockets.ConnectionClosedError) as e:
            logger.warning(f"发送回复时连接已关闭，跳过发送: {e}")
            # 连接已关闭，不再尝试发送，避免错误传播
            return
        except Exception as e:
            logger.error(f"发送回复时出错: {e}", exc_info=True)
            # 其他错误也记录但不抛出，避免影响主流程

    async def _send_random_sticker(self, user_id: str, group_id: str = None, emotion: str = 'happy'):
        """根据情绪从表情包目录中随机选取一张表情包，单独发送一条图片消息。
        
        表情包命名规则：
        - 基础格式：{emotion}.png（如 happy.png, angry.png）
        - 带序号格式：{emotion}{数字}.png（如 happy1.png, happy2.png）
        
        注意：现在由大模型决定是否调用此方法，不再使用概率控制
        """
        try:
            # 验证情绪类型，确保安全
            valid_emotions = ['happy', 'angry', 'sad', 'puzzled', 'laugh', 'scared']
            if emotion not in valid_emotions:
                emotion = 'happy'
            
            # 表情包目录
            base_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "images", "stickers")
            if not os.path.isdir(base_dir):
                return
            
            # 匹配以情绪名开头的文件（支持带序号）
            # 格式：{emotion}.png 或 {emotion}{数字}.png
            emotion_pattern = re.compile(rf'^{re.escape(emotion)}(\d+)?\.(png|jpg|jpeg|gif|webp)$', re.IGNORECASE)
            matching_files = []
            
            for filename in os.listdir(base_dir):
                if emotion_pattern.match(filename):
                    matching_files.append(filename)
            
            if not matching_files:
                return
            
            # 随机选择一个匹配的文件
            pick = random.choice(matching_files)
            file_path = os.path.join(base_dir, pick)
            # 将图片编码为 base64:// 发送
            with open(file_path, 'rb') as f:
                b64 = base64.b64encode(f.read()).decode('ascii')
            file_value = f"base64://{b64}"
            img_segment = [{"type": "image", "data": {"file": file_value, "summary": "[表情]"}}]
            if group_id:
                payload = {
                    "action": "send_group_msg",
                    "params": {"group_id": group_id, "message": img_segment}
                }
            else:
                payload = {
                    "action": "send_private_msg",
                    "params": {"user_id": user_id, "message": img_segment}
                }
            # 只记录文件名，不输出 base64 数据
            logger.debug(f"发送随机贴纸: {pick} (目标: {'群' + str(group_id) if group_id else '私聊' + str(user_id)})")
            await self.send(payload)
        except Exception as e:
            logger.debug(f"发送随机贴纸失败: {e}")
    
    async def handle_notice_message(self, data):
        """处理通知消息（如撤回消息、戳一戳等）"""
        notice_type = data.get('notice_type')
        
        if notice_type == 'group_recall':
            await self.handle_group_recall(data)
        elif notice_type == 'friend_recall':
            await self.handle_friend_recall(data)
        elif notice_type == 'notify':
            # 处理戳一戳等通知
            sub_type = data.get('sub_type')
            if sub_type == 'poke':
                await self.handle_poke(data)
        elif notice_type == 'group_increase':
            await self.handle_group_increase(data)
        elif notice_type == 'group_decrease':
            await self.handle_group_decrease(data)
        else:
            logger.warning(f"未处理的通知类型: {notice_type}")
    
    async def handle_group_recall(self, data):
        """处理群聊撤回消息"""
        group_id = data.get('group_id')
        user_id = data.get('user_id')
        operator_id = data.get('operator_id')
        message_id = data.get('message_id')
        
        # 从缓存中获取原始消息内容
        cached_message = self.db.get_message_content_by_id(str(message_id))
        original_content = cached_message if cached_message else None
        
        # 记录撤回行为到数据库
        self.db.record_recall_action(user_id, group_id, 'group', operator_id, message_id, original_content)
        
        logger.info(f"[群聊撤回] 群{group_id} 用户{user_id} 消息{message_id}")
    
    async def handle_friend_recall(self, data):
        """处理私聊撤回消息"""
        user_id = data.get('user_id')
        message_id = data.get('message_id')
        
        # 从缓存中获取原始消息内容
        cached_message = self.db.get_message_content_by_id(str(message_id))
        original_content = cached_message if cached_message else None
        
        # 记录撤回行为到数据库
        self.db.record_recall_action(user_id, None, 'private', user_id, message_id, original_content)
        
        logger.info(f"[私聊撤回] 用户{user_id} 消息{message_id}")
    
    async def handle_poke(self, data):
        """处理戳一戳通知"""
        try:
            sub_type = data.get('sub_type')
            target_id = data.get('target_id')  # 被戳的目标ID
            user_id = data.get('user_id')      # 戳人的用户ID
            group_id = data.get('group_id')    # 群ID（如果是群聊戳一戳）
            self_id = data.get('self_id')      # 机器人自己的ID
            
            logger.info(f"[戳一戳] 用户{user_id} 目标{target_id} 群{group_id}")
            
            # 检查是否是戳机器人（target_id 是机器人自己）
            if target_id and str(target_id) == str(self_id):
                # 发送点赞给戳自己的用户
                like_result = http_api.send_like(str(user_id), times=1)
                if like_result.get('status') == 'ok':
                    logger.info(f"点赞: 用户{user_id}")
                else:
                    logger.warning(f"点赞失败: {like_result}")
                
                # 如果是群聊戳一戳，需要 group_id
                if group_id:
                    # 戳回去
                    result = http_api.group_poke(group_id, user_id)
                    if result.get('status') == 'ok' or result.get('retcode') == 0:
                        logger.info(f"戳回: 用户{user_id} 群{group_id}")
                    else:
                        logger.warning(f"戳一戳失败: {result}")
                else:
                    logger.debug("私聊戳一戳暂不支持自动回复")
        except Exception as e:
            logger.error(f"处理戳一戳时出错: {e}", exc_info=True)
    
    async def send_group_message(self, group_id: str, message: str):
        """发送群聊消息（不带@）"""
        try:
            payload = {
                "action": "send_group_msg",
                "params": {
                    "group_id": group_id,
                    "message": message
                }
            }
            await self.send(payload)
        except Exception as e:
            logger.error(f"发送群消息失败: {e}", exc_info=True)
    
    async def handle_group_increase(self, data):
        """处理群成员增加通知（仅管理员群聊生效）"""
        try:
            group_id = data.get('group_id')
            user_id = data.get('user_id')
            operator_id = data.get('operator_id')
            sub_type = data.get('sub_type', 'approve')
            
            # 检查是否为管理员群聊
            is_admin_group = self.db.is_admin_group(str(group_id)) if group_id else False
            if not is_admin_group:
                return
                   
            # 根据 sub_type 生成不同的提示信息
            if sub_type == 'approve':
                # 通过批准加入
                text_message = f"({user_id}) 欢迎加入群聊，请注意查看群公告哦~"
            elif sub_type == 'invite':
                # 被邀请加入
                operator_name = str(operator_id)
                try:
                    if operator_id:
                        operator_info = http_api.get_group_member_info(group_id, operator_id)
                        if isinstance(operator_info, dict):
                            operator_name = operator_info.get('card') or operator_info.get('nickname') or str(operator_id)
                except Exception:
                    pass
                text_message = f"({user_id}) 被 {operator_name}({operator_id}) 邀请加入群聊，请注意查看群公告哦~"
            else:
                text_message = f"({user_id}) 加入了群聊，请注意查看群公告哦~"
            
            # 使用 send_reply 发送提示信息（会自动@用户）
            await self.send_reply(str(user_id), text_message, group_id=str(group_id))
            logger.info(f"[群成员增加] 群{group_id} 用户{user_id} 类型{sub_type}")
        except Exception as e:
            logger.error(f"处理群成员增加通知时出错: {e}", exc_info=True)
    
    async def handle_group_decrease(self, data):
        """处理群成员减少通知（仅管理员群聊生效）"""
        try:
            group_id = data.get('group_id')
            user_id = data.get('user_id')
            sub_type = data.get('sub_type', 'leave')
            
            # 检查是否为管理员群聊
            is_admin_group = self.db.is_admin_group(str(group_id)) if group_id else False
            if not is_admin_group:
                return
            
            # 获取用户信息
            user_name = str(user_id)
         
            # 根据 sub_type 生成不同的提示信息
            if sub_type == 'leave':
                # 主动离开
                message = f" {user_name} 离开了群聊，有缘再见~"
                # 发送提示信息
                await self.send_group_message(str(group_id), message)
            logger.info(f"[群成员减少] 群{group_id} 用户{user_id} 类型{sub_type}")
        except Exception as e:
            logger.error(f"处理群成员减少通知时出错: {e}", exc_info=True)
    
    async def handle_request_message(self, data):
        """处理请求消息（如加群请求、好友请求等）"""
        try:
            request_type = data.get('request_type')
            
            if request_type == 'group':
                await self.handle_group_add_request(data)
            elif request_type == 'friend':
                await self.handle_friend_add_request(data)
            else:
                logger.warning(f"未处理的请求类型: {request_type}")
        except Exception as e:
            logger.error(f"处理请求消息时出错: {e}", exc_info=True)
    
    async def handle_group_add_request(self, data):
        """处理加群请求：批准并设置群名片（仅管理员群聊生效）"""
        try:
            group_id = data.get('group_id')
            user_id = data.get('user_id')
            comment = data.get('comment', '')
            flag = data.get('flag')
            sub_type = data.get('sub_type', 'add')
            # 将换行符替换为空格，避免日志换行显示
            comment_display = comment.replace('\n', ' ').replace('\r', ' ')
            logger.info(f"[加群请求] 群{group_id} 用户{user_id} 消息:{comment_display}")
            
            # 检查是否为管理员群聊，只有管理员群聊才处理加群请求
            is_admin_group = self.db.is_admin_group(str(group_id)) if group_id else False
            if not is_admin_group:
                logger.info(f"⏭️ 跳过：群{group_id}非管理员群")
                return
            
            # 检查账号黑名单，如果在账号黑名单中，直接拒绝（不通知主人）
            if self.check_account_blacklist(str(user_id), str(group_id)):
                approve = False
                reason = '账号已被加入黑名单，无法加入群聊'
                
                result = http_api.set_group_add_request(
                    flag=flag,
                    approve=approve,
                    reason=reason
                )
                
                if result.get('status') == 'ok' or result.get('retcode') == 0:
                    logger.info(f"❌ 拒绝黑名单用户{user_id}加入群{group_id}")
                else:
                    logger.warning(f"拒绝加群失败: {result}")
                return
            
            # 如果验证消息为空，不处理
            if not comment or not comment.strip():
                logger.info(f"⏭️ 跳过：验证消息为空")
                return
            
            # 自动同意加群请求
            approve = True
            reason = ''
            
            # 调用 API 批准加群请求
            result = http_api.set_group_add_request(
                flag=flag,
                approve=approve,
                reason=reason
            )
            
            if result.get('status') == 'ok' or result.get('retcode') == 0:
                logger.info(f"✅ 同意用户{user_id}加入群{group_id}")
                
                # 从验证消息中提取群名片
                card = tl.extract_card_from_comment(comment)
                
                if card:
                    # 等待一小段时间确保用户已加入群
                    await asyncio.sleep(1)
                    
                    # 设置群名片
                    card_result = http_api.set_group_card(
                        group_id=group_id,
                        user_id=user_id,
                        card=card
                    )
                    
                    if card_result.get('status') == 'ok' or card_result.get('retcode') == 0:
                        logger.info(f"✅ 设置群名片: {card}")
                    else:
                        logger.warning(f"设置群名片失败")
            else:
                logger.warning(f"处理加群请求失败: {result}")
        except Exception as e:
            logger.error(f"处理加群请求时出错: {e}", exc_info=True)
    
    async def handle_friend_add_request(self, data):
        """处理好友添加请求：检查账号黑名单，如果在黑名单中则拒绝，否则通知主人"""
        try:
            from datetime import datetime
            
            user_id = data.get('user_id')
            comment = data.get('comment', '')
            flag = data.get('flag')
            
            # 检查账号黑名单，如果在账号黑名单中，直接拒绝并通知主人
            if self.check_account_blacklist(str(user_id)):
                approve = False
                reason = '账号已被加入黑名单，无法添加好友'
                
                result = http_api.set_friend_add_request(
                    flag=flag,
                    approve=approve,
                    reason=reason
                )
                
                if result.get('status') == 'ok' or result.get('retcode') == 0:
                    logger.info(f"❌ 拒绝黑名单用户{user_id}的好友请求")
                    
                    # 向主人发送通知
                    current_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                    notification = f"""🚫 账号黑名单用户申请添加好友已被拒绝

👤 用户QQ号：{user_id}
💬 验证消息：{comment if comment else '（无验证消息）'}
🕐 拒绝时间：{current_time}
📝 拒绝原因：{reason}"""
                    
                    await self.send_reply(self.master_user_id, notification)
                else:
                    logger.warning(f"拒绝好友请求失败: {result}")
                return
            
            # 获取当前时间
            current_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            
            # 存储待审批的好友请求
            self.pending_friend_requests[flag] = {
                'user_id': str(user_id),
                'comment': comment,
                'time': current_time
            }
            
            # 向主人发送通知
            notification = f"""📨 收到好友添加请求

👤 申请人QQ号：{user_id}
💬 验证消息：{comment if comment else '（无验证消息）'}
🕐 申请时间：{current_time}
🏷️ 请求标识：{flag}

使用以下命令审批：
/friend approve {flag}  # 同意
/friend reject {flag} [拒绝理由]  # 拒绝
/friend list  # 查看所有待审批请求"""
            
            await self.send_reply(self.master_user_id, notification)
            logger.info(f"[好友请求] 用户{user_id} 消息:{comment}")
        except Exception as e:
            logger.error(f"处理好友请求时出错: {e}", exc_info=True)
    
    async def handle_blacklist_command(self, user_id: str, parts: List[str], group_id: str = None, data: dict = None):
        """处理黑名单命令（支持功能黑名单和账号黑名单）"""
        if len(parts) < 2:
            help_text = """使用方法：/blacklist add/remove/list/check [类型] [global/group] <用户ID或@用户> [原因]

黑名单类型说明：
- function（功能黑名单）：默认类型，仅禁用功能，不影响加群和好友申请
- account（账号黑名单）：拒绝加群和好友申请

范围说明：
- global（全局）：默认模式，在所有群聊和私聊中生效
- group（群聊）：仅在当前群聊中生效（群聊中可用）

示例：
/blacklist add function 123456 发布广告              # 添加功能黑名单（默认）
/blacklist add account 123456 恶意用户               # 添加账号黑名单
/blacklist add function global 123456 发布广告      # 添加到全局功能黑名单
/blacklist add account group 123456 恶意用户        # 添加到群聊账号黑名单
/blacklist remove function 123456                   # 移除功能黑名单
/blacklist remove account 123456                    # 移除账号黑名单
/blacklist list function                            # 查看功能黑名单
/blacklist list account                             # 查看账号黑名单
/blacklist check 123456                             # 检查用户黑名单状态"""
            await self.send_reply(user_id, help_text, group_id)
            return
        
        action = parts[1].lower()
        
        if action == 'add':
            target_user = None
            reason = "管理员添加"
            blacklist_type = "function"  # 默认功能黑名单
            is_global = True  # 默认为全局黑名单
            param_index = 2  # 参数开始位置
            
            # 解析黑名单类型和范围参数
            if len(parts) > 2:
                param1 = parts[2].lower()
                # 检查是否是黑名单类型
                if param1 in ['function', 'account']:
                    blacklist_type = param1
                    param_index = 3
                    # 检查下一个参数是否是范围
                    if len(parts) > 3:
                        param2 = parts[3].lower()
                        if param2 in ['global', 'group']:
                            is_global = (param2 == 'global')
                            param_index = 4
                # 检查是否是范围参数（向后兼容）
                elif param1 in ['global', 'group']:
                    is_global = (param1 == 'global')
                    param_index = 3
            
            # 尝试从@消息中提取用户ID
            if data:
                at_users = tl.extract_at_users_from_message(data, self_id=data.get('self_id'))
                if at_users:
                    target_user = at_users[0]
                    # 如果有额外参数，作为原因
                    if len(parts) > param_index:
                        reason = ' '.join(parts[param_index:])
            
            # 如果没有从@中获取到，从命令参数中获取
            if not target_user:
                if len(parts) < param_index + 1:
                    type_text = "功能" if blacklist_type == "function" else "账号"
                    scope_text = "全局" if is_global else "群聊"
                    await self.send_reply(user_id, f"请提供用户ID或@用户\n示例：/blacklist add {blacklist_type} {scope_text} 123456 [原因]", group_id)
                    return
                
                target_user = parts[param_index]
                reason = ' '.join(parts[param_index + 1:]) if len(parts) > param_index + 1 else "管理员添加"
            
            # 确定目标群聊ID
            target_group_id = None if is_global else group_id
            
            # 检查是否在群聊中使用群聊模式
            if not is_global and not group_id:
                await self.send_reply(user_id, "❌ 群聊黑名单模式只能在群聊中使用", group_id)
                return
            
            # 检查用户是否已经在对应类型和范围的黑名单中
            if is_global:
                if self.content_filter.db.is_globally_blacklisted(target_user, blacklist_type):
                    type_text = "功能" if blacklist_type == "function" else "账号"
                    await self.send_reply(user_id, f"⚠️ 用户 {target_user} 已在全局{type_text}黑名单中", group_id)
                    return
            else:
                if self.content_filter.db.is_group_blacklisted(target_user, target_group_id, blacklist_type):
                    type_text = "功能" if blacklist_type == "function" else "账号"
                    await self.send_reply(user_id, f"⚠️ 用户 {target_user} 已在当前群聊{type_text}黑名单中", group_id)
                    return
            
            try:
                # 添加到对应类型的黑名单
                self.content_filter.add_to_blacklist(target_user, target_group_id, reason, str(user_id), blacklist_type)
                type_text = "功能" if blacklist_type == "function" else "账号"
                scope_text = "全局" if is_global else f"群聊 {group_id}"
                effect_text = "禁用所有功能" if blacklist_type == "function" else "拒绝加群和好友申请"
                await self.send_reply(user_id, f"✅ 已将用户 {target_user} 添加到{scope_text}{type_text}黑名单\n原因：{reason}\n效果：{effect_text}", group_id)
                logger.info(f"添加黑名单: 用户{user_id} 目标{target_user} {scope_text}{type_text} 原因:{reason}")
            except Exception as e:
                logger.error(f"添加黑名单失败: {e}", exc_info=True)
                await self.send_reply(user_id, f"❌ 添加黑名单失败：{e}", group_id)
            
        elif action == 'remove':
            target_user = None
            blacklist_type = None  # None 表示移除所有类型
            is_global = True
            param_index = 2
            
            # 解析黑名单类型和范围参数
            if len(parts) > 2:
                param1 = parts[2].lower()
                if param1 in ['function', 'account']:
                    blacklist_type = param1
                    param_index = 3
                    if len(parts) > 3:
                        param2 = parts[3].lower()
                        if param2 in ['global', 'group']:
                            is_global = (param2 == 'global')
                            param_index = 4
                elif param1 in ['global', 'group']:
                    is_global = (param1 == 'global')
                    param_index = 3
            
            # 尝试从@消息中提取用户ID
            if data:
                at_users = tl.extract_at_users_from_message(data, self_id=data.get('self_id'))
                if at_users:
                    target_user = at_users[0]
            
            # 如果没有从@中获取到，从命令参数中获取
            if not target_user:
                if len(parts) < param_index + 1:
                    type_text = f"{blacklist_type} " if blacklist_type else ""
                    scope_text = "global " if is_global else "group "
                    await self.send_reply(user_id, f"请提供用户ID或@用户\n示例：/blacklist remove {type_text}{scope_text}123456", group_id)
                    return
                target_user = parts[param_index]
            
            # 确定目标群聊ID
            target_group_id = None if is_global else group_id
            
            # 检查是否在群聊中使用群聊模式
            if not is_global and not group_id:
                await self.send_reply(user_id, "❌ 群聊黑名单模式只能在群聊中使用", group_id)
                return
            
            # 检查用户是否在对应类型的黑名单中
            if blacklist_type:
                if is_global:
                    if not self.content_filter.db.is_globally_blacklisted(target_user, blacklist_type):
                        type_text = "功能" if blacklist_type == "function" else "账号"
                        await self.send_reply(user_id, f"⚠️ 用户 {target_user} 不在全局{type_text}黑名单中", group_id)
                        return
                else:
                    if not self.content_filter.db.is_group_blacklisted(target_user, target_group_id, blacklist_type):
                        type_text = "功能" if blacklist_type == "function" else "账号"
                        await self.send_reply(user_id, f"⚠️ 用户 {target_user} 不在当前群聊{type_text}黑名单中", group_id)
                        return
            else:
                # 检查是否在任何类型的黑名单中
                is_in_function = is_global and self.content_filter.db.is_globally_blacklisted(target_user, 'function') or (not is_global and self.content_filter.db.is_group_blacklisted(target_user, target_group_id, 'function'))
                is_in_account = is_global and self.content_filter.db.is_globally_blacklisted(target_user, 'account') or (not is_global and self.content_filter.db.is_group_blacklisted(target_user, target_group_id, 'account'))
                if not is_in_function and not is_in_account:
                    scope_text = "全局" if is_global else "当前群聊"
                    await self.send_reply(user_id, f"⚠️ 用户 {target_user} 不在{scope_text}黑名单中", group_id)
                    return
            
            try:
                # 从对应类型的黑名单移除
                self.content_filter.remove_from_blacklist(target_user, target_group_id, blacklist_type)
                type_text = f"{'功能' if blacklist_type == 'function' else '账号' if blacklist_type == 'account' else ''}黑名单" if blacklist_type else "黑名单"
                scope_text = "全局" if is_global else f"群聊 {group_id}"
                await self.send_reply(user_id, f"✅ 已将用户 {target_user} 从{scope_text}{type_text}移除", group_id)
                logger.info(f"移除黑名单: 用户{user_id} 目标{target_user} {scope_text}{type_text}")
            except Exception as e:
                logger.error(f"移除黑名单失败: {e}", exc_info=True)
                await self.send_reply(user_id, f"❌ 移除黑名单失败：{e}", group_id)
            
        elif action == 'list':
            try:
                blacklist_type = None  # None 表示列出所有类型
                is_global = True
                param_index = 2
                
                # 解析参数
                if len(parts) > 2:
                    param1 = parts[2].lower()
                    if param1 in ['function', 'account']:
                        blacklist_type = param1
                        param_index = 3
                        if len(parts) > 3:
                            param2 = parts[3].lower()
                            if param2 in ['global', 'group']:
                                is_global = (param2 == 'global')
                                param_index = 4
                    elif param1 in ['global', 'group']:
                        is_global = (param1 == 'global')
                        param_index = 3
                
                # 确定目标群聊ID
                target_group_id = None if is_global else group_id
                
                # 检查是否在群聊中使用群聊模式
                if not is_global and not group_id:
                    await self.send_reply(user_id, "❌ 群聊黑名单模式只能在群聊中使用", group_id)
                    return
                
                # 获取对应类型的黑名单列表
                blacklist = self.content_filter.get_blacklist(target_group_id, blacklist_type)
                type_text = f"{'功能' if blacklist_type == 'function' else '账号' if blacklist_type == 'account' else ''}" if blacklist_type else ""
                scope_text = "全局" if is_global else f"群聊 {group_id}"
                
                if blacklist:
                    blacklist_text = f"🚫 {scope_text}{type_text}黑名单用户列表（共{len(blacklist)}人）：\n"
                    for i, user in enumerate(blacklist[:15], 1):  # 最多显示15个
                        blacklist_text += f"{i}. 用户ID: {user['user_id']}\n"
                        blacklist_text += f"   类型: {'功能' if user.get('blacklist_type') == 'function' else '账号' if user.get('blacklist_type') == 'account' else '未知'}\n"
                        blacklist_text += f"   原因: {user['reason']}\n"
                        if user.get('added_by'):
                            blacklist_text += f"   添加者: {user['added_by']}\n"
                        if user.get('created_at'):
                            blacklist_text += f"   时间: {user['created_at']}\n"
                        blacklist_text += "\n"
                    
                    if len(blacklist) > 15:
                        blacklist_text += f"... 还有 {len(blacklist) - 15} 个用户未显示"
                else:
                    blacklist_text = f"📋 {scope_text}{type_text}黑名单为空喵~"
                
                await self.send_reply(user_id, blacklist_text, group_id)
            except Exception as e:
                logger.error(f"获取黑名单列表失败: {e}", exc_info=True)
                await self.send_reply(user_id, f"❌ 获取黑名单列表失败：{e}", group_id)
        
        elif action == 'check':
            target_user = None
            
            # 尝试从@消息中提取用户ID
            if data:
                at_users = tl.extract_at_users_from_message(data, self_id=data.get('self_id'))
                if at_users:
                    target_user = at_users[0]  # 使用第一个@的用户
            
            # 如果没有从@中获取到，从命令参数中获取
            if not target_user:
                if len(parts) < 3:
                    await self.send_reply(user_id, "请提供用户ID或@用户\n示例：/blacklist check 123456\n示例：/blacklist check @用户", group_id)
                    return
                
                target_user = parts[2]
            
            try:
                check_text = f"🔍 用户 {target_user} 黑名单状态：\n\n"
                
                # 检查全局功能黑名单和账号黑名单
                is_global_function = self.content_filter.db.is_globally_blacklisted(target_user, 'function')
                is_global_account = self.content_filter.db.is_globally_blacklisted(target_user, 'account')
                
                check_text += "🌐 全局黑名单：\n"
                if is_global_function:
                    global_function_list = self.content_filter.get_blacklist(None, 'function')
                    global_function_info = next((u for u in global_function_list if u['user_id'] == target_user), None)
                    if global_function_info:
                        check_text += "  ⚠️ 功能黑名单：是\n"
                        check_text += f"     原因: {global_function_info.get('reason', '未设置')}\n"
                else:
                    check_text += "  ✅ 功能黑名单：否\n"
                
                if is_global_account:
                    global_account_list = self.content_filter.get_blacklist(None, 'account')
                    global_account_info = next((u for u in global_account_list if u['user_id'] == target_user), None)
                    if global_account_info:
                        check_text += "  ⚠️ 账号黑名单：是\n"
                        check_text += f"     原因: {global_account_info.get('reason', '未设置')}\n"
                else:
                    check_text += "  ✅ 账号黑名单：否\n"
                
                # 检查群聊黑名单（如果提供了群聊ID）
                if group_id:
                    check_text += f"\n💬 群聊 {group_id} 黑名单：\n"
                    is_group_function = self.content_filter.db.is_group_blacklisted(target_user, group_id, 'function')
                    is_group_account = self.content_filter.db.is_group_blacklisted(target_user, group_id, 'account')
                    
                    if is_group_function:
                        group_function_list = self.content_filter.get_blacklist(group_id, 'function')
                        group_function_info = next((u for u in group_function_list if u['user_id'] == target_user), None)
                        if group_function_info:
                            check_text += "  ⚠️ 功能黑名单：是\n"
                            check_text += f"     原因: {group_function_info.get('reason', '未设置')}\n"
                    else:
                        check_text += "  ✅ 功能黑名单：否\n"
                    
                    if is_group_account:
                        group_account_list = self.content_filter.get_blacklist(group_id, 'account')
                        group_account_info = next((u for u in group_account_list if u['user_id'] == target_user), None)
                        if group_account_info:
                            check_text += "  ⚠️ 账号黑名单：是\n"
                            check_text += f"     原因: {group_account_info.get('reason', '未设置')}\n"
                    else:
                        check_text += "  ✅ 账号黑名单：否\n"
                
                # 综合状态
                is_function_blacklisted = self.content_filter.check_function_blacklist(target_user, group_id)
                is_account_blacklisted = self.content_filter.check_account_blacklist(target_user, group_id)
                check_text += f"\n📊 综合状态:\n"
                check_text += f"  功能黑名单: {'⚠️ 是（禁用功能）' if is_function_blacklisted else '✅ 否'}\n"
                check_text += f"  账号黑名单: {'⚠️ 是（拒绝加群和好友）' if is_account_blacklisted else '✅ 否'}"
                
                await self.send_reply(user_id, check_text, group_id)
            except Exception as e:
                logger.error(f"检查黑名单状态失败: {e}", exc_info=True)
                await self.send_reply(user_id, f"❌ 检查失败：{e}", group_id)
            
        else:
            await self.send_reply(user_id, "未知操作，使用 add/remove/list/check\n示例：/blacklist add @用户 [原因]", group_id)
    
    async def handle_word_command(self, user_id: str, parts: List[str], group_id: str = None):
        """处理违禁词命令"""
        if len(parts) < 2:
            await self.send_reply(user_id, "使用方法：/word add/remove/list <违禁词> [类型] [严重程度]", group_id)
            return
        
        action = parts[1].lower()
        
        if action == 'add':
            if len(parts) < 3:
                await self.send_reply(user_id, "请提供违禁词", group_id)
                return
            
            word = parts[2]
            word_type = parts[3] if len(parts) > 3 else 'contains'
            severity = parts[4] if len(parts) > 4 else 'warning'
            
            if word_type not in ['exact', 'contains', 'regex']:
                await self.send_reply(user_id, "类型必须是 exact/contains/regex", group_id)
                return
            
            if severity not in ['warning', 'mute', 'block']:
                await self.send_reply(user_id, "严重程度必须是 warning/mute/block", group_id)
                return
            
            self.content_filter.add_banned_word(word, word_type, severity, user_id)
            await self.send_reply(user_id, f"已添加违禁词：{word} ({word_type}, {severity})", group_id)
            
        elif action == 'remove':
            if len(parts) < 3:
                await self.send_reply(user_id, "请提供违禁词", group_id)
                return
            
            word = parts[2]
            self.content_filter.remove_banned_word(word)
            await self.send_reply(user_id, f"已移除违禁词：{word}", group_id)
            
        elif action == 'list':
            words = self.content_filter.get_banned_words()
            if words:
                words_text = "🚫 违禁词列表：\n"
                for i, word in enumerate(words[:15], 1):
                    words_text += f"{i}. {word['word']} ({word['word_type']}, {word['severity']})\n"
            else:
                words_text = "违禁词列表为空喵~"
            
            await self.send_reply(user_id, words_text, group_id)
            
        else:
            await self.send_reply(user_id, "未知操作，使用 add/remove/list", group_id)
    
    async def handle_help_command(self, user_id: str, parts: List[str], group_id: str = None):
        """处理帮助命令（所有用户包括管理员都可以使用）"""
        user_level = self.db.get_user_level(str(user_id))
        is_master = user_level == 'master'
        is_admin = user_level in ['master', 'admin']
        
        if len(parts) == 1:
            # 显示主帮助菜单（简约版，带简要注释）
            help_text = """🤖 QQ机器人帮助

📋 常用命令：
/sessions - 查看会话列表
/sessions clear - 清除当前会话
/sessions clear all - 清除所有会话（仅主人）
/sessions context - 查看当前会话上下文（生成图片）
/stats - 查看会话统计
/draw <提示词> - 生成图片
/music <歌名> - 搜索并发送网页播放链接
/summary [群号] [条数] - 群聊消息总结"""
            
            if is_admin:
                help_text += """

⚡ 管理员：
/blacklist - 黑名单管理
/word - 违禁词管理
/banned - 违禁图片管理
/mute - 禁言管理
/violations - 违规记录查询
/filter stats - 过滤统计"""
            
            if is_master:
                help_text += """

👑 主人：
/trigger - 触发词管理
/replymode - 切换回复模式（文本/语音）
/voices - AI 音色列表与设置
/botmute - 机器人自我禁言
/group - 群聊管理
/admin - 管理员群管理
/manager - 管理员用户管理
/friend - 好友请求审批
/pull logs [日期] - 拉取日志文件（日期格式：YYYY-MM-DD，不指定则拉取所有）
/pull message [消息ID] - 拉取指定消息ID的详细信息（仅主人）
/pull image [文件名] - 根据文件名获取并还原图片（仅主人）
/push delete cache - 清空拉图图片文件缓存目录（仅主人）
/push delete logs [天数] - 清理旧日志内容（默认14天，即2周，error级别保持不变）（仅主人）
/push cookie <cookie值> - 更新ACCOUNT_COOKIE配置（仅主人）
/sessions clear all - 清除所有会话"""
            
            
            help_text += """

💡 使用 /help all 查看所有命令
💡 使用 /help <分类> 查看详细帮助"""
            
            await self.send_reply(user_id, help_text, group_id)
            
        elif len(parts) == 2:
            category = parts[1].lower()
            user_level = self.db.get_user_level(str(user_id))
            is_master = user_level == 'master'
            is_admin = user_level in ['master', 'admin']
            
            # 检查权限，普通用户只能查看部分帮助
            if category in ['trigger', 'group', 'admin', 'manager', 'voice', 'friend']:
                if not is_master:
                    await self.send_reply(user_id, self.get_permission_denied_message('master'), group_id)
                    return
            
            if category == 'sessions':
                help_text = """🐱 会话管理：

/sessions - 查看会话列表
/sessions clear - 清除当前会话
/sessions clear all - 清除所有会话（仅主人）
/sessions context - 查看当前会话上下文（生成图片）
/stats - 查看会话统计"""
                
            elif category == 'filter':
                help_text = """🛡️ 内容过滤：

黑名单：
/blacklist add [global/group] <用户ID> [原因]
/blacklist remove [global/group] <用户ID>
/blacklist list [global/group]
/blacklist check <用户ID>

违禁词：
/word add <违禁词> [类型] [严重程度]
/word remove <违禁词>
/word list

类型: exact/contains/regex
严重程度: warning/mute/block"""
                
            elif category == 'data':
                help_text = """📊 数据查询：

/violations [用户ID] - 违规记录
/recall [msg <消息ID>|user <用户ID>] - 撤回记录（无参数查询列表，msg查询详情，user查询用户记录）
/filter stats - 过滤统计
/summary [群号] [条数] - 总结消息
/gsearch <关键词> [群号] [条数] - 搜索消息"""
                
            elif category == 'draw':
                help_text = """🎨 绘图：

/draw <提示词> - 生成图片"""
                
            elif category == 'trigger':
                help_text = """⚡ 触发词管理（仅主人）：

/trigger add <触发词> [类型] - 添加
/trigger remove <触发词> [类型] - 移除
/trigger list - 列表
/trigger config <选项> <开/关> - 配置
/trigger info - 信息
"""
                
            elif category == 'donate':
                help_text = """💝 打赏：

/donate 或 /打赏 - 发送打赏二维码"""
                
            elif category == 'gift':
                help_text = "未知分类，使用 /help 查看可用分类"
                
            elif category == 'music':
                help_text = """🎵 音乐搜索：
                
/music <歌名> - 搜索并发送网页播放链接（路径中仅一段随机标识，约 10 分钟有效）

示例：
/music 稻香
/music 周杰伦 青花瓷"""
                
            elif category == 'group':
                help_text = """👥 群聊管理（仅主人）：

/group mode <统一/独立> - 切换会话模式
/group status - 查看状态
/group clear - 清除会话"""
                
            elif category == 'banned':
                help_text = """🚫 违禁图片管理：

/banned add <文件名> [原因] [严重程度] - 添加
/banned remove <文件名> - 移除
/banned list - 列表
/banned info <文件名> - 信息
/banned ban_image [原因] [严重程度] - 设为违禁

严重程度: warning/mute/block"""
                
            elif category == 'admin':
                help_text = """👑 管理员群聊管理（仅主人）：

/admin add <群聊ID> [群聊名称] - 添加
/admin remove <群聊ID> - 移除
/admin list - 列表
/admin info <群聊ID> - 信息
/admin status - 当前群状态"""
            
            elif category == 'manager':
                help_text = """👥 管理员用户管理（仅主人）：

/manager add <用户ID或@用户> - 添加
/manager remove <用户ID或@用户> - 移除
/manager list - 列表
/manager check <用户ID或@用户> - 检查权限"""
            
            elif category == 'friend':
                if not is_master:
                    await self.send_reply(user_id, self.get_permission_denied_message('master'), group_id)
                    return
                help_text = """👤 好友请求管理（仅主人）：

/friend approve <flag> - 同意好友请求
/friend reject <flag> [拒绝理由] - 拒绝好友请求
/friend list - 查看待审批的好友请求列表"""
            
            elif category == 'permission':
                help_text = """🔐 权限系统：

👑 主人 - 所有权限
⚡ 管理员 - 内容管理权限
👤 普通用户 - 基础命令

主人由配置文件指定
管理员由主人添加"""
            
            elif category == 'mute':
                help_text = """🔇 禁言管理：

/mute <用户ID> [时长(秒)] - 禁言（默认300秒）
/unmute <用户ID> - 解除禁言

机器人自我禁言（仅主人）：
/botmute on/off"""
            
            elif category == 'voice':
                if not is_master:
                    await self.send_reply(user_id, self.get_permission_denied_message('master'), group_id)
                    return
                help_text = """🎙️ 语音模式（仅主人）：

/replymode text|voice - 切换回复模式
/voices - 获取可用 AI 音色列表
/voices current - 当前音色
/voices set <音色名> - 切换 AI 语音音色"""
                
            elif category == 'all':
                if is_master:
                    help_text = """📋 所有命令（主人）：

📋 会话管理：
/sessions /sessions clear /sessions new /stats

⚡ 内容过滤（管理员）：
/blacklist /word /violations /recall /filter stats

🤖 AI相关（主人）：
/trigger /replymode /voices /botmute

👥 群聊管理（主人）：
/group /admin /manager

🔇 禁言管理：
/mute /unmute /botmute

🚫 违禁管理（管理员）：
/banned

📊 数据查询：
/summary /gsearch /recall /violations

💝 功能命令：
/draw /donate /music

👤 用户管理（主人）：
/manager /friend

使用 /help <分类> 查看详情"""
                elif is_admin:
                    help_text = """📋 管理员命令：

📋 会话管理：
/sessions /sessions clear /sessions new /stats

⚡ 内容过滤：
/blacklist /word /violations /recall /filter stats

🔇 禁言管理：
/mute /unmute

🚫 违禁管理：
/banned

📊 数据查询：
/summary /gsearch /recall /violations

💝 功能命令：
/draw /donate /music

使用 /help <分类> 查看详情"""
                else:
                    help_text = """📋 用户命令：

📋 会话管理：
/sessions /sessions clear /sessions new /stats

📊 数据查询：
/summary /gsearch

💝 功能命令：
/draw /donate /music

使用 /help <分类> 查看详情"""
                
            else:
                help_text = f"未知分类：{category}\n使用 /help 查看可用分类"
            
            await self.send_reply(user_id, help_text, group_id)
            
        else:
            await self.send_reply(user_id, "用法: /help [分类] 或 /help all", group_id)
    
    async def handle_trigger_command(self, user_id: str, parts: List[str], group_id: str = None):
        """处理触发词管理命令"""
        if len(parts) < 2:
            await self.send_reply(user_id, "使用方法：/trigger add/remove/list/config/info/userid", group_id)
            return
        
        action = parts[1].lower()
        
        if action == 'add':
            if len(parts) < 3:
                await self.send_reply(user_id, "请提供触发词", group_id)
                return
            
            trigger_word = parts[2]
            self.trigger_config.add_trigger_word(trigger_word)
            await self.send_reply(user_id, f"已添加关键词触发词：{trigger_word}", group_id)
                
        elif action == 'remove':
            if len(parts) < 3:
                await self.send_reply(user_id, "请提供触发词", group_id)
                return
            
            trigger_word = parts[2]
            self.trigger_config.remove_trigger_word(trigger_word)
            await self.send_reply(user_id, f"已移除关键词触发词：{trigger_word}", group_id)
                
        elif action == 'list':
            trigger_info = self.trigger_config.get_trigger_info()
            await self.send_reply(user_id, trigger_info, group_id)
            
        elif action == 'config':
            if len(parts) < 3:
                await self.send_reply(user_id, "使用方法：/trigger config <选项> [开/关]\n选项：at/keyword/command/userid\n如果不提供开/关参数，将切换当前状态", group_id)
                return
            
            option = parts[2].lower()
            
            # 判断是否提供了开/关参数
            if len(parts) > 3:
                value_str = parts[3].lower()
                value = value_str in ['on', 'true', '1', '开', '启用']
            else:
                # 如果没有提供参数，切换当前状态
                value = None
            
            if option == 'at':
                if value is None:
                    # 切换状态
                    new_value = not self.trigger_config.enable_at_trigger
                else:
                    new_value = value
                self.trigger_config.set_enable_at_trigger(new_value)
                await self.send_reply(user_id, f"@触发已{'启用' if self.trigger_config.enable_at_trigger else '禁用'}", group_id)
            elif option == 'keyword':
                if value is None:
                    # 切换状态
                    new_value = not self.trigger_config.enable_keyword_trigger
                else:
                    new_value = value
                self.trigger_config.set_enable_keyword_trigger(new_value)
                await self.send_reply(user_id, f"关键词触发已{'启用' if self.trigger_config.enable_keyword_trigger else '禁用'}", group_id)
            elif option == 'command':
                if value is None:
                    # 切换状态
                    new_value = not self.trigger_config.enable_command_trigger
                else:
                    new_value = value
                self.trigger_config.set_enable_command_trigger(new_value)
                await self.send_reply(user_id, f"命令触发已{'启用' if self.trigger_config.enable_command_trigger else '禁用'}", group_id)
            elif option == 'userid':
                if value is None:
                    # 切换状态
                    new_value = not self.trigger_config.enable_user_id_trigger
                else:
                    new_value = value
                self.trigger_config.set_enable_user_id_trigger(new_value)
                await self.send_reply(user_id, f"用户ID触发已{'启用' if self.trigger_config.enable_user_id_trigger else '禁用'}", group_id)
            else:
                await self.send_reply(user_id, "未知选项，使用 at/keyword/command/userid", group_id)
        
        elif action == 'userid':
            # 用户ID触发管理
            if len(parts) < 3:
                await self.send_reply(user_id, "使用方法：/trigger userid add/remove/list <user_id>", group_id)
                return
            
            userid_action = parts[2].lower()
            
            if userid_action == 'add':
                if len(parts) < 4:
                    await self.send_reply(user_id, "请提供用户ID\n使用方法：/trigger userid add <user_id>", group_id)
                    return
                target_user_id = parts[3]
                self.trigger_config.add_allowed_user_id(target_user_id)
                await self.send_reply(user_id, f"已添加用户ID到触发列表：{target_user_id}", group_id)
                
            elif userid_action == 'remove':
                if len(parts) < 4:
                    await self.send_reply(user_id, "请提供用户ID\n使用方法：/trigger userid remove <user_id>", group_id)
                    return
                target_user_id = parts[3]
                self.trigger_config.remove_allowed_user_id(target_user_id)
                await self.send_reply(user_id, f"已从触发列表移除用户ID：{target_user_id}", group_id)
                
            elif userid_action == 'list':
                if not self.trigger_config.allowed_user_ids:
                    await self.send_reply(user_id, "当前没有允许触发回复的用户ID", group_id)
                else:
                    user_list = '\n'.join([f"{i+1}. {uid}" for i, uid in enumerate(self.trigger_config.allowed_user_ids)])
                    await self.send_reply(user_id, f"允许触发回复的用户ID列表（共{len(self.trigger_config.allowed_user_ids)}个）：\n{user_list}", group_id)
            else:
                await self.send_reply(user_id, "未知操作，使用 add/remove/list", group_id)
                
        elif action == 'info':
            trigger_info = self.trigger_config.get_trigger_info()
            await self.send_reply(user_id, trigger_info, group_id)
            
        else:
            await self.send_reply(user_id, "未知操作，使用 add/remove/list/config/info/userid", group_id)
    
    async def handle_group_command(self, user_id: str, parts: List[str], group_id: str = None):
        """处理群聊统一会话管理命令"""
        if len(parts) < 2:
            await self.send_reply(user_id, "使用方法：/group mode/status/clear", group_id)
            return
        
        action = parts[1].lower()
        
        if action == 'mode':
            if len(parts) < 3:
                current_mode = "统一会话" if self.enable_group_conversation else "独立会话"
                await self.send_reply(user_id, f"当前群聊模式：{current_mode}\n使用 /group mode <统一/独立> 切换模式", group_id)
                return
            
            mode = parts[2]
            if mode in ['统一', '统一会话', 'group']:
                self.enable_group_conversation = True
                await self.send_reply(user_id, "已启用群聊统一会话模式，机器人可以看到群聊中所有用户的对话历史", group_id)
            elif mode in ['独立', '独立会话', 'private']:
                self.enable_group_conversation = False
                await self.send_reply(user_id, "已启用群聊独立会话模式，每个用户有独立的对话历史", group_id)
            else:
                await self.send_reply(user_id, "模式必须是：统一/独立", group_id)
                
        elif action == 'status':
            current_mode = "统一会话" if self.enable_group_conversation else "独立会话"
            status_text = f"""📊 群聊会话状态：
当前模式：{current_mode}
功能说明：
- 统一会话：机器人可以看到群聊中所有用户的对话历史，支持多用户协作讨论
- 独立会话：每个用户有独立的对话历史，机器人只能看到触发用户的对话

使用 /group mode <统一/独立> 切换模式"""
            await self.send_reply(user_id, status_text, group_id)
            
        elif action == 'clear':
            if group_id:
                # 清除群聊统一会话（移到数据库层）
                try:
                    ok = self.session_manager.db.clear_group_conversation_history(group_id)
                    if ok:
                        await self.send_reply(user_id, f"已清除群聊 {group_id} 的统一会话历史", group_id)
                    else:
                        await self.send_reply(user_id, f"清除群聊会话失败，请稍后再试喵~", group_id)
                except Exception as e:
                    logger.error(f"清除群聊会话失败: {e}", exc_info=True)
                    await self.send_reply(user_id, f"清除群聊会话失败：{e}", group_id)
            else:
                await self.send_reply(user_id, "此命令仅在群聊中可用", group_id)
                
        else:
            await self.send_reply(user_id, "未知操作，使用 mode/status/clear/card", group_id)
    
    
    async def handle_banned_image_command(self, user_id: str, parts: List[str], group_id: str = None, data: dict = None):
        """处理违禁图片管理命令"""
        if len(parts) < 2:
            await self.send_reply(user_id, "使用方法：/banned add/remove/list/info/ban_image", group_id)
            return
        
        action = parts[1].lower()
        
        if action == 'add':
            if len(parts) < 3:
                await self.send_reply(user_id, "使用方法：/banned add <图片文件名> [原因] [严重程度]", group_id)
                return
            
            image_file = parts[2]
            violation_reason = parts[3] if len(parts) > 3 else "违禁图片"
            severity = parts[4] if len(parts) > 4 else "block"
            
            try:
                self.content_filter.db.add_banned_image(
                    image_file=image_file,
                    violation_reason=violation_reason,
                    severity=severity,
                    added_by=str(user_id)
                )
                await self.send_reply(user_id, f"✅ 已添加违禁图片: {image_file}", group_id)
            except Exception as e:
                logger.error(f"添加违禁图片失败: {e}", exc_info=True)
                await self.send_reply(user_id, f"❌ 添加失败: {e}", group_id)
                
        elif action == 'remove':
            if len(parts) < 3:
                await self.send_reply(user_id, "使用方法：/banned remove <图片文件名>", group_id)
                return
            
            image_file = parts[2]
            try:
                self.content_filter.db.remove_banned_image(image_file)
                await self.send_reply(user_id, f"✅ 已移除违禁图片: {image_file}", group_id)
            except Exception as e:
                logger.error(f"移除违禁图片失败: {e}", exc_info=True)
                await self.send_reply(user_id, f"❌ 移除失败: {e}", group_id)
                
        elif action == 'list':
            try:
                banned_images = self.content_filter.db.get_all_banned_images()
                if not banned_images:
                    await self.send_reply(user_id, "📋 数据库中没有违禁图片", group_id)
                    return
                
                result_text = f"📋 违禁图片列表 (共{len(banned_images)}张):\n"
                for i, img in enumerate(banned_images[:10], 1):  # 只显示前10个
                    result_text += f"{i}. {img['image_file']}\n"
                    result_text += f"   原因: {img['violation_reason']}\n"
                    result_text += f"   严重程度: {img['severity']}\n"
                    result_text += f"   添加者: {img['added_by']}\n\n"
                
                if len(banned_images) > 10:
                    result_text += f"... 还有 {len(banned_images) - 10} 张图片"
                
                await self.send_reply(user_id, result_text, group_id)
            except Exception as e:
                logger.error(f"获取违禁图片列表失败: {e}", exc_info=True)
                await self.send_reply(user_id, f"❌ 获取列表失败: {e}", group_id)
                
        elif action == 'info':
            if len(parts) < 3:
                await self.send_reply(user_id, "使用方法：/banned info <图片文件名>", group_id)
                return
            
            image_file = parts[2]
            try:
                info = self.content_filter.db.get_banned_image_info(image_file)
                if info:
                    result_text = f"""🔍 违禁图片信息：
文件名: {info['image_file']}
原因: {info['violation_reason']}
严重程度: {info['severity']}
添加者: {info['added_by']}
添加时间: {info['created_at']}"""
                else:
                    result_text = f"❌ 未找到违禁图片: {image_file}"
                
                await self.send_reply(user_id, result_text, group_id)
            except Exception as e:
                logger.error(f"获取违禁图片信息失败: {e}", exc_info=True)
                await self.send_reply(user_id, f"❌ 获取信息失败: {e}", group_id)
                
        elif action == 'ban_image':
            # 处理发送图片+命令的快速添加方式
            if data is not None:
                # 如果提供了消息数据，使用有数据版本的处理方法
                await self.handle_ban_image_from_message_with_data(user_id, ' '.join(parts), data, group_id)
            else:
                await self.handle_ban_image_from_message(user_id, parts, group_id)
                
        else:
            await self.send_reply(user_id, "未知操作，使用 add/remove/list/info/ban_image", group_id)
    
    async def handle_ban_image_from_message(self, user_id: str, parts: List[str], group_id: str = None):
        """处理从消息中提取图片并添加为违禁图片（无消息数据版本）"""
        try:
            await self.send_reply(user_id, "❌ 此功能需要在发送图片时使用，请发送图片+ /banned ban_image [原因] [严重程度]", group_id)
                
        except Exception as e:
            logger.error(f"处理 ban_image 命令时出错: {e}", exc_info=True)
            await self.send_reply(user_id, f"❌ 处理命令失败: {e}", group_id)
    
    async def handle_ban_image_from_message_with_data(self, user_id: str, content: str, data: dict, group_id: str = None):
        """处理从消息中提取图片并添加为违禁图片（有消息数据版本）"""
        try:
            # 从消息数据中提取图片文件名
            image_files = tl.extract_image_files_from_message(data)
            
            if not image_files:
                await self.send_reply(user_id, "❌ 未找到图片文件", group_id)
                return
            
            # 解析命令参数
            parts = content.split()
            violation_reason = parts[2] if len(parts) > 2 else "违禁图片"
            severity = parts[3] if len(parts) > 3 else "block"
            
            # 添加每张图片到违禁图片数据库
            success_count = 0
            for image_file in image_files:
                try:
                    self.content_filter.db.add_banned_image(
                        image_file=image_file,
                        violation_reason=violation_reason,
                        severity=severity,
                        added_by=str(user_id)
                    )
                    success_count += 1
                    logger.info(f"添加违禁图片: {image_file}")
                except Exception as e:
                    logger.error(f"添加违禁图片失败 {image_file}: {e}", exc_info=True)
            
            if success_count > 0:
                await self.send_reply(user_id, 
                    f"✅ 已添加 {success_count} 张违禁图片到数据库\n"
                    f"原因: {violation_reason}\n"
                    f"严重程度: {severity}", group_id)
            else:
                await self.send_reply(user_id, "❌ 添加违禁图片失败", group_id)
                
        except Exception as e:
            logger.error(f"处理 /banned ban_image 命令时出错: {e}", exc_info=True)
            await self.send_reply(user_id, f"❌ 处理命令失败: {e}", group_id)
    
    async def handle_admin_group_command(self, user_id: str, parts: List[str], group_id: str = None):
        """处理管理员群聊管理命令（仅主人可用）"""
        
        if len(parts) < 2:
            await self.send_reply(user_id, "使用方法：/admin add/remove/list/info/status", group_id)
            return
        
        action = parts[1].lower()
        
        if action == 'add':
            if len(parts) < 3:
                await self.send_reply(user_id, "使用方法：/admin add <群聊ID> [群聊名称]", group_id)
                return
            
            target_group_id = parts[2]
            group_name = parts[3] if len(parts) > 3 else None
            
            try:
                self.session_manager.db.add_admin_group(
                    group_id=target_group_id,
                    group_name=group_name,
                    added_by=str(user_id)
                )
                await self.send_reply(user_id, f"✅ 已添加管理员群聊: {target_group_id}", group_id)
            except Exception as e:
                logger.error(f"添加管理员群聊失败: {e}", exc_info=True)
                await self.send_reply(user_id, f"❌ 添加失败: {e}", group_id)
                
        elif action == 'remove':
            if len(parts) < 3:
                await self.send_reply(user_id, "使用方法：/admin remove <群聊ID>", group_id)
                return
            
            target_group_id = parts[2]
            try:
                self.session_manager.db.remove_admin_group(target_group_id)
                await self.send_reply(user_id, f"✅ 已移除管理员群聊: {target_group_id}", group_id)
            except Exception as e:
                logger.error(f"移除管理员群聊失败: {e}", exc_info=True)
                await self.send_reply(user_id, f"❌ 移除失败: {e}", group_id)
                
        elif action == 'list':
            try:
                admin_groups = self.session_manager.db.get_all_admin_groups()
                if not admin_groups:
                    await self.send_reply(user_id, "📋 没有管理员群聊", group_id)
                    return
                
                result_text = f"📋 管理员群聊列表 (共{len(admin_groups)}个):\n"
                for i, group in enumerate(admin_groups, 1):
                    result_text += f"{i}. {group['group_id']}\n"
                    if group['group_name']:
                        result_text += f"   名称: {group['group_name']}\n"
                    result_text += f"   添加者: {group['added_by']}\n"
                    result_text += f"   添加时间: {group['created_at']}\n\n"
                
                await self.send_reply(user_id, result_text, group_id)
            except Exception as e:
                logger.error(f"获取管理员群聊列表失败: {e}", exc_info=True)
                await self.send_reply(user_id, f"❌ 获取列表失败: {e}", group_id)
                
        elif action == 'info':
            if len(parts) < 3:
                await self.send_reply(user_id, "使用方法：/admin info <群聊ID>", group_id)
                return
            
            target_group_id = parts[2]
            try:
                info = self.session_manager.db.get_admin_group_info(target_group_id)
                if info:
                    result_text = f"""🔍 管理员群聊信息：
群聊ID: {info['group_id']}
群聊名称: {info['group_name'] or '未设置'}
添加者: {info['added_by']}
添加时间: {info['created_at']}"""
                else:
                    result_text = f"❌ 未找到管理员群聊: {target_group_id}"
                
                await self.send_reply(user_id, result_text, group_id)
            except Exception as e:
                logger.error(f"获取管理员群聊信息失败: {e}", exc_info=True)
                await self.send_reply(user_id, f"❌ 获取信息失败: {e}", group_id)
                
        elif action == 'status':
            # 检查当前群聊状态
            try:
                is_admin = self.session_manager.db.is_admin_group(group_id) if group_id else False
                status_text = f"""📊 当前群聊状态：
群聊ID: {group_id or '私聊'}
管理员群聊: {'✅ 是' if is_admin else '❌ 否'}

💡 说明：
- 管理员群聊：启用违禁词和违禁图检测
- 普通群聊：不进行内容过滤
- 只有主人可以管理管理员群聊"""
                
                await self.send_reply(user_id, status_text, group_id)
            except Exception as e:
                logger.error(f"获取管理员群聊状态失败: {e}", exc_info=True)
                await self.send_reply(user_id, f"❌ 获取状态失败: {e}", group_id)
                
        else:
            await self.send_reply(user_id, "未知操作，使用 add/remove/list/info/status", group_id)
    
    async def handle_mute_command(self, user_id: str, parts: List[str], group_id: str = None, data: dict = None):
        """处理禁言命令（/mute）
        支持：
        - /mute me <秒>    # 自己禁言
        - /mute uid <秒>   # 自己禁言（uid 作为别名）
        - /mute <用户ID> [秒]  # 管理员禁言他人
        - /mute @用户 [秒]  # 管理员通过@禁言他人
        """
        if not group_id:
            await self.send_reply(user_id, "❌ 此命令仅在群聊中可用", group_id)
            return
        
        if len(parts) < 2:
            await self.send_reply(user_id, "使用方法：\n/mute me <时长(秒)>\n/mute <用户ID或@用户> [时长(秒)]", group_id)
            return
        
        target_user = None
        
        # 尝试从@消息中提取用户ID
        if data:
            at_users = tl.extract_at_users_from_message(data, self_id=data.get('self_id'))
            if at_users:
                target_user = at_users[0]
        
        # 自己禁言（优先检查，因为 'me' 是特殊关键字）
        if parts[1].lower() == 'me' or parts[1] == str(user_id):
            if len(parts) < 3 or not parts[2].isdigit():
                await self.send_reply(user_id, "使用方法：/mute me <时长(秒)>", group_id)
                return
            target_user = str(user_id)
            duration = int(parts[2])
        else:
            # 如果没有从@中获取到，从命令参数中获取
            if not target_user:
                target_user = parts[1]
            # 如果使用了@，时长参数在parts[2]；如果使用用户ID，时长参数也在parts[2]（如果提供）
            duration = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 300  # 默认300秒（5分钟）
        
        # 限制时长范围：1秒到2592000秒（30天）
        if duration < 1:
            duration = 1
        elif duration > 2592000:
            duration = 2592000
        
        try:
            result = http_api.set_group_ban(group_id, target_user, duration)
            if result.get('status') == 'ok' or result.get('retcode') == 0:
                minutes = duration // 60
                seconds = duration % 60
                time_str = f"{minutes}分{seconds}秒" if seconds > 0 else f"{minutes}分钟"
                await self.send_reply(user_id, f"✅ 已禁言用户 {target_user}，时长：{time_str}", group_id)
                logger.info(f"禁言: 用户{user_id} 群{group_id} 目标{target_user} 时长{duration}秒")
            else:
                logger.error(f"禁言失败：{result.get('message', '未知错误')}")
                await self.send_reply(user_id, f"❌ 禁言失败：{result.get('message', '未知错误')}", group_id)
        except ValueError:
            await self.send_reply(user_id, "❌ 时长必须是数字", group_id)
        except Exception as e:
            logger.error(f"禁言用户失败: {e}", exc_info=True)
            await self.send_reply(user_id, f"❌ 禁言失败：{e}", group_id)
    
    async def handle_unmute_command(self, user_id: str, parts: List[str], group_id: str = None, data: dict = None):
        """处理解除禁言命令（/unmute）
        支持：
        - /unmute <用户ID>  # 通过用户ID解除禁言
        - /unmute @用户     # 通过@用户解除禁言
        """
        if not group_id:
            await self.send_reply(user_id, "❌ 此命令仅在群聊中可用", group_id)
            return
        
        target_user = None
        
        # 尝试从@消息中提取用户ID
        if data:
            at_users = tl.extract_at_users_from_message(data, self_id=data.get('self_id'))
            if at_users:
                target_user = at_users[0]
        
        # 如果没有从@中获取到，从命令参数中获取
        if not target_user:
            if len(parts) < 2:
                await self.send_reply(user_id, "使用方法：/unmute <用户ID或@用户>\n示例：/unmute 123456\n示例：/unmute @用户", group_id)
                return
            target_user = parts[1]
        
        try:
            # 通过设置时长为0来解除禁言
            result = http_api.set_group_ban(group_id, target_user, 0)
            if result.get('status') == 'ok' or result.get('retcode') == 0:
                await self.send_reply(user_id, f"✅ 已解除用户 {target_user} 的禁言", group_id)
                logger.info(f"解除禁言: 用户{user_id} 群{group_id} 目标{target_user}")
            else:
                await self.send_reply(user_id, f"❌ 解除禁言失败：{result.get('message', '未知错误')}", group_id)
        except Exception as e:
            logger.error(f"解除禁言失败: {e}", exc_info=True)
            await self.send_reply(user_id, f"❌ 解除禁言失败：{e}", group_id)
    
    async def handle_manager_command(self, user_id: str, parts: List[str], group_id: str = None, data: dict = None):
        """处理管理员用户管理命令（仅主人可用）"""
        if len(parts) < 2:
            await self.send_reply(user_id, "使用方法：/manager add/remove/list/check <用户ID或@用户>", group_id)
            return
        
        action = parts[1].lower()
        
        if action == 'add':
            target_user = None
            
            # 尝试从@消息中提取用户ID
            if data:
                at_users = tl.extract_at_users_from_message(data, self_id=data.get('self_id'))
                if at_users:
                    target_user = at_users[0]
            
            # 如果没有从@中获取到，从命令参数中获取
            if not target_user:
                if len(parts) < 3:
                    await self.send_reply(user_id, "请提供用户ID或@用户\n示例：/manager add 123456\n示例：/manager add @用户", group_id)
                    return
                target_user = parts[2]
            
            # 检查是否已经是管理员或主人
            user_level = self.db.get_user_level(target_user)
            if user_level:
                level_name = "主人" if user_level == 'master' else "管理员"
                await self.send_reply(user_id, f"⚠️ 用户 {target_user} 已经是{level_name}了", group_id)
                return
            
            try:
                self.db.add_admin_user(target_user, 'admin', str(user_id))
                await self.send_reply(user_id, f"✅ 已添加用户 {target_user} 为管理员", group_id)
                logger.info(f"添加管理员: 主人{user_id} 目标{target_user}")
            except Exception as e:
                logger.error(f"添加管理员失败: {e}", exc_info=True)
                await self.send_reply(user_id, f"❌ 添加管理员失败：{e}", group_id)
        
        elif action == 'remove':
            target_user = None
            
            # 尝试从@消息中提取用户ID
            if data:
                at_users = tl.extract_at_users_from_message(data, self_id=data.get('self_id'))
                if at_users:
                    target_user = at_users[0]
            
            # 如果没有从@中获取到，从命令参数中获取
            if not target_user:
                if len(parts) < 3:
                    await self.send_reply(user_id, "请提供用户ID或@用户\n示例：/manager remove 123456\n示例：/manager remove @用户", group_id)
                    return
                target_user = parts[2]
            
            # 检查是否是主人（主人不能被移除）
            if self.db.is_master(target_user):
                await self.send_reply(user_id, "❌ 无法移除主人权限", group_id)
                return
            
            # 检查是否在管理员列表中
            if not self.db.is_admin(target_user):
                await self.send_reply(user_id, f"⚠️ 用户 {target_user} 不是管理员", group_id)
                return
            
            try:
                self.db.remove_admin_user(target_user)
                await self.send_reply(user_id, f"✅ 已移除用户 {target_user} 的管理员权限", group_id)
                logger.info(f"移除管理员: 主人{user_id} 目标{target_user}")
            except Exception as e:
                logger.error(f"移除管理员失败: {e}", exc_info=True)
                await self.send_reply(user_id, f"❌ 移除管理员失败：{e}", group_id)
        
        elif action == 'list':
            try:
                admin_users = self.db.get_all_admin_users()
                if admin_users:
                    list_text = f"👑 管理员列表（共{len(admin_users)}人）：\n\n"
                    for i, admin in enumerate(admin_users, 1):
                        level_name = "主人" if admin['user_level'] == 'master' else "管理员"
                        list_text += f"{i}. {admin['user_id']} ({level_name})\n"
                        if admin.get('added_by'):
                            list_text += f"   添加者: {admin['added_by']}\n"
                        if admin.get('created_at'):
                            list_text += f"   时间: {admin['created_at']}\n"
                        list_text += "\n"
                else:
                    list_text = "📋 暂无管理员"
                
                await self.send_reply(user_id, list_text, group_id)
            except Exception as e:
                logger.error(f"获取管理员列表失败: {e}", exc_info=True)
                await self.send_reply(user_id, f"❌ 获取管理员列表失败：{e}", group_id)
        
        elif action == 'check':
            target_user = None
            
            # 尝试从@消息中提取用户ID
            if data:
                at_users = tl.extract_at_users_from_message(data, self_id=data.get('self_id'))
                if at_users:
                    target_user = at_users[0]
            
            # 如果没有从@中获取到，从命令参数中获取
            if not target_user:
                if len(parts) < 3:
                    await self.send_reply(user_id, "请提供用户ID或@用户\n示例：/manager check 123456\n示例：/manager check @用户", group_id)
                    return
                target_user = parts[2]
            
            try:
                user_level = self.db.get_user_level(target_user)
                if user_level == 'master':
                    check_text = f"🔍 用户 {target_user} 权限：👑 主人（拥有所有权限）"
                elif user_level == 'admin':
                    check_text = f"🔍 用户 {target_user} 权限：⚡ 管理员（违禁词、禁言、黑名单管理权限）"
                else:
                    check_text = f"🔍 用户 {target_user} 权限：👤 普通用户（无管理权限）"
                
                await self.send_reply(user_id, check_text, group_id)
            except Exception as e:
                logger.error(f"检查权限失败: {e}", exc_info=True)
                await self.send_reply(user_id, f"❌ 检查失败：{e}", group_id)
        
        else:
            await self.send_reply(user_id, "未知操作，使用 add/remove/list/check\n示例：/manager add @用户", group_id)
    
    async def handle_friend_command(self, user_id: str, parts: List[str], group_id: str = None):
        """处理好友请求审批命令（仅主人可用）"""
        try:
            if len(parts) < 2:
                await self.send_reply(user_id, "使用方法：/friend approve/reject/list <flag> [拒绝理由]", group_id)
                return
            
            action = parts[1].lower()
            
            if action == 'list':
                # 查看所有待审批的好友请求
                if not self.pending_friend_requests:
                    await self.send_reply(user_id, "📋 当前没有待审批的好友请求", group_id)
                    return
                
                result_text = f"📋 待审批的好友请求（共{len(self.pending_friend_requests)}个）：\n\n"
                for i, (flag, request_info) in enumerate(self.pending_friend_requests.items(), 1):
                    result_text += f"{i}. QQ号：{request_info['user_id']}\n"
                    result_text += f"   验证消息：{request_info['comment'] if request_info['comment'] else '（无）'}\n"
                    result_text += f"   申请时间：{request_info['time']}\n"
                    result_text += f"   标识：{flag}\n\n"
                
                await self.send_reply(user_id, result_text.strip(), group_id)
                
            elif action == 'approve':
                # 同意好友请求
                if len(parts) < 3:
                    await self.send_reply(user_id, "使用方法：/friend approve <flag>", group_id)
                    return
                
                flag = parts[2]
                if flag not in self.pending_friend_requests:
                    await self.send_reply(user_id, f"❌ 未找到标识为 {flag} 的好友请求", group_id)
                    return
                
                request_info = self.pending_friend_requests[flag]
                result = http_api.set_friend_add_request(flag=flag, approve=True, reason='')
                
                if result.get('status') == 'ok' or result.get('retcode') == 0:
                    # 删除已处理的请求
                    del self.pending_friend_requests[flag]
                    await self.send_reply(user_id, f"✅ 已同意用户 {request_info['user_id']} 的好友请求", group_id)
                    logger.info(f"同意好友: 用户{request_info['user_id']}")
                else:
                    await self.send_reply(user_id, f"❌ 处理好友请求失败: {result}", group_id)
                    logger.warning(f"处理好友请求失败: {result}")
                    
            elif action == 'reject':
                # 拒绝好友请求
                if len(parts) < 3:
                    await self.send_reply(user_id, "使用方法：/friend reject <flag> [拒绝理由]", group_id)
                    return
                
                flag = parts[2]
                reason = ' '.join(parts[3:]) if len(parts) > 3 else '已拒绝'
                
                if flag not in self.pending_friend_requests:
                    await self.send_reply(user_id, f"❌ 未找到标识为 {flag} 的好友请求", group_id)
                    return
                
                request_info = self.pending_friend_requests[flag]
                result = http_api.set_friend_add_request(flag=flag, approve=False, reason=reason)
                
                if result.get('status') == 'ok' or result.get('retcode') == 0:
                    # 删除已处理的请求
                    del self.pending_friend_requests[flag]
                    await self.send_reply(user_id, f"❌ 已拒绝用户 {request_info['user_id']} 的好友请求，理由：{reason}", group_id)
                    logger.info(f"拒绝好友: 用户{request_info['user_id']} 理由:{reason}")
                else:
                    await self.send_reply(user_id, f"❌ 处理好友请求失败: {result}", group_id)
                    logger.warning(f"处理好友请求失败: {result}")
            else:
                await self.send_reply(user_id, "使用方法：/friend approve/reject/list <flag> [拒绝理由]", group_id)
        except Exception as e:
            logger.error(f"处理好友审批命令时出错: {e}", exc_info=True)
            await self.send_reply(user_id, "❌ 处理命令时出错，请稍后再试", group_id)
    
    async def handle_music_command(self, user_id: str, parts: List[str], group_id: str = None):
        """处理音乐命令"""
        try:
            if len(parts) < 2:
                await self.send_reply(user_id, "使用方法：/music <歌名>\n示例：/music 稻香", group_id)
                return
            
            song_name = ' '.join(parts[1:]).strip()
            if not song_name:
                await self.send_reply(user_id, "❌ 请输入歌曲名称", group_id)
                return
            
            # 发送搜索中的提示
            await self.send_reply(user_id, f" 小喵全力搜索中...", group_id)
            
            # 使用异步方式搜索歌曲并获取 songmid、歌名、歌手（不阻塞其他消息处理）
            loop = asyncio.get_event_loop()
            search_result = await loop.run_in_executor(None, tl.get_songmid, song_name)
            if not search_result:
                await self.send_reply(user_id, f"未找到相关歌曲哦~", group_id)
                return
            songmid, matched_name, singer = search_result

            # 使用异步方式获取播放链接（与原先相同接口；用于校验是否可播）
            play_url = await loop.run_in_executor(None, tl.get_play_url, songmid)
            if not play_url:
                await self.send_reply(user_id, f"该歌曲版权受限，小喵也无能为力~", group_id)
                return

            if singer:
                title_for_link = f"《{matched_name}》--{singer}"
            else:
                title_for_link = f"《{matched_name}》"

            token = register_music_play(songmid, title_for_link)
            base = MUSIC_WEB_PUBLIC_BASE.rstrip("/")
            page_url = f"{base}/music/{token}"
            await self.send_reply(
                user_id,
                f"{title_for_link}\n{page_url}",
                group_id,
            )
            
        except Exception as e:
            logger.error(f"处理音乐命令失败: {e}", exc_info=True)
            await self.send_reply(user_id, f"❌ 处理失败：{str(e)}", group_id)
    
    async def send_record(self, user_id: str, file_url: str, group_id: str = None):
        """发送语音消息
        
        Args:
            user_id: 用户ID
            file_url: 文件URL（可以是本地路径 file:// 或网络URL http://）
            group_id: 群ID（如果为None则发送私聊）
        """
        try:
            record_segment = [{
                "type": "record",
                "data": {
                    "file": file_url
                }
            }]
            
            if group_id:
                payload = {
                    "action": "send_group_msg",
                    "params": {
                        "group_id": group_id,
                        "message": record_segment
                    }
                }
            else:
                payload = {
                    "action": "send_private_msg",
                    "params": {
                        "user_id": user_id,
                        "message": record_segment
                    }
                }
            
            await self.send(payload)
            logger.info(f"发送语音消息成功: {file_url} (目标: {'群' + str(group_id) if group_id else '私聊' + str(user_id)})")
        except Exception as e:
            logger.error(f"发送语音消息失败: {e}", exc_info=True)
            raise
    
    async def handle_gift_command(self, user_id: str, parts: List[str], group_id: str = None):
        """处理领取礼包命令"""
        try:
            # 检查权限（管理员和主人专用命令）
            user_level = self.db.get_user_level(str(user_id))
            is_admin = user_level in ['master', 'admin']
            
            if len(parts) < 2:
                help_text = """使用方法：/gift <操作> [参数]

操作：
  help                 # 查看如何获取URL（显示教程图片）
  bind <url> [备注]    # 绑定礼包URL（输入index URL会自动转换为gift URL保存）
  unbind <编号|起始-结束|url>  # 解绑指定URL（可使用编号、编号范围如1-5，或完整URL，或使用 all 解绑所有）
  list                 # 查看已绑定的URL列表（显示编号）
  claim <url>          # 领取指定URL的礼包
  claimall             # 批量领取所有已绑定的礼包"""
                
                if is_admin:
                    help_text += """
  generate [数量]  # 批量生成并自动绑定礼包URL（管理员/主人，使用自己的user_id）"""
                
                user_level = self.db.get_user_level(str(user_id))
                is_master = user_level == 'master'
                if is_master:
                    help_text += """
  getall          # 领取所有用户绑定的礼包URL（仅主人）
  alllist         # 展示所有用户绑定的URL列表（仅主人，包含添加者信息）
  delete <url>    # 删除指定URL的绑定（仅主人，不验证user_id）"""
                
                help_text += """

示例：
  /gift help                  # 查看如何获取URL
  /gift bind http://meishi.wechat.123u.com/meishi/index?openid=******** 主账号
  /gift list                  # 查看绑定列表（会显示编号）
  /gift claim http://meishi.wechat.123u.com/meishi/gift?openid=********
  /gift claimall              # 批量领取自己的所有礼包
  /gift unbind 1              # 根据编号解绑
  /gift unbind 1-5            # 批量解绑编号1到5
  /gift unbind all            # 解绑所有"""
                
                if is_admin:
                    help_text += """
  /gift generate 10           # 为自己生成10个礼包URL"""
                
                if is_master:
                    help_text += """
  /gift getall                # 领取所有用户绑定的礼包（仅主人）
  /gift alllist               # 展示所有用户绑定的URL列表（仅主人，包含添加者信息）
  /gift delete <url>          # 删除指定URL的绑定（仅主人，不验证user_id）"""
                
                await self.send_reply(user_id, help_text, group_id)
                return
            
            action = parts[1].lower()
            
            # 管理员专用命令
            if action == 'generate':
                if not is_admin:
                    await self.send_reply(user_id, self.get_permission_denied_message('admin'), group_id)
                    return
                
                # 批量生成礼包URL
                try:
                    # 解析参数：数量 [user_id]
                    count = 1
                    target_user_id = str(user_id)  # 默认使用发送命令的用户ID
                    
                    if len(parts) > 2:
                        # 尝试解析第一个参数为数量
                        try:
                            count = int(parts[2].strip())
                            # 如果还有第三个参数，则作为user_id
                            if len(parts) > 3:
                                specified_user_id = parts[3].strip()
                                # 检查权限：只有主人才能为其他人生成
                                if specified_user_id != str(user_id):
                                    user_level = self.db.get_user_level(str(user_id))
                                    if user_level != 'master':
                                        await self.send_reply(user_id, self.get_permission_denied_message('master'), group_id)
                                        return
                                target_user_id = specified_user_id
                        except ValueError:
                            # 如果第一个参数不是数字，可能是user_id（数量默认为1）
                            specified_user_id = parts[2].strip()
                            # 检查权限：只有主人才能为其他人生成
                            if specified_user_id != str(user_id):
                                user_level = self.db.get_user_level(str(user_id))
                                if user_level != 'master':
                                    await self.send_reply(user_id, self.get_permission_denied_message('master'), group_id)
                                    return
                            target_user_id = specified_user_id
                    
                    if count <= 0 or count > 100:
                        await self.send_reply(user_id, "❌ 生成数量必须在1-100之间", group_id)
                        return
                    
                    import time
                    import re
                    index_base_url = "http://meishi.wechat.123u.com/meishi/index"  # 获取序列号的URL
                    gift_base_url = "http://meishi.wechat.123u.com/meishi/gift"  # 领取礼包的URL
                    generated_data = []  # 存储 (gift_url, sequence_code) 元组
                    bind_success_count = 0
                    bind_failed_count = 0
                    
                    for i in range(count):
                        # 生成openid：时间戳（精确到毫秒）+ 序号
                        timestamp = int(time.time() * 1000)  # 毫秒时间戳
                        openid = f"{timestamp}{i}"
                        
                        # 使用 index URL 获取序列号
                        index_url = f"{index_base_url}?openid={openid}"
                        # 使用 gift URL 用于领取（绑定到数据库）
                        gift_url = f"{gift_base_url}?openid={openid}"
                        
                        # 访问 index URL 并解析HTML获取序列号
                        sequence_code = None
                        try:
                            response = requests.get(index_url, timeout=10)
                            if response.status_code == 200:
                                html_content = response.text
                                # 使用正则表达式提取序列号（只匹配大写字母和数字的组合，排除中文）
                                # 匹配 <span style="color: red;">序列号</span>，但序列号只包含大写字母和数字
                                # 排除中文和其他字符，只匹配类似 WXBINDXT5MSJ 的格式
                                match = re.search(r'<span[^>]*style="color:\s*red[^"]*"[^>]*>([A-Z0-9]{8,})</span>', html_content)
                                if match:
                                    sequence_code = match.group(1).strip()
                                else:
                                    # 尝试其他可能的格式：在span标签中查找大写字母和数字的组合
                                    match = re.search(r'<span[^>]*>([A-Z0-9]{8,})</span>', html_content)
                                    if match:
                                        sequence_code = match.group(1).strip()
                        except Exception as e:
                            logger.warning(f"访问URL失败或解析失败: {index_url}, 错误: {e}")
                        
                        # 只有解析成功时才自动绑定 gift URL 到当前账号
                        binding_id = None
                        if sequence_code:
                            note = f"自动生成_{i+1}"
                            bind_success = self.db.add_gift_binding(target_user_id, gift_url, note)
                            if bind_success:
                                bind_success_count += 1
                                # 获取刚插入的绑定ID
                                bindings = self.db.get_gift_bindings(target_user_id)
                                for binding in bindings:
                                    if binding['gift_url'] == gift_url:
                                        binding_id = binding['id']
                                        break
                            else:
                                bind_failed_count += 1
                        
                        generated_data.append((gift_url, sequence_code, binding_id))
                        # 稍微延迟，确保时间戳不同
                        await asyncio.sleep(0.1)  # 增加延迟，避免请求过快
                    
                    # 格式化输出
                    success_count = 0
                    failed_count = 0
                    
                    for i, (url, seq_code, bid) in enumerate(generated_data, 1):
                        if seq_code:
                            success_count += 1
                        else:
                            failed_count += 1
                    
                    if target_user_id == str(user_id):
                        user_display = "您"
                    else:
                        user_display = f"用户 {target_user_id}"
                    
                    if bind_success_count > 0:
                        result_text = f"✅ 已为{user_display}生成 {count} 个礼包URL\n\n"
                    else:
                        result_text = f"⚠️ 已为{user_display}生成 {count} 个礼包URL（解析失败，未绑定）\n\n"
                    generated_url=""
                    # 输出序列号列表
                    for i, (gift_url, seq_code, binding_id) in enumerate(generated_data, 1):
                        if seq_code:
                            if binding_id:
                                result_text += f"{i}. 编号: {binding_id} 序列号: {seq_code}\n"
                            else:
                                result_text += f"{i}. 序列号: {seq_code}\n"
                            generated_url += f"{gift_url}\n"
                        else:
                            result_text += f"{i}. 序列号: ❌ 解析失败\n"
                    
                    if bind_success_count > 0:
                        result_text += f"\n💡 使用提示：进入游戏->美食活动->奖品兑换->礼品卡兑换->输入序列号"
                        result_text += f"\n⚠️ 重要提醒：第二天凌晨两点之前序列号未绑定会自动失效，请不要再使用已失效的序列号"
                    
                    await self.send_reply(user_id, result_text, group_id)
                    if target_user_id == str(user_id):
                        logger.info(f"生成礼包URL: 管理员{user_id} 生成{count} 解析{success_count} 绑定{bind_success_count}")
                        logger.info(f"生成礼包URL: {generated_url}")
                    else:
                        logger.info(f"生成礼包URL: 主人{user_id} 为用户{target_user_id} 生成{count} 解析{success_count} 绑定{bind_success_count}")
                        logger.info(f"生成礼包URL: {generated_url}")
                except ValueError:
                    await self.send_reply(user_id, "❌ 数量必须是有效的整数\n使用方法：/gift generate [数量] [user_id]\n示例：/gift generate 10\n示例：/gift generate 10 123456789（仅主人）", group_id)
                except Exception as e:
                    logger.error(f"生成礼包URL失败: {e}", exc_info=True)
                    await self.send_reply(user_id, f"❌ 生成失败：{str(e)}", group_id)
                return
            
            if action == 'help':
                # 发送帮助图片
                # 获取当前文件所在目录（src目录）
                current_dir = os.path.dirname(os.path.abspath(__file__))
                # 图片应该在 src/images/GiftHelp.png
                image_path = os.path.join(current_dir, 'images', 'GiftHelp.png')
                
                if not os.path.exists(image_path):
                    await self.send_reply(user_id, "❌ 帮助图片文件不存在，请联系管理员", group_id)
                    logger.error(f"帮助图片文件不存在: {image_path}")
                    return
                
                try:
                    with open(image_path, 'rb') as f:
                        b64 = base64.b64encode(f.read()).decode('ascii')
                    file_value = f"base64://{b64}"
                    
                    help_text = """📖 礼包绑定方式：

方式一：未绑定微信(联系主人生成)
使用 /gift generate [数量] 生成序列号
然后在游戏中：进入游戏->美食活动->奖品兑换->礼品卡兑换->输入序列号

方式二：已绑定微信
按照图片中的步骤操作获取URL
然后使用 /gift bind <url> [备注] 绑定URL"""
                    
                    msg_payload = [
                        {"type": "image", "data": {"file": file_value, "summary": "[如何获取URL教程]"}},
                        {"type": "text", "data": {"text": help_text}}
                    ]
                    await self.send_reply(user_id, group_id=group_id, segments=msg_payload)
                    logger.info(f"查看教程: 用户{user_id}")
                except Exception as e:
                    logger.error(f"发送帮助图片失败: {e}", exc_info=True)
                    await self.send_reply(user_id, "❌ 发送帮助图片失败，请稍后再试", group_id)
                return
            
            if action == 'bind':
                # 绑定URL（将index URL转换为gift URL）
                if len(parts) < 3:
                    await self.send_reply(user_id, "使用方法：/gift bind <url> [备注]\n示例：/gift bind 你的URL 主账号", group_id)
                    return
                
                input_url = parts[2].strip()
                if not input_url:
                    await self.send_reply(user_id, "❌ 请输入有效的URL", group_id)
                    return
                
                # 将 index URL 转换为 gift URL
                # 如果输入的是 index URL，转换为 gift URL
                if '/meishi/index' in input_url:
                    gift_url = input_url.replace('/meishi/index', '/meishi/gift')
                elif '/meishi/gift' in input_url:
                    # 如果已经是 gift URL，直接使用
                    gift_url = input_url
                else:
                    # 如果URL格式不正确，尝试替换
                    if 'meishi/index' in input_url:
                        gift_url = input_url.replace('meishi/index', 'meishi/gift')
                    else:
                        # 无法识别，返回错误
                        await self.send_reply(user_id, "❌ URL格式不正确，请输入有效的礼包URL（包含 /meishi/index 或 /meishi/gift）", group_id)
                        return
                
                # 可选：备注信息
                note = ' '.join(parts[3:]) if len(parts) > 3 else ''
                
                success = self.db.add_gift_binding(str(user_id), gift_url, note)
                if success:
                    note_text = f"\n📝 备注: {note}" if note else ""
                    await self.send_reply(user_id, f"✅ 已成功绑定URL{note_text}\n📎 {gift_url}", group_id)
                    logger.info(f"绑定URL: 用户{user_id} 备注:{note}")
                else:
                    await self.send_reply(user_id, f"⚠️ URL已存在或绑定失败", group_id)
            
            elif action == 'unbind':
                # 解绑URL（支持编号、编号范围或URL）
                if len(parts) < 3:
                    await self.send_reply(user_id, "使用方法：/gift unbind <编号|起始编号-结束编号|url>\n示例：\n  /gift unbind 1              # 解绑编号1\n  /gift unbind 1-5            # 解绑编号1到5\n  /gift unbind http://...     # 解绑指定URL\n  /gift unbind all            # 解绑所有", group_id)
                    return
                
                identifier = ' '.join(parts[2:]).strip()
                
                # 检查是否是数字（编号）
                if identifier.lower() == 'all':
                    # 解绑所有
                    success = self.db.remove_gift_binding(str(user_id))
                    if success:
                        await self.send_reply(user_id, "✅ 已解绑所有URL", group_id)
                        logger.info(f"解绑所有URL: 用户{user_id}")
                    else:
                        await self.send_reply(user_id, "⚠️ 没有找到要解绑的URL", group_id)
                elif '-' in identifier and identifier.count('-') == 1:
                    # 批量解绑：起始编号-结束编号
                    try:
                        start_str, end_str = identifier.split('-')
                        start_id = int(start_str.strip())
                        end_id = int(end_str.strip())
                        
                        # 验证编号范围
                        if start_id < 1 or end_id < 1:
                            await self.send_reply(user_id, "❌ 编号必须大于0", group_id)
                            return
                        
                        if start_id > end_id:
                            await self.send_reply(user_id, "❌ 起始编号不能大于结束编号", group_id)
                            return
                        
                        # 执行批量解绑
                        count = self.db.remove_gift_bindings_by_range(str(user_id), start_id, end_id)
                        if count > 0:
                            await self.send_reply(user_id, f"✅ 已批量解绑编号 {start_id}-{end_id}，共 {count} 个URL", group_id)
                            logger.info(f"批量解绑: 用户{user_id} 编号{start_id}-{end_id} 共{count}个")
                        else:
                            await self.send_reply(user_id, f"⚠️ 没有找到编号 {start_id}-{end_id} 范围内的URL", group_id)
                    except ValueError:
                        await self.send_reply(user_id, "❌ 编号格式错误，请使用：起始编号-结束编号（如：1-5）", group_id)
                elif identifier.isdigit():
                    # 根据编号解绑
                    binding_id = int(identifier)
                    success = self.db.remove_gift_binding(str(user_id), binding_id=binding_id)
                    if success:
                        await self.send_reply(user_id, f"✅ 已解绑编号 {binding_id} 的URL", group_id)
                        logger.info(f"解绑: 用户{user_id} 编号{binding_id}")
                    else:
                        await self.send_reply(user_id, f"⚠️ 没有找到编号 {binding_id} 的URL", group_id)
                else:
                    # 根据URL解绑
                    success = self.db.remove_gift_binding(str(user_id), gift_url=identifier)
                    if success:
                        await self.send_reply(user_id, f"✅ 已解绑URL: {identifier}", group_id)
                        logger.info(f"解绑: 用户{user_id} URL:{identifier}")
                    else:
                        await self.send_reply(user_id, "⚠️ 没有找到要解绑的URL", group_id)
            
            elif action == 'list':
                # 查看绑定列表
                bindings = self.db.get_gift_bindings(str(user_id))
                if bindings:
                    # 检查用户权限，管理员和主人可以看到URL
                    user_level = self.db.get_user_level(str(user_id))
                    is_admin = user_level in ['master', 'admin']
                    
                    result_text = f"📋 已绑定的URL列表（共{len(bindings)}个）：\n\n"
                    for binding in bindings:
                        result_text += f"编号 {binding['id']}."
                        if binding.get('note'):
                            result_text += f" 备注: {binding['note']}"
                        # 管理员和主人可以看到URL
                        if is_admin:
                            result_text += f"\n   URL: {binding['gift_url']}"
                        result_text += f"\n   绑定时间: {binding['created_at']}\n\n"
                    result_text += "💡 使用 /gift unbind <编号> 可以根据编号解绑\n💡 使用 /gift unbind <起始-结束> 可以批量解绑（如：/gift unbind 1-5）"
                    await self.send_reply(user_id, result_text.strip(), group_id)
                else:
                    await self.send_reply(user_id, "📋 您还没有绑定任何URL\n使用 /gift bind <url> [备注] 进行绑定", group_id)
            
            elif action == 'alllist':
                # 展示所有用户绑定的URL列表（仅主人）
                user_level = self.db.get_user_level(str(user_id))
                if user_level != 'master':
                    await self.send_reply(user_id, self.get_permission_denied_message('master'), group_id)
                    return
                
                # 获取所有用户的绑定
                all_bindings = self.db.get_all_gift_bindings()
                if all_bindings:
                    # 按用户分组统计
                    user_stats = {}
                    for binding in all_bindings:
                        uid = binding['user_id']
                        if uid not in user_stats:
                            user_stats[uid] = []
                        user_stats[uid].append(binding)
                    
                    result_text = f"📋 所有用户绑定的URL列表（共{len(all_bindings)}个，涉及{len(user_stats)}个用户）：\n\n"
                    
                    # 按用户分组显示
                    for uid, bindings in sorted(user_stats.items()):
                        result_text += f"👤 用户 {uid}（共{len(bindings)}个）：\n"
                        for binding in bindings:
                            result_text += f"  编号 {binding['id']}."
                            if binding.get('note'):
                                result_text += f" 备注: {binding['note']}"
                            result_text += f"\n  URL: {binding['gift_url']}\n"
                            result_text += f"  绑定时间: {binding['created_at']}\n\n"
                        result_text += "\n"
                    
                    result_text = result_text.strip()
                    await self.send_reply(user_id, result_text, group_id)
                    logger.info(f"查看所有URL列表: 主人{user_id}")
                else:
                    await self.send_reply(user_id, "❌ 系统中还没有任何绑定的URL", group_id)
            
            elif action == 'claim':
                # 领取指定URL的礼包
                if len(parts) < 3:
                    await self.send_reply(user_id, "使用方法：/gift claim <url>\n示例：/gift claim http://meishi.wechat.123u.com/meishi/gift?openid=1529182125", group_id)
                    return
                
                index_url = ' '.join(parts[2:]).strip()
                if not index_url:
                    await self.send_reply(user_id, "❌ 请输入有效的URL", group_id)
                    return
                
                # 调用API领取礼包
                result = http_api.claim_gift(index_url)
                ret = result.get('ret', -1)
                msg = result.get('msg', '未知错误')
                
                if ret == 0:
                    await self.send_reply(user_id, f"✅ 礼包领取成功！\n📝 {msg}", group_id)
                    logger.info(f"领取成功: 用户{user_id}")
                elif ret == 1:
                    # 检查是否是未绑定账号的情况
                    if "请先绑定游戏角色" in msg:
                        # 从数据库中删除该URL绑定
                        if self.db.remove_gift_binding(str(user_id), gift_url=index_url):
                            await self.send_reply(user_id, f"⚠️ {msg}\n已自动删除该URL绑定", group_id)
                            logger.info(f"用户{user_id} URL未绑定已删除")
                        else:
                            await self.send_reply(user_id, f"⚠️ {msg}\n尝试删除绑定失败", group_id)
                            logger.warning(f"用户{user_id} 删除绑定失败")
                    else:
                        # 已领取过的情况
                        await self.send_reply(user_id, f"⏰ {msg}", group_id)
                        logger.info(f"用户{user_id} 已领取过")
                else:
                    await self.send_reply(user_id, f"❌ 领取失败：{msg}", group_id)
                    logger.warning(f"用户{user_id} 领取失败: {result}")
            
            elif action == 'claimall':
                # 批量领取所有已绑定的礼包
                bindings = self.db.get_gift_bindings(str(user_id))
                if not bindings:
                    await self.send_reply(user_id, "❌ 您还没有绑定任何URL\n使用 /gift bind <url> [备注] 进行绑定", group_id)
                    return
                
                success_count = 0
                already_claimed_count = 0
                failed_count = 0
                unbound_count = 0  # 未绑定账号的数量
                
                for binding in bindings:
                    index_url = binding['gift_url']
                    result = http_api.claim_gift(index_url)
                    ret = result.get('ret', -1)
                    msg = result.get('msg', '')
                    
                    if ret == 0:
                        success_count += 1
                    elif ret == 1:
                        # 检查是否是未绑定账号的情况
                        if "请先绑定游戏角色" in msg:
                            # 从数据库中删除该URL绑定
                            if self.db.remove_gift_binding(str(user_id), gift_url=index_url):
                                unbound_count += 1
                                logger.info(f"用户{user_id} URL未绑定已删除")
                            else:
                                failed_count += 1
                                logger.warning(f"用户{user_id} 删除绑定失败")
                        else:
                            already_claimed_count += 1
                    else:
                        failed_count += 1
                    
                    # 避免请求过快，稍作延迟
                    await asyncio.sleep(0.5)
                
                # 简化输出，只显示统计信息
                result_text = f"🎁 批量领取完成：成功 {success_count}，已领取 {already_claimed_count}，未绑定已删除 {unbound_count}，失败 {failed_count}"
                await self.send_reply(user_id, result_text, group_id)
                logger.info(f"批量领取完成: 用户{user_id} 成功{success_count} 已领{already_claimed_count} 删除{unbound_count} 失败{failed_count}")
            
            elif action == 'getall':
                # 领取所有用户绑定的礼包（仅主人）
                user_level = self.db.get_user_level(str(user_id))
                if user_level != 'master':
                    await self.send_reply(user_id, self.get_permission_denied_message('master'), group_id)
                    return
                
                # 获取所有用户的礼包绑定
                all_bindings = self.db.get_all_gift_bindings()
                if not all_bindings:
                    await self.send_reply(user_id, "❌ 系统中还没有任何绑定的URL", group_id)
                    return
                
                success_count = 0
                already_claimed_count = 0
                failed_count = 0
                unbound_count = 0  # 未绑定账号的数量
                user_stats = {}  # 统计每个用户的领取情况
                
                result_text = f"🎁 开始为所有用户批量领取礼包（共{len(all_bindings)}个URL）...\n\n"
                
                for binding in all_bindings:
                    index_url = binding['gift_url']
                    binding_user_id = binding['user_id']
                    
                    # 初始化用户统计
                    if binding_user_id not in user_stats:
                        user_stats[binding_user_id] = {
                            'success': 0,
                            'already_claimed': 0,
                            'failed': 0,
                            'unbound': 0
                        }
                    
                    result = http_api.claim_gift(index_url)
                    ret = result.get('ret', -1)
                    msg = result.get('msg', '')
                    
                    if ret == 0:
                        success_count += 1
                        user_stats[binding_user_id]['success'] += 1
                    elif ret == 1:
                        # 检查是否是未绑定账号的情况
                        if "请先绑定游戏角色" in msg:
                            # 从数据库中删除该URL绑定
                            if self.db.remove_gift_binding(binding_user_id, gift_url=index_url):
                                unbound_count += 1
                                user_stats[binding_user_id]['unbound'] += 1
                                logger.info(f"用户{binding_user_id} URL未绑定已删除")
                            else:
                                failed_count += 1
                                user_stats[binding_user_id]['failed'] += 1
                                logger.warning(f"用户{binding_user_id} 删除绑定失败")
                        else:
                            already_claimed_count += 1
                            user_stats[binding_user_id]['already_claimed'] += 1
                    else:
                        failed_count += 1
                        user_stats[binding_user_id]['failed'] += 1
                    
                    # 避免请求过快，稍作延迟
                    await asyncio.sleep(0.5)
                
                # 格式化输出统计信息
                result_text += f"📊 总体统计：\n"
                result_text += f"   ✅ 成功：{success_count}\n"
                result_text += f"   ⏰ 已领取：{already_claimed_count}\n"
                result_text += f"   ⚠️ 未绑定已删除：{unbound_count}\n"
                result_text += f"   ❌ 失败：{failed_count}\n\n"
                
                # 显示每个用户的统计（如果有多个用户）
                if len(user_stats) > 1:
                    result_text += f"📋 各用户统计（共{len(user_stats)}个用户）：\n"
                    for uid, stats in user_stats.items():
                        total = stats['success'] + stats['already_claimed'] + stats['unbound'] + stats['failed']
                        result_text += f"   用户 {uid}：成功 {stats['success']}，已领取 {stats['already_claimed']}，未绑定已删除 {stats['unbound']}，失败 {stats['failed']}（共{total}）\n"
                
                await self.send_reply(user_id, result_text.strip(), group_id)
                logger.info(f"主人批量领取完成: 主人{user_id} 成功{success_count} 已领{already_claimed_count} 删除{unbound_count} 失败{failed_count} 用户{len(user_stats)}")
            
            elif action == 'delete':
                # 删除指定URL的绑定（仅主人，不验证user_id）
                user_level = self.db.get_user_level(str(user_id))
                if user_level != 'master':
                    await self.send_reply(user_id, self.get_permission_denied_message('master'), group_id)
                    return
                
                if len(parts) < 3:
                    await self.send_reply(user_id, "使用方法：/gift delete <url>\n示例：/gift delete http://meishi.wechat.123u.com/meishi/gift?openid=1529182125", group_id)
                    return
                
                gift_url = ' '.join(parts[2:]).strip()
                if not gift_url:
                    await self.send_reply(user_id, "❌ 请输入有效的URL", group_id)
                    return
                
                # 执行删除（不验证user_id）
                count = self.db.remove_gift_binding_by_url_master(gift_url)
                if count > 0:
                    await self.send_reply(user_id, f"✅ 已删除URL绑定（共 {count} 个），URL: {gift_url}", group_id)
                    logger.info(f"删除URL绑定: 主人{user_id} URL:{gift_url} 共{count}个")
                else:
                    await self.send_reply(user_id, f"⚠️ 没有找到该URL的绑定: {gift_url}", group_id)
            
            else:
                user_level = self.db.get_user_level(str(user_id))
                is_master = user_level == 'master'
                if is_master:
                    await self.send_reply(user_id, "未知操作。主人可用：bind / unbind / list / alllist / claim / claimall / getall / delete / generate 等子命令。", group_id)
                else:
                    await self.send_reply(user_id, "未知操作。可用子命令：bind / unbind / list / claim / claimall 等。", group_id)
        except Exception as e:
            logger.error(f"处理领取礼包命令时出错: {e}", exc_info=True)
            await self.send_reply(user_id, "❌ 处理命令时出错，请稍后再试", group_id)
    
    async def handle_pull_logs_command(self, user_id: str, date_param: str = None, group_id: str = None):
        """处理拉取日志命令（仅主人可用）
        
        Args:
            user_id: 用户ID
            date_param: 日期参数（格式：YYYY-MM-DD），如果指定日期，则只拉取对应日期的日志，不指定则拉取所有日志
            group_id: 群组ID（可选）
        """
        import zipfile
        import tempfile
        import shutil
        
        try:
            # 获取项目根目录（src的父目录）
            current_dir = os.path.dirname(os.path.abspath(__file__))
            project_root = os.path.dirname(current_dir)
            logs_dir = os.path.join(project_root, "logs")
            
            # 检查logs目录是否存在
            if not os.path.exists(logs_dir):
                await self.send_reply(user_id, "❌ logs目录不存在", group_id)
                return
            
            # 解析日期参数
            target_date = None
            if date_param:
                try:
                    # 验证日期格式
                    target_date = datetime.strptime(date_param, '%Y-%m-%d').date()
                except ValueError:
                    await self.send_reply(user_id, f"❌ 日期格式错误，请使用 YYYY-MM-DD 格式（例如：2025-01-21）", group_id)
                    return
            
            # 获取所有日志文件并筛选
            log_files = []
            for filename in os.listdir(logs_dir):
                file_path = os.path.join(logs_dir, filename)
                if not os.path.isfile(file_path):
                    continue
                
                # error.log 始终包含
                if filename == 'error.log':
                    log_files.append((filename, file_path))
                    continue
                
                # 如果指定了日期，只包含对应日期的日志文件
                if target_date:
                    # 检查是否是目标日期的日志文件（all-YYYY-MM-DD.log）
                    if filename.startswith('all-') and filename.endswith('.log'):
                        try:
                            # 提取日期部分：all-YYYY-MM-DD.log
                            date_str = filename[4:-4]  # 去掉 'all-' 和 '.log'
                            file_date = datetime.strptime(date_str, '%Y-%m-%d').date()
                            if file_date == target_date:
                                log_files.append((filename, file_path))
                        except ValueError:
                            # 无法解析日期，跳过
                            pass
                else:
                    # 不指定日期：包含所有日志文件
                    log_files.append((filename, file_path))
            
            if not log_files:
                date_hint = f"（日期：{date_param}）" if date_param else ""
                await self.send_reply(user_id, f"📋 logs目录下没有符合条件的日志文件{date_hint}", group_id)
                return
            
            # 发送开始提示
            date_info = f"（日期：{date_param}）" if date_param else ""
            await self.send_reply(user_id, f"📦 开始压缩日志文件，共 {len(log_files)} 个文件{date_info}...", group_id)
            
            # 创建临时压缩文件
            temp_dir = tempfile.gettempdir()
            zip_filename = f"logs_{date_param if date_param else 'all'}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip"
            zip_path = os.path.join(temp_dir, zip_filename)
            
            try:
                # 创建ZIP压缩包（兼容Windows和Ubuntu）
                with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                    for filename, file_path in log_files:
                        try:
                            # 将文件添加到压缩包，保持相对路径结构
                            zipf.write(file_path, filename)
                        except Exception as e:
                            logger.warning(f"添加文件到压缩包失败: {filename}, 错误: {e}")
                
                # 检查压缩包大小（最大50MB）
                zip_size = os.path.getsize(zip_path)
                max_size = 50 * 1024 * 1024  # 50MB
                if zip_size > max_size:
                    await self.send_reply(user_id, f"❌ 压缩包过大（{zip_size / 1024 / 1024:.2f}MB），超过50MB限制，请使用日期参数分批拉取", group_id)
                    os.remove(zip_path)
                    return
                
                # 发送压缩包
                await self.send_reply(user_id, f"📤 正在发送压缩包（{zip_size / 1024 / 1024:.2f}MB）...", group_id)
                result = http_api.send_private_file(self.master_user_id, zip_path, zip_filename)
                
                if result.get('status') == 'ok' or result.get('ret') == 0:
                    await self.send_reply(user_id, f"✅ 日志压缩包发送成功\n文件名: {zip_filename}\n包含文件: {len(log_files)} 个", group_id)
                    logger.info(f"成功发送日志压缩包到主人: {zip_filename} ({len(log_files)} 个文件)")
                else:
                    error_msg = result.get('message', result.get('msg', '未知错误'))
                    await self.send_reply(user_id, f"❌ 发送日志压缩包失败: {error_msg}", group_id)
                    logger.warning(f"发送日志压缩包失败: {zip_filename}, 错误: {error_msg}")
                
            finally:
                # 清理临时压缩文件
                try:
                    if os.path.exists(zip_path):
                        os.remove(zip_path)
                except Exception as e:
                    logger.warning(f"清理临时压缩文件失败: {zip_path}, 错误: {e}")
            
        except Exception as e:
            logger.error(f"拉取日志命令处理失败: {e}", exc_info=True)
            await self.send_reply(user_id, f"❌ 拉取日志失败: {str(e)}", group_id)
    
    async def handle_pull_message_command(self, user_id: str, message_id: str, group_id: str = None):
        """处理拉取消息命令（仅主人可用）
        
        Args:
            user_id: 用户ID
            message_id: 消息ID
            group_id: 群组ID（可选）
        """
        import tools as tl
        
        try:
            # 验证消息ID格式（应该是数字）
            try:
                int(message_id)
            except ValueError:
                await self.send_reply(user_id, f"❌ 消息ID格式错误，应为数字", group_id)
                return
            
            # 调用HTTP API获取消息
            await self.send_reply(user_id, f"📤 正在获取消息ID: {message_id}...", group_id)
            result = http_api.get_msg(int(message_id))
            
            if result.get('status') == 'ok' or result.get('ret') == 0:
                # 获取消息数据
                data = result.get('data', {})
                if data:
                    # 获取发送者信息
                    sender = data.get('sender', {})
                    sender_id = sender.get('user_id', '')
                    sender_name = sender.get('nickname') or sender.get('card') or str(sender_id)
                    
                    # 获取原始消息内容
                    message_value = data.get('message', '')
                    
                    # 构建消息段列表
                    segments = []
                    
                    # 添加发送者信息文本
                    sender_info = f"发送者: {sender_name} ({sender_id})\n"
                    segments.append({
                        "type": "text",
                        "data": {"text": sender_info}
                    })
                    
                    # 如果消息是段数组格式，直接使用原始段
                    if isinstance(message_value, list):
                        # 直接使用原始消息段
                        segments.extend(message_value)
                    else:
                        # 如果是字符串，解析后构建段
                        text_content, image_urls = tl.parse_message_segments(message_value)
                        if text_content:
                            segments.append({
                                "type": "text",
                                "data": {"text": text_content}
                            })
                        # 添加图片（如果有）
                        for img_url in image_urls:
                            segments.append({
                                "type": "image",
                                "data": {"file": img_url, "summary": "[图片]"}
                            })
                    
                    # 发送消息
                    await self.send_reply(user_id, group_id=group_id, segments=segments)
                    logger.info(f"成功获取消息ID {message_id} 的详情")
                else:
                    await self.send_reply(user_id, f"❌ 未找到消息ID: {message_id} 的数据", group_id)
            else:
                error_msg = result.get('message', result.get('msg', '未知错误'))
                await self.send_reply(user_id, f"❌ 获取消息失败: {error_msg}", group_id)
                logger.warning(f"获取消息ID {message_id} 失败: {error_msg}")
            
        except Exception as e:
            logger.error(f"拉取消息命令处理失败: {e}", exc_info=True)
            await self.send_reply(user_id, f"❌ 拉取消息失败: {str(e)}", group_id)
    
    async def handle_pull_image_command(self, user_id: str, file_name: str, group_id: str = None):
        """处理拉取图片命令（仅主人可用）
        
        Args:
            user_id: 用户ID
            file_name: 图片文件名
            group_id: 群组ID（可选）
        """
        try:
            await self.send_reply(user_id, f"📤 正在获取图片: {file_name}...", group_id)
            image_base64 = get_cached_image_base64(file_name)
            
            if not image_base64:
                await self.send_reply(user_id, f"❌ 未找到文件名为 {file_name} 的图片缓存", group_id)
                return
            
            # 构建图片消息段（使用 base64:// 格式）
            segments = [{
                "type": "image",
                "data": {
                    "file": f"base64://{image_base64}",
                    "summary": f"[图片: {file_name}]"
                }
            }]
            
            # 发送图片
            await self.send_reply(user_id, group_id=group_id, segments=segments)
            logger.info(f"成功发送缓存的图片: {file_name}")
            
        except Exception as e:
            logger.error(f"拉取图片命令处理失败: {e}", exc_info=True)
            await self.send_reply(user_id, f"❌ 拉取图片失败: {str(e)}", group_id)
    
    async def handle_push_delete_command(self, user_id: str, group_id: str = None):
        """处理清空缓存命令（仅主人可用）
        
        Args:
            user_id: 用户ID
            group_id: 群组ID（可选）
        """
        try:
            image_count = self.db.clear_cache_tables()
            if image_count < 0:
                await self.send_reply(user_id, "❌ 清空图片缓存失败，请查看日志", group_id)
                return
            await self.send_reply(
                user_id,
                f"✅ 已清空图片文件缓存\n📊 删除了 {image_count} 个文件（含遗留库表 image_cache 已删除）",
                group_id,
            )
            logger.info(f"用户 {user_id} 清空图片缓存：{image_count} 个文件")
            
        except Exception as e:
            logger.error(f"清空缓存命令处理失败: {e}", exc_info=True)
            await self.send_reply(user_id, f"❌ 清空缓存失败: {str(e)}", group_id)
    
    async def handle_push_cookie_command(self, user_id: str, parts: List[str], group_id: str = None):
        """处理更新Cookie命令（仅主人可用）
        
        Args:
            user_id: 用户ID
            parts: 命令参数列表
            group_id: 群组ID（可选）
        """
        try:
            if len(parts) < 3:
                await self.send_reply(
                    user_id,
                    "使用方法：/push cookie <cookie值>\n示例：/push cookie wxunionid=xxx; qm_keyst=xxx; ...",
                    group_id
                )
                return
            
            # 获取cookie值（从第三个参数开始，用空格连接）
            cookie_value = ' '.join(parts[2:]).strip()
            if not cookie_value:
                await self.send_reply(user_id, "❌ Cookie值不能为空", group_id)
                return
            
            # 更新config.py中的ACCOUNT_COOKIE
            config_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'config.py')
            
            try:
                # 读取config.py文件
                with open(config_path, 'r', encoding='utf-8') as f:
                    lines = f.readlines()
                
                # 逐行处理，保留注释和格式
                new_lines = []
                updated = False
                for line in lines:
                    # 更新ACCOUNT_COOKIE（保留注释）
                    if line.strip().startswith('ACCOUNT_COOKIE'):
                        # 保留注释
                        comment_match = re.search(r'#.*$', line)
                        comment = comment_match.group(0) if comment_match else ''
                        # 转义cookie值中的引号
                        escaped_cookie = cookie_value.replace('"', '\\"')
                        new_lines.append(f'ACCOUNT_COOKIE = "{escaped_cookie}"{comment}\n')
                        updated = True
                    else:
                        # 保留其他行不变
                        new_lines.append(line)
                
                if not updated:
                    # 如果没有找到ACCOUNT_COOKIE行，在文件末尾添加
                    escaped_cookie = cookie_value.replace('"', '\\"')
                    new_lines.append(f'\n# 音乐配置\nACCOUNT_COOKIE = "{escaped_cookie}"\n')
                
                # 写入文件
                with open(config_path, 'w', encoding='utf-8') as f:
                    f.writelines(new_lines)
                
                # 重新加载config模块以应用新配置
                import importlib
                import config
                importlib.reload(config)
                
                await self.send_reply(
                    user_id,
                    "✅ 已更新ACCOUNT_COOKIE配置\n💡 新配置将在下次重启后生效，或重新导入config模块后生效",
                    group_id
                )
                logger.info(f"用户 {user_id} 更新了ACCOUNT_COOKIE配置")
                
            except Exception as e:
                logger.error(f"更新Cookie配置失败: {e}", exc_info=True)
                await self.send_reply(user_id, f"❌ 更新Cookie配置失败: {str(e)}", group_id)
                
        except Exception as e:
            logger.error(f"处理更新Cookie命令失败: {e}", exc_info=True)
            await self.send_reply(user_id, f"❌ 处理失败: {str(e)}", group_id)
    
    def _generate_text_image(self, text: str, max_width: int = 1200, line_height: int = 30, padding: int = 20) -> bytes:
        """生成文本图片，支持emoji
        
        Args:
            text: 要生成的文本内容
            max_width: 图片最大宽度
            line_height: 行高
            padding: 内边距
        
        Returns:
            bytes: 图片的字节数据（PNG格式）
        """
        try:
            # 尝试加载支持emoji的字体
            font = None
            emoji_font = None
            
            try:
                # Windows 系统字体路径
                if sys.platform == 'win32':
                    # 优先使用微软雅黑（支持中文和部分emoji）
                    font_path = "C:/Windows/Fonts/msyh.ttc"  # 微软雅黑
                    if not os.path.exists(font_path):
                        font_path = "C:/Windows/Fonts/simhei.ttf"  # 黑体
                    
                    # 尝试加载emoji字体
                    emoji_font_paths = [
                        "C:/Windows/Fonts/seguiemj.ttf",  # Segoe UI Emoji
                        "C:/Windows/Fonts/segmdl2.ttf",   # Segoe MDL2 Assets (备用)
                    ]
                    for emoji_path in emoji_font_paths:
                        if os.path.exists(emoji_path):
                            try:
                                emoji_font = ImageFont.truetype(emoji_path, 20)
                                break
                            except Exception:
                                continue
                else:
                    # Linux/Mac 系统字体路径
                    # 优先尝试支持中文的字体
                    font_paths = [
                        # macOS字体
                        "/System/Library/Fonts/PingFang.ttc",
                        "/System/Library/Fonts/STHeiti Light.ttc",
                        "/System/Library/Fonts/STHeiti Medium.ttc",
                        # Linux常见中文字体路径
                        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
                        "/usr/share/fonts/truetype/noto/NotoSansCJK-Medium.ttc",
                        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
                        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
                        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                        "/usr/share/fonts/truetype/arphic/uming.ttc",
                        "/usr/share/fonts/truetype/arphic/ukai.ttc",
                        # 其他常见路径
                        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
                        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                    ]
                    
                    font_path = None
                    for path in font_paths:
                        if os.path.exists(path):
                            try:
                                # 尝试加载字体，验证是否可用
                                test_font = ImageFont.truetype(path, 20)
                                font_path = path
                                logger.info(f"使用字体: {path}")
                                break
                            except Exception as e:
                                logger.debug(f"字体 {path} 加载失败: {e}")
                                continue
                    
                    # 如果找不到字体，使用默认字体
                    if not font_path:
                        logger.warning("未找到合适的字体文件，使用默认字体（可能不支持中文和emoji）")
                    
                    # 尝试加载emoji字体
                    emoji_font_paths = [
                        # macOS
                        "/System/Library/Fonts/Apple Color Emoji.ttc",
                        # Linux Noto Emoji字体（多种可能路径）
                        "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf",
                        "/usr/share/fonts/truetype/noto/NotoEmoji-Regular.ttf",
                        "/usr/share/fonts/truetype/noto/NotoEmoji-Bold.ttf",
                        "/usr/share/fonts/opentype/noto/NotoColorEmoji.ttf",
                        "/usr/share/fonts/opentype/noto/NotoEmoji-Regular.ttf",
                        # 其他可能的emoji字体路径
                        "/usr/share/fonts/truetype/noto/NotoSansEmoji-Regular.ttf",
                        "/usr/share/fonts/truetype/noto/NotoSansEmoji-Bold.ttf",
                    ]
                    
                    for emoji_path in emoji_font_paths:
                        if os.path.exists(emoji_path):
                            try:
                                emoji_font = ImageFont.truetype(emoji_path, 20)
                                logger.info(f"使用emoji字体: {emoji_path}")
                                break
                            except Exception as e:
                                logger.debug(f"Emoji字体 {emoji_path} 加载失败: {e}")
                                continue
                    
                    if not emoji_font:
                        logger.warning("未找到emoji字体文件，emoji可能无法正确显示")
                
                if font_path and os.path.exists(font_path):
                    try:
                        font = ImageFont.truetype(font_path, 20)
                    except Exception as e:
                        logger.warning(f"加载字体 {font_path} 失败: {e}，使用默认字体")
                        font = ImageFont.load_default()
                else:
                    font = ImageFont.load_default()
            except Exception as e:
                logger.error(f"字体加载过程出错: {e}，使用默认字体")
                font = ImageFont.load_default()
            
            # 检测字符是否为emoji或emoji相关字符
            def is_emoji_char(char):
                """检测字符是否为emoji或emoji相关字符（包括修饰符、零宽连接符等）"""
                try:
                    code_point = ord(char)
                    # Emoji范围
                    if (0x1F300 <= code_point <= 0x1F9FF or  # 杂项符号和象形文字
                        0x2600 <= code_point <= 0x26FF or    # 杂项符号
                        0x2700 <= code_point <= 0x27BF or    # 装饰符号
                        0x1F600 <= code_point <= 0x1F64F or  # 表情符号
                        0x1F680 <= code_point <= 0x1F6FF or  # 交通和地图符号
                        0x1F1E0 <= code_point <= 0x1F1FF or  # 区域指示符号（国旗）
                        0x1F900 <= code_point <= 0x1F9FF or  # 补充符号和象形文字
                        0x1FA00 <= code_point <= 0x1FA6F or  # 扩展-A
                        0x1F3FB <= code_point <= 0x1F3FF or  # 肤色修饰符
                        0xFE0F == code_point or              # 变体选择符-16
                        0x200D == code_point):               # 零宽连接符（ZWJ）
                        return True
                    return False
                except Exception:
                    return False
            
            # 检测文本段是否包含emoji（用于选择字体）
            def contains_emoji(text):
                """检测文本是否包含emoji字符"""
                if not text:
                    return False
                # 检查文本中是否包含emoji字符
                for char in text:
                    if is_emoji_char(char):
                        return True
                return False
            
            # 使用主字体计算文本宽度（用于布局）
            def get_text_width(text, font):
                """获取文本宽度"""
                try:
                    bbox = font.getbbox(text)
                    return bbox[2] - bbox[0]
                except Exception:
                    # 如果字体不支持某些字符，使用估算
                    return len(text) * 12  # 估算每个字符12像素
            
            # 分割文本为多行
            lines = []
            words = text.split('\n')
            for word_line in words:
                if not word_line.strip():
                    lines.append('')
                    continue
                # 计算每行能容纳的字符数
                current_line = ''
                for char in word_line:
                    test_line = current_line + char
                    width = get_text_width(test_line, font)
                    if width > max_width - 2 * padding:
                        if current_line:
                            lines.append(current_line)
                            current_line = char
                        else:
                            lines.append(char)
                    else:
                        current_line = test_line
                if current_line:
                    lines.append(current_line)
            
            # 计算图片尺寸
            max_line_width = 0
            for line in lines:
                if line:
                    width = get_text_width(line, font)
                    max_line_width = max(max_line_width, width)
            
            img_width = min(max_line_width + 2 * padding, max_width)
            img_height = len(lines) * line_height + 2 * padding
            
            # 创建图片
            img = Image.new('RGB', (img_width, img_height), color='white')
            draw = ImageDraw.Draw(img)
            
            # 绘制文本（支持emoji）
            y = padding
            for line in lines:
                x = padding
                current_segment = ''
                
                for char in line:
                    # 检查当前字符是否为emoji相关字符
                    char_is_emoji = is_emoji_char(char)
                    
                    # 如果字符类型改变（普通字符<->emoji），先绘制当前段
                    if current_segment:
                        prev_has_emoji = contains_emoji(current_segment)
                        if prev_has_emoji != char_is_emoji:
                            # 绘制当前段
                            segment_font = emoji_font if (emoji_font and prev_has_emoji) else font
                            draw.text((x, y), current_segment, fill='black', font=segment_font)
                            # 更新x位置
                            width = get_text_width(current_segment, segment_font)
                            x += width
                            current_segment = ''
                    
                    current_segment += char
                
                # 绘制剩余部分
                if current_segment:
                    segment_has_emoji = contains_emoji(current_segment)
                    segment_font = emoji_font if (emoji_font and segment_has_emoji) else font
                    draw.text((x, y), current_segment, fill='black', font=segment_font)
                
                y += line_height
            
            # 转换为字节
            img_bytes = io.BytesIO()
            img.save(img_bytes, format='PNG')
            img_bytes.seek(0)
            return img_bytes.getvalue()
        except Exception as e:
            logger.error(f"生成文本图片失败: {e}", exc_info=True)
            raise
    
    async def handle_sessions_context_command(self, user_id: str, group_id: str = None):
        """处理查看会话上下文命令（通过 /sessions context 调用）"""
        try:
            # 获取会话上下文
            if group_id and self.enable_group_conversation:
                # 群聊统一会话模式
                context = self.session_manager.get_group_conversation_context(group_id)
            else:
                # 获取当前会话ID
                session_id = self.session_manager.db.get_active_session(user_id, group_id)
                
                if not session_id:
                    await self.send_reply(user_id, "❌ 没有找到当前会话喵~", group_id)
                    return
                
                # 获取会话上下文
                context = self.session_manager.get_conversation_context(session_id)
            
            if not context:
                await self.send_reply(user_id, "❌ 当前会话没有消息记录喵~", group_id)
                return
            
            # 限制最多MAX_CONTEXT_LENGTH条
            context = context[-MAX_CONTEXT_LENGTH:]
            
            # 格式化上下文文本
            context_text = "📋 会话上下文：\n\n"
            for i, msg in enumerate(context, 1):
                role = msg.get('role', 'unknown')
                content = msg.get('content', '')
                
                if role == 'user':
                    context_text += content + "\n\n"
                elif role == 'assistant':
                    context_text += f"[小喵]: {content}\n\n"
                else:
                    context_text += content + "\n\n"
            
            # 生成图片
            try:
                image_bytes = self._generate_text_image(context_text)
                # 转换为base64
                image_base64 = base64.b64encode(image_bytes).decode('ascii')
                file_value = f"base64://{image_base64}"
                
                # 发送图片
                await self.send_reply(
                    user_id,
                    group_id=group_id,
                    segments=[{
                        "type": "image",
                        "data": {"file": file_value, "summary": "[会话上下文]"}
                    }]
                )
            except Exception as e:
                logger.error(f"生成会话上下文图片失败: {e}", exc_info=True)
                await self.send_reply(user_id, f"❌ 生成图片失败: {str(e)}", group_id)
                
        except Exception as e:
            logger.error(f"处理会话上下文命令失败: {e}", exc_info=True)
            await self.send_reply(user_id, f"❌ 处理失败: {str(e)}", group_id)
    
    async def handle_cleanup_session_command(self, user_id: str, parts: List[str], group_id: str = None):
        """处理清理会话命令（通过 /sessions clear 调用）"""
        try:
            # 检查是否是清空所有会话的命令（仅主人可用）
            # parts: ['/sessions', 'clear', 'all'] 或 ['/sessions', 'clear']
            if len(parts) > 2 and parts[2].lower() == 'all':
                # 检查权限（仅主人可用）
                if not self.check_permission(user_id, 'master'):
                    await self.send_reply(user_id, self.get_permission_denied_message('master'), group_id)
                    return
                
                # 清空所有会话和消息
                message_count, session_count = self.session_manager.clear_all_sessions()
                await self.send_reply(
                    user_id, 
                    f"✅ 已清空所有会话记录\n📊 删除了 {message_count} 条消息，{session_count} 个会话", 
                    group_id
                )
            elif group_id and self.enable_group_conversation:
                # 群聊统一会话模式
                success = self.session_manager.clear_group_conversation(group_id)
                if success:
                    await self.send_reply(user_id, f"群聊 {group_id} 的统一会话已清除喵~", group_id)
                else:
                    await self.send_reply(user_id, "没有找到群聊会话喵~", group_id)
            else:
                # 普通会话模式
                success = self.session_manager.clear_session(user_id, group_id)
                if success:
                    await self.send_reply(user_id, "会话已清除喵~", group_id)
                else:
                    await self.send_reply(user_id, "没有找到活跃会话喵~", group_id)
        except Exception as e:
            logger.error(f"❌ 清除会话时出错: {e}", exc_info=True)
            await self.send_reply(user_id, "清除会话失败，请稍后再试喵~", group_id)
    
    async def handle_cleanup_logs_command(self, user_id: str, parts: List[str], group_id: str = None):
        """处理清理日志命令（仅主人可用）"""
        try:
            # 解析天数参数，默认14天（2周）
            days = 14
            if len(parts) > 2:
                try:
                    days = int(parts[2])
                    if days < 1:
                        await self.send_reply(user_id, "❌ 清理天数必须大于0", group_id)
                        return
                except ValueError:
                    await self.send_reply(user_id, "❌ 清理天数必须是数字，用法：/push delete logs [天数]", group_id)
                    return
            
            # 导入清理日志函数
            from data.db_maintenance import cleanup_old_logs
            
            # 发送开始提示
            await self.send_reply(user_id, f"🧹 开始清理 {days} 天之前的日志文件...", group_id)
            
            # 执行清理
            deleted_files = cleanup_old_logs(days=days)
            from data.image_file_cache import cleanup_old_cached_images

            img_removed = cleanup_old_cached_images(days=days)

            # 构建回复消息
            if deleted_files:
                result_text = f"✅ 日志清理完成\n\n"
                result_text += f"删除文件数: {len(deleted_files)}\n\n"
                
                # 添加每个文件的详细信息
                for filename, info in deleted_files.items():
                    result_text += f"🗑️ {filename}\n"
                    if info.get('date') and info['date'] != '未知':
                        result_text += f"  (日期: {info['date']})\n"
            else:
                result_text = f"📋 没有需要清理的日志文件（所有日志都在 {days} 天内）"
            result_text += f"\n\n🖼️ 图片文件缓存：已删除 {img_removed} 个早于 {days} 天的缓存文件"
            
            await self.send_reply(user_id, result_text, group_id)
            logger.info(f"主人 {user_id} 清理了日志（{days}天之前）")
            
        except Exception as e:
            logger.error(f"清理日志命令处理失败: {e}", exc_info=True)
            await self.send_reply(user_id, f"❌ 清理日志失败: {str(e)}", group_id)