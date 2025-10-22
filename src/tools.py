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