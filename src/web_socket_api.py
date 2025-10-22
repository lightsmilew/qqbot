from re import U
import websockets
import json
import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import deepseek_api as ds_api
import http_api as http_api
import tools as tl
from session_manager import SessionManager
from content_filter import ContentFilter
from typing import List, Dict
class WebSocketAPI:
    def __init__(self, uri, deepseek_api=None):
        self.uri = uri
        self.connection = None
        self.ds_api = ds_api.DeepSeekAPI(api_key=deepseek_api)
        self.session_manager = SessionManager()
        self.content_filter = ContentFilter()
    async def connect(self):
        self.connection = await websockets.connect(self.uri)

    async def send(self, message):
        if self.connection is None:
            await self.connect()
        await self.connection.send(json.dumps(message))
        response = await self.connection.recv()
        return json.loads(response)

    async def listen(self, handle_message):
        """
        持续监听服务端消息，并根据消息内容调用 handle_message 回调处理。
        handle_message: 一个异步函数，接收消息内容作为参数。
        """
        if self.connection is None:
            await self.connect()
        try:
            async for msg in self.connection:
                data = json.loads(msg)
                await handle_message(data)
        except websockets.ConnectionClosed:
            print("WebSocket 连接已关闭")

    async def close(self):
        if self.connection is not None:
            await self.connection.close()
            self.connection = None
    async def handle_private_message(self, data):
        if data.get('sub_type') != 'friend':
                return
        sender = data.get('sender', {})
        user_id = data.get('user_id')
        nickname = sender.get('nickname') or str(sender.get('user_id', ''))
        content = ''
        image_urls = []
        
        # 提取消息内容和图片
        for seg in data.get('message', []):
            if seg.get('type') == 'text':
                content += seg.get('data', {}).get('text', '')
            elif seg.get('type') == 'image':
                image_urls.append(seg.get('data', {}).get('url', ''))
        
        print(f"[私聊] {nickname}：{content}")
        
        # 内容过滤检查
        filter_result = self.content_filter.filter_content(user_id, content)
        if not filter_result['allowed']:
            print(f"内容被过滤: {filter_result['reason']}")
            # 记录违规行为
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
        
        # 处理会话管理命令
        if content.startswith('/'):
            await self.handle_session_command(user_id, content, nickname)
            return
        
        # 添加用户消息到会话
        session_id = self.session_manager.add_user_message(
            user_id=user_id,
            content=content,
            image_urls=image_urls,
            session_type='private'
        )
        
        # 获取对话上下文
        session_messages = self.session_manager.get_conversation_context(session_id)
        
        # 调用DeepSeek API
        try:
            reply_content = self.ds_api.send_message_with_session(
                message=content,
                session_messages=session_messages,
                prompt_key="猫娘"
            )
            
            # 添加助手回复到会话
            self.session_manager.add_assistant_message(session_id, user_id, reply_content)
            
            # 发送回复
            reply = {
                "action": "send_private_msg",
                "params": {
                    "user_id": user_id,
                    "message": reply_content
                }
            }
            await self.send(reply)
            
        except Exception as e:
            print(f"处理私聊消息时出错: {e}")
            # 发送错误回复
            error_reply = {
                "action": "send_private_msg",
                "params": {
                    "user_id": user_id,
                    "message": "抱歉，我现在有点忙，请稍后再试喵~"
                }
            }
            await self.send(error_reply)
    async def handle_group_message(self,data):
        # 只有@自己才回复
        self_id = data.get('self_id')
        at_me = False
        content = ''
        image_urls = []
        for seg in data.get('message', []):
            if seg.get('type') == 'at' and str(seg.get('data', {}).get('qq')) == str(self_id):
                at_me = True
            if seg.get('type') == 'text':
                content += seg.get('data', {}).get('text', '')
                if "bot" in content or "我不是bot" in content:
                    at_me = True
            if seg.get('type') == 'image':
                image_urls.append(seg.get('data', {}).get('url', ''))
        sender = data.get('sender', {})
        nickname = sender.get('card') or sender.get('nickname') or str(sender.get('user_id', ''))
        group_id = data.get('group_id')
        group_name = data.get('group_name', '')
        print(f"[群聊][{group_name}({group_id})] {nickname}：{content}")
        
        # 内容过滤检查
        filter_result = self.content_filter.filter_content(sender.get('user_id'), content, group_id)
        if not filter_result['allowed']:
            print(f"内容被过滤: {filter_result['reason']}")
            # 记录违规行为
            self.content_filter.record_violation(
                sender.get('user_id'), group_id, content, 'banned_word', 
                ','.join(filter_result['matched_words']), filter_result['severity']
            )
            
            # 根据严重程度决定是否回复
            if filter_result['severity'] == 'block':
                return  # 直接忽略
            elif filter_result['severity'] == 'mute':
                await self.send_reply(sender.get('user_id'), "消息包含敏感内容，已被过滤喵~", group_id)
                return
        
        # 处理会话管理命令（不@也能触发，但只对特定用户生效）
        # 增加“总结群聊消息”处理
        if at_me and "总结" in content:
            print(f"开始总结群聊[{group_name}({group_id})]消息...")
            response = http_api.get_group_msg_history(group_id, count=30)
            print(f"历史消息获取成功：{response}")
            # 处理历史消息
            history_message = tl.summary(response)
            print("生成的总结消息：", history_message)
            deepseek_response = self.ds_api.summarize_group_messages(history_message)
            send_group_message = {
                "action": "send_group_msg",
                "params": {
                    "group_id": group_id,
                    "message": deepseek_response
                }
            }
            await self.send(send_group_message)
        
        if content.startswith('/'):
            print(f"处理会话管理命令: {content}")
            await self.handle_session_command(sender.get('user_id'), content, nickname, group_id)
            return
        
        if at_me:
            
            # 添加用户消息到会话
            session_id = self.session_manager.add_user_message(
                user_id=sender.get('user_id'),
                content=content,
                group_id=group_id,
                image_urls=image_urls,
                session_type='group'
            )
            
            # 获取对话上下文
            session_messages = self.session_manager.get_conversation_context(session_id)
            
            # 构造回复消息
            reply_message = []
            # at对方
            reply_message.append({
                "type": "at",
                "data": {
                    "qq": sender.get('user_id')
                }
            })
            
            try:
                reply_content = self.ds_api.send_message_with_session(
                    message=content,
                    session_messages=session_messages,
                    prompt_key="猫娘"
                )
                
                # 添加助手回复到会话
                self.session_manager.add_assistant_message(session_id, sender.get('user_id'), reply_content)
                
                # 文字部分
                reply_message.append({
                    "type": "text",
                    "data": {
                        "text": reply_content
                    }
                })
                
                # 图片部分
                for img_url in image_urls:
                    reply_message.append({
                        "type": "image",
                        "data": {
                            "file": img_url,
                            "summary": "[图片]"
                        }
                    })
                
                reply = {
                    "action": "send_group_msg",
                    "params": {
                        "group_id": group_id,
                        "message": reply_message
                    }
                }
                await self.send(reply)
                
            except Exception as e:
                print(f"处理群聊消息时出错: {e}")
                # 发送错误回复
                error_reply = {
                    "action": "send_group_msg",
                    "params": {
                        "group_id": group_id,
                        "message": [{
                            "type": "at",
                            "data": {"qq": sender.get('user_id')}
                        }, {
                            "type": "text",
                            "data": {"text": "抱歉，我现在有点忙，请稍后再试喵~"}
                        }]
                    }
                }
                await self.send(error_reply)
    
    async def handle_session_command(self, user_id: str, command: str, nickname: str, group_id: str = None):
        """处理会话管理命令"""    
        if(str(user_id) != '1529182157'):
            await self.send_reply(user_id, "无权操作，请使用主人账号操作", group_id)
            return
        try:
            parts = command.split()
            cmd = parts[0].lower()
            
            if cmd == '/help':
                help_text = """🐱 会话管理命令：
/help - 显示帮助信息
/clear - 清除当前会话
/sessions - 查看会话列表
/stats - 查看会话统计
/search <关键词> - 搜索历史消息
/new - 创建新会话

🛡️ 内容过滤命令：
/blacklist add <用户ID> [原因] - 添加用户到黑名单
/blacklist remove <用户ID> - 从黑名单移除用户
/blacklist list - 查看黑名单
/word add <违禁词> [类型] [严重程度] - 添加违禁词
/word remove <违禁词> - 移除违禁词
/word list - 查看违禁词列表
/violations [用户ID] - 查看违规记录
/recalls [用户ID] [群号] - 查看撤回记录
/filter stats - 查看过滤统计"""
                
                await self.send_reply(user_id, help_text, group_id)
                
            elif cmd == '/clear':
                success = self.session_manager.clear_session(user_id, group_id)
                if success:
                    await self.send_reply(user_id, "会话已清除喵~", group_id)
                else:
                    await self.send_reply(user_id, "没有找到活跃会话喵~", group_id)
                    
            elif cmd == '/sessions':
                sessions = self.session_manager.get_user_sessions(user_id, 5)
                if sessions:
                    session_list = "📋 最近的会话：\n"
                    for i, session in enumerate(sessions, 1):
                        session_type = "群聊" if session['group_id'] else "私聊"
                        session_list += f"{i}. {session_type} - {session['message_count']}条消息\n"
                else:
                    session_list = "没有找到会话记录喵~"
                
                await self.send_reply(user_id, session_list, group_id)
                
            elif cmd == '/stats':
                stats = self.session_manager.get_session_stats(user_id)
                stats_text = f"""📊 会话统计：
总会话数：{stats['total_sessions']}
活跃会话：{stats['active_sessions']}
总消息数：{stats['total_messages']}
最后活跃：{stats['last_active'] or '无'}"""
                
                await self.send_reply(user_id, stats_text, group_id)
                
            elif cmd == '/search' and len(parts) > 1:
                keyword = ' '.join(parts[1:])
                results = self.session_manager.search_messages(user_id, keyword, 5)
                if results:
                    search_text = f"🔍 搜索结果（关键词：{keyword}）：\n"
                    for i, result in enumerate(results, 1):
                        search_text += f"{i}. {result['content'][:50]}...\n"
                else:
                    search_text = f"没有找到包含 '{keyword}' 的消息喵~"
                
                await self.send_reply(user_id, search_text, group_id)
                
            elif cmd == '/new':
                new_session_id = self.session_manager.switch_session(user_id, group_id)
                await self.send_reply(user_id, "已创建新会话喵~", group_id)
                
            # 黑名单管理命令
            elif cmd == '/blacklist':
                await self.handle_blacklist_command(user_id, parts, group_id)
                
            # 违禁词管理命令
            elif cmd == '/word':
                await self.handle_word_command(user_id, parts, group_id)
                
            # 违规记录查询
            elif cmd == '/violations':
                target_user = parts[1] if len(parts) > 1 else None
                violations = self.content_filter.get_violations(target_user, group_id, 20)
                
                if violations:
                    violation_text = "📋 违规记录：\n"
                    for i, v in enumerate(violations[:10], 1):
                        violation_text += f"{i}. [{v['violation_type']}] {v['content'][:30]}...\n"
                else:
                    violation_text = "没有找到违规记录喵~"
                
                await self.send_reply(user_id, violation_text, group_id)
                
            # 撤回记录查询
            elif cmd == '/recalls':
                target_user = parts[1] if len(parts) > 1 else None
                target_group = parts[2] if len(parts) > 2 else group_id
                recalls = self.get_recall_records(target_user, target_group, 20)
                
                if recalls:
                    recall_text = f"📋 撤回记录（群组: {target_group or '私聊'}）：\n"
                    for i, r in enumerate(recalls[:10], 1):
                        recall_text += f"{i}. 用户: {r['user_id']}, 消息ID: {r['message_id']}, 时间: {r['created_at']}\n"
                else:
                    recall_text = "没有找到撤回记录喵~"
                
                await self.send_reply(user_id, recall_text, group_id)
                
            # 过滤统计
            elif cmd == '/filter':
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
                
            else:
                await self.send_reply(user_id, "未知命令，发送 /help 查看帮助喵~", group_id)
                
        except Exception as e:
            print(f"处理会话命令时出错: {e}")
            await self.send_reply(user_id, "命令处理出错，请稍后再试喵~", group_id)
    
    async def send_reply(self, user_id: str, message: str, group_id: str = None):
        """发送回复消息"""
        if group_id:
            # 群聊回复
            reply = {
                "action": "send_group_msg",
                "params": {
                    "group_id": group_id,
                    "message": [{
                        "type": "at",
                        "data": {"qq": user_id}
                    }, {
                        "type": "text",
                        "data": {"text": message}
                    }]
                }
            }
        else:
            # 私聊回复
            reply = {
                "action": "send_private_msg",
                "params": {
                    "user_id": user_id,
                    "message": message
                }
            }
        
        await self.send(reply)
    
    async def handle_notice_message(self, data):
        """处理通知消息（如撤回消息）"""
        notice_type = data.get('notice_type')
        
        if notice_type == 'group_recall':
            await self.handle_group_recall(data)
        elif notice_type == 'friend_recall':
            await self.handle_friend_recall(data)
        else:
            print(f"未处理的通知类型: {notice_type}")
    
    async def handle_group_recall(self, data):
        """处理群聊撤回消息"""
        group_id = data.get('group_id')
        user_id = data.get('user_id')
        operator_id = data.get('operator_id')
        message_id = data.get('message_id')
        
        print(f"[群聊撤回] 群组: {group_id}, 用户: {user_id}, 操作者: {operator_id}, 消息ID: {message_id}")
        
        # 记录撤回行为到数据库
        self.record_recall_action(user_id, group_id, 'group', operator_id, message_id)
        
        # 如果是自己撤回的消息，不处理
        if str(user_id) == '1529182157':
            return
        
        # 只记录到数据库，不发送任何警告或提醒
        print(f"已记录撤回行为: 用户 {user_id} 在群组 {group_id} 撤回了消息 {message_id}")
    
    async def handle_friend_recall(self, data):
        """处理私聊撤回消息"""
        user_id = data.get('user_id')
        message_id = data.get('message_id')
        
        print(f"[私聊撤回] 用户: {user_id}, 消息ID: {message_id}")
        
        # 记录撤回行为到数据库
        self.record_recall_action(user_id, None, 'private', user_id, message_id)
        
        # 只记录到数据库，不发送任何提醒
        print(f"已记录撤回行为: 用户 {user_id} 在私聊中撤回了消息 {message_id}")
    
    def record_recall_action(self, user_id: str, group_id: str, recall_type: str, operator_id: str, message_id: str):
        """记录撤回行为到数据库"""
        try:
            with self.content_filter.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT INTO violations 
                    (user_id, group_id, violation_type, content, matched_word, severity, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ''', (user_id, group_id, 'recall', f'撤回消息 ID:{message_id}', '', 'info'))
                conn.commit()
        except Exception as e:
            print(f"记录撤回行为失败: {e}")
    
    def get_recall_records(self, user_id: str = None, group_id: str = None, limit: int = 50) -> List[Dict]:
        """获取撤回记录"""
        try:
            with self.content_filter.db.get_connection() as conn:
                cursor = conn.cursor()
                
                if user_id:
                    cursor.execute('''
                        SELECT user_id, group_id, content, created_at
                        FROM violations 
                        WHERE user_id = ? AND violation_type = 'recall'
                        ORDER BY created_at DESC
                        LIMIT ?
                    ''', (user_id, limit))
                elif group_id:
                    cursor.execute('''
                        SELECT user_id, group_id, content, created_at
                        FROM violations 
                        WHERE group_id = ? AND violation_type = 'recall'
                        ORDER BY created_at DESC
                        LIMIT ?
                    ''', (group_id, limit))
                else:
                    cursor.execute('''
                        SELECT user_id, group_id, content, created_at
                        FROM violations 
                        WHERE violation_type = 'recall'
                        ORDER BY created_at DESC
                        LIMIT ?
                    ''', (limit,))
                
                results = []
                for row in cursor.fetchall():
                    # 从content中提取message_id
                    message_id = row[2].split('ID:')[1] if 'ID:' in row[2] else 'unknown'
                    results.append({
                        'user_id': row[0],
                        'group_id': row[1],
                        'message_id': message_id,
                        'created_at': row[3]
                    })
                return results
        except Exception as e:
            print(f"获取撤回记录失败: {e}")
            return []
    
    
    async def handle_blacklist_command(self, user_id: str, parts: List[str], group_id: str = None):
        """处理黑名单命令"""
        if len(parts) < 2:
            await self.send_reply(user_id, "使用方法：/blacklist add/remove/list <用户ID> [原因]", group_id)
            return
        
        action = parts[1].lower()
        
        if action == 'add':
            if len(parts) < 3:
                await self.send_reply(user_id, "请提供用户ID", group_id)
                return
            
            target_user = parts[2]
            reason = ' '.join(parts[3:]) if len(parts) > 3 else "管理员添加"
            
            self.content_filter.add_to_blacklist(target_user, group_id, reason, user_id)
            await self.send_reply(user_id, f"已将用户 {target_user} 添加到黑名单", group_id)
            
        elif action == 'remove':
            if len(parts) < 3:
                await self.send_reply(user_id, "请提供用户ID", group_id)
                return
            
            target_user = parts[2]
            self.content_filter.remove_from_blacklist(target_user, group_id)
            await self.send_reply(user_id, f"已将用户 {target_user} 从黑名单移除", group_id)
            
        elif action == 'list':
            blacklist = self.content_filter.get_blacklist(group_id)
            if blacklist:
                blacklist_text = "🚫 黑名单用户：\n"
                for i, user in enumerate(blacklist[:10], 1):
                    blacklist_text += f"{i}. {user['user_id']} - {user['reason']}\n"
            else:
                blacklist_text = "黑名单为空喵~"
            
            await self.send_reply(user_id, blacklist_text, group_id)
            
        else:
            await self.send_reply(user_id, "未知操作，使用 add/remove/list", group_id)
    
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