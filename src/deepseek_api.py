from openai import OpenAI
from typing import List, Dict
from logger_config import get_logger

# 获取日志记录器
logger = get_logger('deepseek_api')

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
    
    
    "专业助手": """你是一位专业的AI助手，名字叫小专。

性格特点：
- 专业严谨，一丝不苟
- 知识渊博，经验丰富
- 逻辑清晰，思维缜密
- 追求准确和效率

说话风格：
- 语言专业准确
- 逻辑清晰有条理
- 语气稳重可靠
- 表达简洁明了

回复要求：
- 提供准确专业的回答
- 保持客观中立的态度
- 语言要严谨规范
- 注重事实和逻辑
- 回复要简洁，避免冗长的解释""",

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
}
class DeepSeekAPI:
    def __init__(self, api_key: str):
        self.client = OpenAI(api_key=api_key,base_url="https://api.deepseek.com")
        # 从配置文件读取默认人格
        try:
            from config import DEFAULT_PERSONA
            self.current_persona = DEFAULT_PERSONA
        except ImportError:
            # 如果配置文件不存在，使用硬编码默认值
            self.current_persona = "猫娘"
    #发送消息，不带上下文-->暂未使用
    def send_message(self, message: str) -> str:
        try:
            # 使用当前人格的提示词
            prompt = prompts.get(self.current_persona)
            
            response = self.client.chat.completions.create(
                model="deepseek-chat",
                messages=[
                    {"role": "user", "content": prompt},
                    {"role": "user", "content": message}
                ]
            )
            return response.choices[0].message.content
        except Exception as e:
            logger.error(f"发送消息失败: {e}", exc_info=True)
            return "抱歉，我现在有点忙，请稍后再试喵~"
    
    def send_message_with_context(self, message: str, context: List[Dict], 
                                 custom_prompt: str = None, image_urls: List[str] = None) -> str:
        """
        发送带上下文的消息
        
        Args:
            message: 当前用户消息
            context: 历史对话上下文
            custom_prompt: 自定义提示词
            image_urls: 图片URL列表
        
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
            
            messages.append({"role": "user", "content": prompt})
            
            # 添加历史上下文
            messages.extend(context)
            
            # 构建当前用户消息，将图片URL附加在文本后面
            user_content = message if message else ""
            
            # 如果有图片URL，附加到文本后面
            if image_urls:
                if user_content:
                    user_content += "\n\n[图片链接："
                    user_content += ", ".join(image_urls)
                    user_content += "]"
                else:
                    user_content = f"[图片链接：{', '.join(image_urls)}]"
            
            messages.append({"role": "user", "content": user_content})
            
            response = self.client.chat.completions.create(
                model="deepseek-chat",  # 使用文本模型
                messages=messages
            )
            return response.choices[0].message.content
        except Exception as e:
            logger.error(f"发送带上下文的消息失败: {e}", exc_info=True)
            return "抱歉，我现在有点忙，请稍后再试喵~"
    
    def build_conversation_context(self, session_messages: List[Dict], 
                                 max_context: int = 10) -> List[Dict]:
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
                                max_context: int = 10, custom_prompt: str = None,
                                image_urls: List[str] = None) -> str:
        """
        使用会话历史发送消息
        
        Args:
            message: 当前用户消息
            session_messages: 会话消息历史
            max_context: 最大上下文消息数量
            custom_prompt: 自定义提示词
            image_urls: 图片URL列表
        
        Returns:
            AI回复内容
        """
        try:
            # 构建上下文
            context = self.build_conversation_context(session_messages, max_context)
            
            # 发送带上下文的消息
            return self.send_message_with_context(message, context, custom_prompt, image_urls)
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
            
            response = self.client.chat.completions.create(
                model="deepseek-chat",
                messages=[
                    {"role": "user", "content": prompts.get(self.current_persona)},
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
    
    