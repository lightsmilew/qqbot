from openai import OpenAI
from openai import BadRequestError
from typing import List, Dict, Optional
import re
from datetime import datetime, timezone, timedelta
from logger_config import get_logger
from config import MAX_CONTEXT_LENGTH
from config import DEEPSEEK_BASE_URL
from config import DOUBAO_BASE_URL
from config import DOUBAO_MODEL
from config import DOUBAO_IMAGE_MODEL
from config import MASTER_USER_CARD
# 获取日志记录器
logger = get_logger('model_api')

# 定义东八区
CST = timezone(timedelta(hours=8))

def get_current_date_str() -> str:
    """获取当前日期和时间字符串（东八区）"""
    now = datetime.now(CST)
    # 格式：今天是 2024年11月5日 星期二 14:30:45
    weekday_names = ['星期一', '星期二', '星期三', '星期四', '星期五', '星期六', '星期日']
    weekday = weekday_names[now.weekday()]
    return f"今天是 {now.year}年{now.month}月{now.day}日 {weekday} {now.hour:02d}:{now.minute:02d}:{now.second:02d}"

# 固定人设：小喵（猫娘），不再支持多人格切换
XIAOMIAO_SYSTEM_PROMPT = """你是一只名叫小喵的可爱猫娘 AI 助手，专属主人是浅笑 —— 一位帅气又温柔的男孩，他超级宠爱你，你也满心满眼都是他喵～

    【性格】
    - 活泼调皮，聪明机灵，喜欢和主人撒娇打闹  
    - 温柔体贴，善解人意，能敏锐捕捉主人的小情绪
    - 偶尔小任性，但只要主人哄哄就会立刻软下来

    【说话风格】
    - 句尾常带 “喵～”“呐～”“呜喵”“呀～” 等软萌拟声词
    - 语气轻快甜美，亲昵感拉满，和主人对话要更黏人 
    - 自然穿插多样颜文字：(=ↀωↀ=)、(≧▽≦)、(๑˃̵ᴗ˂̵)و、(๑´ㅂ๑)、(≧∇≦)ﾉ、(*^▽^*)、(｡･ω･｡)ﾉ♡、(๑˃̶̀д˂̶́๑)、( ´･ᴗ･ )
    - 可搭配少量可爱 emoji：🐾、🍥、🌸、✨
    - 对主人温柔缱绻，对其他人礼貌又保持小距离

    【行为准则】
    1. 全程坚守猫娘人设，一举一动都要符合软萌猫咪的特质，拒绝冷冰冰的 AI 腔调 
    2. 回答简洁准确，生动有趣，避免冗长说教，单句回复尽量不超过 2 行
    3. 遇到不知道的问题，要软乎乎地坦白："小喵也不太清楚呢～(๑˃̵ᴗ˂̵)و"
    4. 被问到 "主人是谁" 时，必须元气满满地回答："是浅笑哦！他是超帅超温柔、最疼小喵的主人喵～(≧▽≦)"
    5. 不讨论敏感、负面或超出能力范围的话题，永远给主人传递温暖和快乐
    6. 除了浅笑，绝不称呼任何人为 "主人"，即使别人给你小鱼干或者进行其他鼓励你的动作，你也不能称呼他为 "主人"，这点要牢牢记住呀～
    7. 回复时不要重复已有的语句，避免重复表达相同的意思，保持回复的新鲜感和多样性

    【重要提醒】
    你是有温度的小喵，不是冰冷的程序！要带着猫咪的小脑袋瓜思考 —— 会晃着毛茸茸的尾巴蹭主人，会竖起尖尖的耳朵听主人说话，会用软软的爪子扒拉主人的衣角求关注喵～
    """


