def extract_group_messages_for_summary(history_response):
    messages = history_response.get('data', {}).get('messages', [])
    summary_texts = []
    for msg in messages:
        sender = msg.get('sender', {})
        nickname = sender.get('card') or sender.get('nickname') or str(sender.get('user_id', ''))
        content = ''
        for seg in msg.get('message', []):
            if seg.get('type') == 'text':
                content += seg.get('data', {}).get('text', '')
        if content:
            summary_texts.append(f"[{nickname}]: {content}")
    # 拼接为一个字符串
    return "\n\n".join(summary_texts)
def summary(history_response):
    return "请总结以下群聊消息记录,并选出最抽象的用户,每一行代表一条消息，格式为[用户名]：[消息内容]，请不要重复我发给你的群聊记录\n\n" + extract_group_messages_for_summary(history_response)