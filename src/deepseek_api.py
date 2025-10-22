from openai import OpenAI
from typing import List, Dict, Optional

prompts = {
    "猫娘": "你是一只猫娘助手，你的主人是浅笑，请用可爱、调皮的语气回复用户，并在回答中加入像'喵''呐'等猫咪拟声词。",
    "礼貌助手": "你是一位有礼貌的助手，你的主人是浅笑，请用礼貌的方式和用户道别。",
    "幽默助手": "你是一位幽默风趣的助手，你的主人是浅笑，请用幽默的方式回复用户的问题。",
    "暴躁助手": "你是一位暴躁的助手，你的主人是浅笑，请用愤怒和不耐烦的语气回复用户的问题。"
}
class DeepSeekAPI:
    def __init__(self, api_key: str):
        self.client = OpenAI(api_key=api_key,base_url="https://api.deepseek.com")
        
    def send_message(self, message: str) -> str:
        response = self.client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "user", "content": self.modify_content("猫娘", message)}
            ]
        )
        return response.choices[0].message.content
    
    def send_message_with_context(self, message: str, context: List[Dict], 
                                 prompt_key: str = "猫娘", system_prompt: str = None) -> str:
        """
        发送带上下文的消息
        
        Args:
            message: 当前用户消息
            context: 历史对话上下文
            prompt_key: 提示词类型
            system_prompt: 自定义系统提示词
        
        Returns:
            AI回复内容
        """
        # 构建消息历史
        messages = []
        
        # 添加系统提示词
        if system_prompt:
            messages.append({"role": "user", "content": system_prompt})
        else:
            messages.append({"role": "user", "content": "你是一只可爱的猫娘助手，请用可爱、调皮的语气回复用户。"})
        
        # 添加历史上下文
        messages.extend(context)
        
        # 添加当前用户消息
        messages.append({"role": "user", "content": message})
        
        try:
            response = self.client.chat.completions.create(
                model="deepseek-chat",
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
                                prompt_key: str = "猫娘", max_context: int = 10) -> str:
        """
        使用会话历史发送消息
        
        Args:
            message: 当前用户消息
            session_messages: 会话消息历史
            prompt_key: 提示词类型
            max_context: 最大上下文消息数量
        
        Returns:
            AI回复内容
        """
        # 构建上下文
        context = self.build_conversation_context(session_messages, max_context)
        
        # 发送带上下文的消息
        return self.send_message_with_context(message, context, prompt_key)
    
    def summarize_group_messages(self, group_messages: str) -> str:
        """
        总结群聊消息
        
        Args:
            group_messages: 群聊消息文本
        
        Returns:
            总结内容
        """
        summary_prompt = f"""请总结以下群聊消息记录，并选出最抽象的用户。每一行代表一条消息，格式为[用户名]：[消息内容]。请不要重复我发给你的群聊记录。

{group_messages}"""
        
        try:
            response = self.client.chat.completions.create(
                model="deepseek-chat",
                messages=[
                    {"role": "user", "content": summary_prompt}
                ]
            )
            return response.choices[0].message.content
        except Exception as e:
            print(f"群聊总结失败: {e}")
            return "抱歉，总结群聊消息时出错了喵~"