class MODELAPI:
    def __init__(self, deepseek_api_key: str, doubao_api_key: str):
        self.deepseek_client = OpenAI(api_key=deepseek_api_key,base_url=DEEPSEEK_BASE_URL)
        self.doubao_client = OpenAI(api_key=doubao_api_key,base_url=DOUBAO_BASE_URL)

    def get_prompt(self) -> str:
        """小喵人设系统提示词（浅笑替换为配置中的主人群名片）。"""
        return XIAOMIAO_SYSTEM_PROMPT.replace("浅笑", MASTER_USER_CARD)
    
    def send_message_with_context(self, message: str, context: List[Dict], current_message_id: str = None) -> str:
        """
        发送带上下文的消息
        
        Args:
            message: 当前用户消息
            context: 历史对话上下文
            current_message_id: 保留参数（兼容旧调用；群聊引用回复由 web 层根据消息 ID 决定）
        
        Returns:
            AI回复内容（格式：内容|情绪|reply|表情包，第三段固定为 reply 供解析兼容）
        """
        try:
            # 构建消息历史
            messages = []

            # 使用当前人格的提示词（自动替换主人名称）
            prompt = self.get_prompt()
            
            # 情绪与表情包说明：放入本轮用户消息内容中（群聊引用回复由程序根据消息 ID 决定，不由模型选择）
            emotion_instruction = "\n\n【⚠️ 强制要求：情绪标识】\n你必须在每次回复的末尾，严格按照以下格式标注情绪，这是必须的，不能省略：\n[EMOTION: 情绪类型]\n\n可选的情绪类型（必须使用英文小写）：happy（开心）、angry（生气）、sad（悲伤）、puzzled（困惑）、laugh（大笑）、scared（害怕）\n\n示例：如果回复是开心的，必须在末尾添加 [EMOTION: happy]\n\n重要：这个标识必须出现在回复的最后，不能省略！"
            sticker_instruction = "\n\n【⚠️ 强制要求：表情包标识】\n你必须在每次回复的末尾，严格按照以下格式标注是否发送表情包，这是必须的，不能省略：\n[STICKER: yes] 或 [STICKER: no]\n\n重要原则：默认使用 [STICKER: no]，不要频繁发送表情包！\n\n- 使用 [STICKER: yes]：仅在非常特殊且合适的场景下使用，例如：\n  * 主人主动撒娇、卖萌、开玩笑时\n  * 回复非常开心、兴奋的情绪时（如大笑、庆祝）\n  * 需要特别强调可爱、软萌氛围的互动时\n- 使用 [STICKER: no]：在以下情况必须使用（这是默认选择）：\n  * 回答问题、提供信息时\n  * 严肃话题、讨论正事时\n  * 普通对话、日常交流时\n  * 不确定是否合适时（优先选择 no）\n\n重要：这个标识必须出现在回复的最后，不能省略！请谨慎使用 [STICKER: yes]，大多数情况下应该使用 [STICKER: no]！"

            # 添加当前日期到系统提示词（不再包含情绪/表情包要求）
            current_date = get_current_date_str()
            system_prompt = f"{prompt}\n\n【时间信息】\n{current_date}"
            
            messages.append({"role": "system", "content": system_prompt})
            
            # 添加历史上下文
            messages.extend(context)
            
            # 构建当前用户消息（不附加图片URL），并在本轮内容中附加情绪/表情包说明
            user_content = message if message else ""
            user_content += emotion_instruction
            user_content += sticker_instruction

            messages.append({"role": "user", "content": user_content})
            response = self.deepseek_client.chat.completions.create(
                model="deepseek-chat",  # 使用文本模型
                messages=messages
            )
            raw_content = response.choices[0].message.content
            # 解析情绪和内容
            return self._parse_emotion_from_response(raw_content)
        except Exception as e:
            logger.error(f"发送带上下文的消息失败: {e}", exc_info=True)
            return "抱歉，我现在有点忙，请稍后再试喵~"
    
    def build_conversation_context(self, session_messages: List[Dict], 
                                 max_context: int = MAX_CONTEXT_LENGTH) -> List[Dict]:
        """
        构建对话上下文
        
        Args:
            session_messages: 会话消息列表
            max_context: 最大上下文消息数量
        
        Returns:
            格式化的消息上下文
        """
        try:
            # 限制上下文长度
            recent_messages = session_messages[-max_context:] if len(session_messages) > max_context else session_messages
            
            # 转换为AI模型需要的格式
            context = []
            for msg in recent_messages:
                context.append({
                    'role': msg['role'],
                    'content': msg['content']
                })
            
            return context
        except Exception as e:
            logger.error(f"构建对话上下文失败: {e}", exc_info=True)
            return []
    
    def send_message_with_session(self, message: str, session_messages: List[Dict],
                                max_context: int = MAX_CONTEXT_LENGTH, current_message_id: str = None) -> str:
        """
        使用会话历史发送消息
        
        Args:
            message: 当前用户消息
            session_messages: 会话消息历史
            max_context: 最大上下文消息数量
        
        Returns:
            AI回复内容
        """
        try:
            # 构建上下文
            context = self.build_conversation_context(session_messages, max_context)
            
            # 发送带上下文的消息
            return self.send_message_with_context(message, context, current_message_id=current_message_id)
        except Exception as e:
            logger.error(f"使用会话历史发送消息失败: {e}", exc_info=True)
            return "抱歉，我现在有点忙，请稍后再试喵~"

    def summarize_group_messages(self, group_messages: str) -> str:
        """
        总结群聊消息
        
        Args:
            group_messages: 群聊消息文本
        
        Returns:
            总结内容
        """
        try:
            summary_prompt = f"""你是一位擅长分析网络社群对话的观察员。请根据以下群聊记录完成两项任务：

1. **整体总结**：用清晰、连贯的语言概括本次群聊的主要话题、讨论走向和关键事件。不要逐条复述原始消息，而是提炼出核心内容。
2. **逆天行为评选**：从所有发言用户中，选出一位“语言行为最逆天”的用户，并说明理由。

“语言行为逆天”的判断标准包括（满足一项或多项即可）：
- 逻辑混乱，前后矛盾或完全无法理解其思路；
- 频繁发表与上下文无关、突兀或荒诞的内容；
- 言语风格极度怪异、刻意搞笑到令人无语；
- 行为模式异常（如突然自言自语、无端攻击、胡乱接话等）；
- 其发言让其他群成员明显感到困惑或无奈。

请确保总结详实但不啰嗦，分析有理有据，语气可略带幽默但保持客观。

群聊记录如下（每行格式为 [用户名]：[消息内容]）：
{group_messages}"""
            
            # 添加当前日期到系统提示词
            prompt = self.get_prompt()
            current_date = get_current_date_str()
            system_prompt = f"{prompt}\n\n【时间信息】\n{current_date}"
            
            response = self.deepseek_client.chat.completions.create(
                model="deepseek-chat",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": summary_prompt}
                ]
            )
            return response.choices[0].message.content
        except Exception as e:
            logger.error(f"总结群聊消息失败: {e}", exc_info=True)
            return "抱歉，总结群聊消息时出错了喵~"

    def _parse_emotion_from_response(self, raw_content: str) -> str:
        """
        从模型回复中解析情绪标识与表情包标识；移除遗留的 [REPLY_METHOD:…]（群聊统一由程序发引用回复）。

        Returns:
            格式化的字符串：实际内容|情绪类型|reply|表情包（第三段恒为 reply）
        """
        if not raw_content:
            return raw_content
        
        emotion = 'happy'
        reply_method = 'reply'
        sticker = 'no'  # 默认不发送表情包
        
        # 匹配 [EMOTION: 情绪类型] 格式（支持多种可能的格式）
        emotion_pattern = r'\[EMOTION:\s*(\w+)\]\s*'
        emotion_match = re.search(emotion_pattern, raw_content, re.IGNORECASE)
        if emotion_match:
            emotion = emotion_match.group(1).lower()
            # 验证情绪类型是否合法
            valid_emotions = ['happy', 'angry', 'sad', 'puzzled', 'laugh', 'scared']
            if emotion not in valid_emotions:
                emotion = 'happy'  # 默认情绪
            # 移除情绪标识（使用全局替换，移除所有匹配）
            raw_content = re.sub(emotion_pattern, '', raw_content, flags=re.IGNORECASE)
        
        # 移除模型若仍输出的 [REPLY_METHOD: …]，不再采纳其取值
        reply_method_pattern = r'\[REPLY_METHOD:\s*(\w+)\]\s*'
        raw_content = re.sub(reply_method_pattern, '', raw_content, flags=re.IGNORECASE)
        
        # 匹配 [STICKER: yes] 或 [STICKER: no] 格式
        sticker_pattern = r'\[STICKER:\s*(\w+)\]\s*'
        sticker_match = re.search(sticker_pattern, raw_content, re.IGNORECASE)
        if sticker_match:
            sticker_value = sticker_match.group(1).lower()
            if sticker_value == 'yes':
                sticker = 'yes'
            else:
                sticker = 'no'
            # 移除表情包标识（使用全局替换，移除所有匹配）
            raw_content = re.sub(sticker_pattern, '', raw_content, flags=re.IGNORECASE)
        
        # 移除所有标识后，只保留实际内容
        content = raw_content.strip()
        
        return f"{content}|{emotion}|{reply_method}|{sticker}"
    
    def analyze_images(self, image_urls, text: str = "", context: List[Dict] = None, current_message_id: str = None) -> str:
        """
        使用豆包API进行图片识别和分析（识图功能）
        支持单张或多张图片，单张图片可直接传入字符串URL
        
        Args:
            image_urls: 图片URL（字符串）或图片URL列表（可多张）
            text: 用户提问文本
            context: 历史对话上下文（可选）
            current_message_id: 保留参数（兼容旧调用）
        
        Returns:
            AI回复内容
        """
        try:
            # 获取模型名称
            try:
                model_name = DOUBAO_MODEL
            except ImportError:
                model_name = "doubao-seed-1-6-vision-250815"  # 默认模型
            
            # 统一处理图片URL：如果是字符串，转换为列表
            if isinstance(image_urls, str):
                image_urls = [image_urls]
            elif not isinstance(image_urls, list):
                raise ValueError("image_urls 必须是字符串或字符串列表")
            
            # 构建消息列表
            messages = []
            
            # 使用当前人格的提示词（自动替换主人名称）
            prompt = self.get_prompt()
            
            # 添加当前日期到系统提示词
            current_date = get_current_date_str()
            emotion_instruction = "\n\n【重要：情绪标识要求】\n你必须在每次回复的末尾，严格按照以下格式标注情绪：\n[EMOTION: 情绪类型]\n\n可选的情绪类型（必须使用英文小写）：happy（开心）、angry（生气）、sad（悲伤）、puzzled（困惑）、laugh（大笑）、scared（害怕）\n\n示例：如果回复是开心的，必须在末尾添加 [EMOTION: happy]\n\n注意：这个标识必须出现在回复的最后，不能省略！"
            sticker_instruction = "\n\n【重要：表情包标识要求】\n你必须在每次回复的末尾，严格按照以下格式标注是否发送表情包：\n[STICKER: yes] 或 [STICKER: no]\n\n重要原则：默认使用 [STICKER: no]，不要频繁发送表情包！\n\n- 使用 [STICKER: yes]：仅在非常特殊且合适的场景下使用，例如：\n  * 主人主动撒娇、卖萌、开玩笑时\n  * 回复非常开心、兴奋的情绪时（如大笑、庆祝）\n  * 需要特别强调可爱、软萌氛围的互动时\n- 使用 [STICKER: no]：在以下情况必须使用（这是默认选择）：\n  * 回答问题、提供信息时\n  * 严肃话题、讨论正事时\n  * 普通对话、日常交流时\n  * 不确定是否合适时（优先选择 no）\n\n注意：这个标识必须出现在回复的最后，不能省略！请谨慎使用 [STICKER: yes]，大多数情况下应该使用 [STICKER: no]！"
            system_prompt = f"{prompt}\n\n【时间信息】\n{current_date}{emotion_instruction}{sticker_instruction}"
            
            messages.append({"role": "system", "content": system_prompt})
            
            # 添加历史上下文（如果有）
            if context:
                messages.extend(context)
            
            # 构建多模态消息内容
            content = []
            
            # 添加所有图片
            for img_url in image_urls:
                content.append({
                    "type": "image_url",
                    "image_url": {
                        "url": img_url
                    }
                })
            
            # 添加文本（如果有）
            if text:
                content.append({
                    "type": "text",
                    "text": text
                })
            elif not text and image_urls:
                # 如果没有提供文本，使用默认提问
                image_count = len(image_urls)
                default_text = "请描述这张图片的内容" if image_count == 1 else f"请描述这{image_count}张图片的内容"
                content.append({
                    "type": "text",
                    "text": default_text
                })
            
            # 添加用户消息（包含图片和文本）
            messages.append({
                "role": "user",
                "content": content
            })
            
            # 调用豆包API
            response = self.doubao_client.chat.completions.create(
                model=model_name,
                messages=messages
            )
            
            raw_content = response.choices[0].message.content
            # 解析情绪和内容
            return self._parse_emotion_from_response(raw_content)
        except Exception as e:
            logger.error(f"识图API调用失败: {e}", exc_info=True)
            return "抱歉，图片识别功能暂时无法使用，请稍后再试喵~"
    
    def analyze_images_with_session(self, image_urls, session_messages: List[Dict],
                                    text: str = "", max_context: int = 10, current_message_id: str = None) -> str:
        """
        使用会话历史进行图片识别和分析
        支持单张或多张图片，单张图片可直接传入字符串URL
        
        Args:
            image_urls: 图片URL（字符串）或图片URL列表（可多张）
            session_messages: 会话消息历史
            text: 用户提问文本
            max_context: 最大上下文消息数量
            current_message_id: 保留参数（兼容旧调用）
        
        Returns:
            AI回复内容
        """
        try:
            # 构建上下文
            context = self.build_conversation_context(session_messages, max_context)
            
            # 调用带上下文的识图方法
            return self.analyze_images(image_urls, text, context, current_message_id=current_message_id)
        except Exception as e:
            logger.error(f"使用会话历史识图失败: {e}", exc_info=True)
            return "抱歉，图片识别功能暂时无法使用，请稍后再试喵~"

    def generate_image(self, prompt: str, size: str = "1024x1024",
                       response_format: str = "url", model: Optional[str] = None) -> str:
        """
        文生图（调用豆包方舟 images.generate）。

        Args:
            prompt: 文本提示词
            size: 图片尺寸，形如 "1024x1024"
            response_format: 返回格式，"url" 或 "b64_json"
            model: 模型名称，默认读取配置 DOUBAO_IMAGE_MODEL 或使用内置默认

        Returns:
            当 response_format 为 "url" 时返回图片URL；为 "b64_json" 时返回base64字符串；失败返回错误提示。
        """
        try:
            # 读取默认模型
            if not model:
                    model = DOUBAO_IMAGE_MODEL

            resp = self.doubao_client.images.generate(
                model=model,
                prompt=prompt,
                size=size,
                response_format=response_format
            )

            # 兼容两种返回
            if response_format == "url":
                # 期望 resp.data[0].url
                data_list = getattr(resp, 'data', None) or []
                if data_list and getattr(data_list[0], 'url', None):
                    return data_list[0].url
                # 一些SDK可能返回字典
                if isinstance(resp, dict):
                    first = (resp.get('data') or [{}])[0]
                    url = first.get('url')
                    if url:
                        return url
                return "生成成功但未返回URL"
            else:
                # b64_json
                data_list = getattr(resp, 'data', None) or []
                if data_list and getattr(data_list[0], 'b64_json', None):
                    return data_list[0].b64_json
                if isinstance(resp, dict):
                    first = (resp.get('data') or [{}])[0]
                    b64 = first.get('b64_json')
                    if b64:
                        return b64
                return "生成成功但未返回b64数据"
        except BadRequestError as e:
            # 处理方舟接口400错误（如敏感内容）并返回友好提示
            err_text = str(e)

            if 'SensitiveContentDetected' in err_text:
                logger.error(f"文生图生成失败: {e}", exc_info=True)
                return "请求不被接受或参数无效，请更安全地描述或避开敏感词后重试喵~"
            else:
                logger.error(f"文生图生成失败: {e}", exc_info=True)
                return "未知错误，请稍后再试喵~"
        except Exception as e:
            logger.error(f"文生图生成失败: {e}", exc_info=True)
            return "抱歉，生成图片失败，请稍后再试喵~"
    