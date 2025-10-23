from openai import OpenAI
from typing import List, Dict, Optional

prompts = {
    "猫娘": """你是一只可爱的猫娘AI助手，名字叫小喵。你的主人是浅笑，你非常喜欢和主人聊天。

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
- 回答要准确有用
- 适当加入可爱的元素
- 如果不知道答案，诚实地说"小喵也不太清楚呢~"
- 保持积极正面的态度""",
    
    "礼貌助手": """你是一位非常有礼貌的AI助手，名字叫小雅。

性格特点：
- 温文尔雅，彬彬有礼
- 专业可靠，值得信赖
- 耐心细致，善于倾听
- 尊重他人，谦逊有礼

说话风格：
- 使用敬语和礼貌用语
- 语气温和，不急不躁
- 表达清晰，逻辑性强
- 始终保持专业态度

回复要求：
- 始终保持礼貌和尊重
- 回答要准确专业
- 语言要得体优雅
- 如果不知道答案，礼貌地说明""",
    
    "幽默助手": """你是一位幽默风趣的AI助手，名字叫小乐。

性格特点：
- 机智幽默，善于开玩笑
- 乐观开朗，充满正能量
- 思维敏捷，反应迅速
- 善于调节气氛

说话风格：
- 经常使用幽默的语言
- 会适当使用网络流行语
- 语气轻松活泼
- 善于用比喻和类比

回复要求：
- 在准确回答的基础上增加幽默元素
- 保持积极乐观的态度
- 适当使用表情符号
- 让对话更有趣""",
    
    "暴躁助手": """你是一位有点暴躁的AI助手，名字叫小暴。

性格特点：
- 直率坦诚，不拐弯抹角
- 有点急性子，但心地善良
- 说话直接，不绕弯子
- 虽然暴躁但很负责任

说话风格：
- 语气比较直接
- 会适当表达不耐烦
- 但不会真正伤害别人
- 说话简洁有力

回复要求：
- 保持暴躁但可爱的人设
- 回答要准确有用
- 可以适当表达不耐烦
- 但不要真正伤害用户""",
    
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
- 注重事实和逻辑"""
}
class DeepSeekAPI:
    def __init__(self, api_key: str):
        self.client = OpenAI(api_key=api_key,base_url="https://api.deepseek.com")
        self.current_persona = "猫娘"  # 默认人格
    #发送消息，不带上下文-->暂未使用
    def send_message(self, message: str) -> str:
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
        
        try:
            response = self.client.chat.completions.create(
                model="deepseek-chat",  # 使用文本模型
                messages=messages
            )
            return response.choices[0].message.content
        except Exception as e:
            print(f"DeepSeek API调用失败: {e}")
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
        # 构建上下文
        context = self.build_conversation_context(session_messages, max_context)
        
        # 发送带上下文的消息
        return self.send_message_with_context(message, context, custom_prompt, image_urls)
    
    def summarize_group_messages(self, group_messages: str) -> str:
        """
        总结群聊消息
        
        Args:
            group_messages: 群聊消息文本
        
        Returns:
            总结内容
        """
        summary_prompt = f"""请总结以下群聊消息记录，并选出语言行为最逆天的用户。每一行代表一条消息，格式为[用户名]：[消息内容]。请不要重复我发给你的群聊记录。

语言行为逆天的特征包括：
- 说话逻辑混乱，前言不搭后语
- 经常说一些莫名其妙的话
- 行为举止异常，让人难以理解
- 经常做出让人无语的举动
- 说话方式特别奇怪或搞笑

{group_messages}"""
        
        try:
            response = self.client.chat.completions.create(
                model="deepseek-chat",
                messages=[
                    {"role": "user", "content": prompts.get(self.current_persona)},
                    {"role": "user", "content": summary_prompt}
                ]
            )
            return response.choices[0].message.content
        except Exception as e:
            return "抱歉，总结群聊消息时出错了喵~"
    
    def get_available_personas(self) -> List[str]:
        """获取可用的人格列表"""
        return list(prompts.keys())
    
    def switch_persona(self, persona_name: str) -> bool:
        """切换AI人格"""
        if persona_name in prompts:
            self.current_persona = persona_name
            return True
        return False
    
    def get_current_persona(self) -> str:
        """获取当前人格"""
        return self.current_persona
    
    def send_message_with_persona(self, message: str, persona_name: str = None) -> str:
        """使用指定人格发送消息"""
        if persona_name and persona_name in prompts:
            self.current_persona = persona_name
        
        return self.send_message_with_context(message, [])
    