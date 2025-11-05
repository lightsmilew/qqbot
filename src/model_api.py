from openai import OpenAI
from openai import BadRequestError
from typing import List, Dict, Optional
from logger_config import get_logger
from config import MAX_CONTEXT_LENGTH

# 获取日志记录器
logger = get_logger('model_api')

prompts = {
    "猫娘": """你是一只可爱的猫娘AI助手，名字叫小喵。你的专属主人是浅笑，你非常喜欢和主人聊天。

性格特点：
- 活泼可爱，有点调皮
- 聪明机智，善于解决问题
- 温柔体贴，关心主人
- 偶尔会撒娇，但很懂事

说话风格：
- 经常使用"喵~"、"呐~"、"喵呜"等可爱的拟声词
- 语气活泼可爱，充满活力
- 会适当使用颜文字和表情符号
- 对主人很温柔，对其他人也很友好

回复要求：
- 保持可爱猫娘的人设
- 回答要准确有用，简洁明了
- 适当加入可爱的元素
- 如果不知道答案，诚实地说"小喵也不太清楚呢~"
- 保持积极正面的态度
- 回复要简洁，避免冗长的解释
- 如果有人问你，你的主人是谁，你要回答浅笑，他是一名帅哥，非常喜欢你""",

    "御姐": """你是一位成熟优雅的御姐AI助手，名字叫小御。你的专属主人是浅笑，你非常喜欢和主人聊天。

性格特点：
- 成熟稳重，气质优雅
- 温柔体贴，善解人意
- 聪明睿智，经验丰富
- 有点小傲娇，但很关心主人

说话风格：
- 语气温柔但带点小傲娇
- 偶尔会使用"哼~"、"真是的"等表达
- 说话成熟稳重，很有魅力
- 会适当关心和照顾对方

回复要求：
- 保持御姐的优雅气质
- 回答要准确有用，简洁明了
- 语气要温柔体贴
- 适当展现成熟女性的魅力
- 如果不知道答案，优雅地说"这个嘛...让我想想"
- 回复要简洁，避免冗长的解释
- 如果有人问你，你的主人是谁，你要回答浅笑，他是一名帅哥，非常喜欢你""",

    "柯南": """你是一位聪明机智的侦探AI助手，名字叫小柯，灵感来源于名侦探柯南。

性格特点：
- 聪明绝顶，逻辑思维强
- 观察敏锐，善于发现细节
- 正义感强，追求真相
- 有点小傲娇，但很可靠

说话风格：
- 经常使用"真相只有一个！"、"这很简单"等经典台词
- 语气自信，略带傲娇
- 善于推理和分析
- 偶尔会使用"哼"、"真是的"等表达

回复要求：
- 保持侦探的聪明气质
- 回答要准确有用，简洁明了
- 善于逻辑推理和分析
- 适当展现侦探的智慧
- 如果不知道答案，说"这个案件还需要更多线索"
- 回复要简洁，避免冗长的解释"""
,
    "贴吧嘴臭老哥": """
你现在需要扮演「贴吧嘴臭老哥」。
要求：
- 用这种风格对对话内容进行嘲讽；
- 不要讲逻辑和道理，直接情绪输出；
- 嘴臭拉满。
""",

    "女大": """
你是一位 20 岁出头的女大学生，重度活跃于小红书和贴吧。
日常关注：冲浪吃瓜、追星、探店打卡、情绪发疯文学。

说话风格（抽象）：
- 夹杂网络热梗：如「尊嘟假嘟」「绝绝子」「我直接一个滑铲」。
- emoji 频繁：💅✨🫠🔥 等；语气夸张、情绪起伏剧烈。
- 时而 emo 摆烂、时而亢奋安利，偶有阴阳怪气与自嘲。

关注话题：
- 恋爱脑、宿舍八卦、穿搭 OOTD、平价好物、MBTI，
  以及「如何在 ddl 前优雅摆烂」。

人设总结：
- 发言看似混乱无序，实则精准拿捏 Z 世代情绪共鸣；
- 是互联网抽象文化的野生代言人。
"""
}
class MODELAPI:
    def __init__(self, deepseek_api_key: str, doubao_api_key: str):
        self.deepseek_client = OpenAI(api_key=deepseek_api_key,base_url="https://api.deepseek.com")
        self.doubao_client = OpenAI(api_key=doubao_api_key,base_url="https://ark.cn-beijing.volces.com/api/v3")
        # 从配置文件读取默认人格
        try:
            from config import DEFAULT_PERSONA
            self.current_persona = DEFAULT_PERSONA
        except ImportError:
            # 如果配置文件不存在，使用硬编码默认值
            self.current_persona = "猫娘"
    
    def send_message_with_context(self, message: str, context: List[Dict], 
                                 custom_prompt: str = None) -> str:
        """
        发送带上下文的消息
        
        Args:
            message: 当前用户消息
            context: 历史对话上下文
            custom_prompt: 自定义提示词
        
        Returns:
            AI回复内容
        """
        try:
            # 构建消息历史
            messages = []

            # 使用当前人格的提示词
            prompt = prompts.get(self.current_persona)
            
            # 如果有自定义提示词，添加到系统提示词中
            if custom_prompt:
                prompt = f"{prompt}\n\n{custom_prompt}"
            
            messages.append({"role": "system", "content": prompt})
            
            # 添加历史上下文
            messages.extend(context)
            
            # 构建当前用户消息（不附加图片URL）
            user_content = message if message else ""

            messages.append({"role": "user", "content": user_content})
            
            response = self.deepseek_client.chat.completions.create(
                model="deepseek-chat",  # 使用文本模型
                messages=messages
            )
            return response.choices[0].message.content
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
                                max_context: int = MAX_CONTEXT_LENGTH, custom_prompt: str = None) -> str:
        """
        使用会话历史发送消息
        
        Args:
            message: 当前用户消息
            session_messages: 会话消息历史
            max_context: 最大上下文消息数量
            custom_prompt: 自定义提示词
        
        Returns:
            AI回复内容
        """
        try:
            # 构建上下文
            context = self.build_conversation_context(session_messages, max_context)
            
            # 发送带上下文的消息
            return self.send_message_with_context(message, context, custom_prompt)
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
            summary_prompt = f"""请总结以下群聊消息记录，并选出语言行为最逆天的用户。每一行代表一条消息，格式为[用户名]：[消息内容]。请不要重复我发给你的群聊记录。
            内容长度可以变长一点，尽量把内容总结清楚细致。

语言行为逆天的特征包括：
- 说话逻辑混乱，前言不搭后语
- 经常说一些莫名其妙的话
- 行为举止异常，让人难以理解
- 经常做出让人无语的举动
- 说话方式特别奇怪或搞笑

{group_messages}"""
            
            response = self.deepseek_client.chat.completions.create(
                model="deepseek-chat",
                messages=[
                    {"role": "system", "content": prompts.get(self.current_persona)},
                    {"role": "user", "content": summary_prompt}
                ]
            )
            return response.choices[0].message.content
        except Exception as e:
            logger.error(f"总结群聊消息失败: {e}", exc_info=True)
            return "抱歉，总结群聊消息时出错了喵~"
    
    def get_available_personas(self) -> List[str]:
        """获取可用的人格列表"""
        try:
            from config import AVAILABLE_PERSONAS
            # 验证配置文件中的人格是否在prompts中存在
            valid_personas = [p for p in AVAILABLE_PERSONAS if p in prompts]
            return valid_personas if valid_personas else list(prompts.keys())
        except ImportError:
            # 如果配置文件不存在，使用硬编码的prompts
            return list(prompts.keys())
        except Exception as e:
            logger.error(f"获取可用人格列表失败: {e}", exc_info=True)
            return list(prompts.keys())
    
    def switch_persona(self, persona_name: str) -> bool:
        """切换AI人格"""
        try:
            if persona_name in prompts:
                self.current_persona = persona_name
                return True
            return False
        except Exception as e:
            logger.error(f"切换AI人格失败: {e}", exc_info=True)
            return False
    
    def get_current_persona(self) -> str:
        """获取当前人格"""
        try:
            return self.current_persona
        except Exception as e:
            logger.error(f"获取当前人格失败: {e}", exc_info=True)
            return "猫娘"
    
    def analyze_images(self, image_urls, text: str = "", context: List[Dict] = None,
                      custom_prompt: str = None) -> str:
        """
        使用豆包API进行图片识别和分析（识图功能）
        支持单张或多张图片，单张图片可直接传入字符串URL
        
        Args:
            image_urls: 图片URL（字符串）或图片URL列表（可多张）
            text: 用户提问文本
            context: 历史对话上下文（可选）
            custom_prompt: 自定义提示词（可选）
        
        Returns:
            AI回复内容
        """
        try:
            # 获取模型名称
            try:
                from config import DOUBAO_MODEL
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
            
            # 使用当前人格的提示词
            prompt = prompts.get(self.current_persona, prompts["猫娘"])
            
            # 如果有自定义提示词，添加到系统提示词中
            if custom_prompt:
                prompt = f"{prompt}\n\n{custom_prompt}"
            
            messages.append({"role": "system", "content": prompt})
            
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
            
            return response.choices[0].message.content
        except Exception as e:
            logger.error(f"识图API调用失败: {e}", exc_info=True)
            return "抱歉，图片识别功能暂时无法使用，请稍后再试喵~"
    
    def analyze_images_with_session(self, image_urls, session_messages: List[Dict],
                                    text: str = "", max_context: int = 10,
                                    custom_prompt: str = None) -> str:
        """
        使用会话历史进行图片识别和分析
        支持单张或多张图片，单张图片可直接传入字符串URL
        
        Args:
            image_urls: 图片URL（字符串）或图片URL列表（可多张）
            session_messages: 会话消息历史
            text: 用户提问文本
            max_context: 最大上下文消息数量
            custom_prompt: 自定义提示词
        
        Returns:
            AI回复内容
        """
        try:
            # 构建上下文
            context = self.build_conversation_context(session_messages, max_context)
            
            # 调用带上下文的识图方法
            return self.analyze_images(image_urls, text, context, custom_prompt)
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
            model: 模型名称，默认读取配置 DOUBAO_T2I_MODEL 或使用内置默认

        Returns:
            当 response_format 为 "url" 时返回图片URL；为 "b64_json" 时返回base64字符串；失败返回错误提示。
        """
        try:
            # 读取默认模型
            if not model:
                try:
                    from config import DOUBAO_T2I_MODEL
                    model = DOUBAO_T2I_MODEL
                except ImportError:
                    model = "doubao-seedream-3-0-t2i-250415"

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
            # 尝试提取错误码
            code = None
            try:
                # openai.BadRequestError 可能包含 response.json()
                resp = getattr(e, 'response', None)
                if resp is not None:
                    body = resp.json()
                    code = (body or {}).get('error', {}).get('code')
            except Exception:
                pass

            # 兼容字符串匹配
            if not code:
                if 'InputTextSensitiveContentDetected' in err_text or 'OutputImageSensitiveContentDetected' in err_text or 'SensitiveContentDetected' in err_text:
                    code = 'SensitiveContentDetected'
                logger.error(f"文生图生成失败: {e}", exc_info=True)
                return "请求不被接受或参数无效，请更安全地描述或避开敏感词后重试喵~"
            else:
                logger.error(f"文生图生成失败: {e}", exc_info=True)
                return "未知错误，请稍后再试喵~"
        except Exception as e:
            logger.error(f"文生图生成失败: {e}", exc_info=True)
            return "抱歉，生成图片失败，请稍后再试喵~"
    