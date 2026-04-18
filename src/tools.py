import re
import sys
import os
import base64
import json
import urllib.parse
import requests
from typing import List, Tuple, Optional
from difflib import SequenceMatcher
from config import ACCOUNT_COOKIE
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from logger_config import get_logger
logger = get_logger('tools')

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

def parse_message_segments(message_value, group_id: str = None, master_user_id: str = None) -> Tuple[str, List[str]]:
    """将 OneBot 消息（字符串或段数组）格式化为可读文本，并提取图片URL列表。
    
    Args:
        message_value: 消息值，可以是字符串或消息段数组
        group_id: 群ID（可选），用于获取群名片
        master_user_id: 主人ID（可选），用于识别主人
    
    Returns:
        Tuple[str, List[str]]: (文本内容, 图片URL列表)
    """
    try:
        text_parts = []
        image_urls = []
        if isinstance(message_value, list):
            for seg in message_value:
                seg_type = seg.get('type')
                seg_data = seg.get('data', {})
                if seg_type == 'text':
                    text_parts.append(seg_data.get('text', ''))
                elif seg_type == 'image':
                    url = seg_data.get('url') or seg_data.get('file') or ''
                    if url:
                        image_urls.append(url)
                    text_parts.append('[图片]')
                elif seg_type == 'face':
                    text_parts.append('[表情]')
                elif seg_type == 'reply':
                    # 避免嵌套解析，这里仅标注
                    text_parts.append(f"[回复:{seg_data.get('id')}]")
                elif seg_type == 'at':
                    qq = seg_data.get('qq', '')
                    # 如果有群ID，尝试获取群名片或昵称（不包含@符号）
                    if group_id and qq:
                        try:
                            import http_api
                            from config import MASTER_USER_CARD
                            # 如果@的是主人，直接使用主人群名片
                            if master_user_id and str(qq) == str(master_user_id):
                                text_parts.append(f"{MASTER_USER_CARD} ")
                            else:
                                # 否则获取群成员信息
                                member_info = http_api.get_group_member_info(group_id, qq)
                                if member_info:
                                    # 优先使用群名片，其次使用昵称，最后使用QQ号
                                    display_name = member_info.get('card') or member_info.get('nickname') or str(qq)
                                    text_parts.append(f"{display_name} ")
                                else:
                                    # 如果获取失败，使用QQ号
                                    text_parts.append(f"{qq} ")
                        except Exception as e:
                            # 如果获取群成员信息失败，使用QQ号
                            logger.warning(f"获取群成员信息失败: {e}")
                            text_parts.append(f"{qq} ")
                    else:
                        # 没有群ID或QQ号，直接使用QQ号
                        text_parts.append(f"{qq} ")
                else:
                    text_parts.append(f"[{seg_type}]")
            return ''.join(text_parts).strip(), image_urls
        elif isinstance(message_value, str):
            return message_value.strip(), []
        else:
            return '', []
    except Exception:
        return '', []




def fetch_image_base64(image_src: str) -> Optional[str]:
    """根据 url/file/base64:// 获取图片的 base64 编码"""
    if not image_src:
        return None
    try:
        # 已经是base64
        if image_src.startswith('base64://'):
            return image_src[len('base64://'):]
        # file 本地
        if image_src.startswith('file://'):
            file_path = image_src[len('file://'):]
            if os.path.exists(file_path):
                with open(file_path, 'rb') as f:
                    return base64.b64encode(f.read()).decode('ascii')
            return None
        # http/https 下载
        if image_src.startswith('http://') or image_src.startswith('https://'):
            import requests
            resp = requests.get(image_src, timeout=10)
            if resp.status_code == 200:
                return base64.b64encode(resp.content).decode('ascii')
            return None
        # 其他情况直接尝试当作路径
        if os.path.exists(image_src):
            with open(image_src, 'rb') as f:
                return base64.b64encode(f.read()).decode('ascii')
    except Exception:
        return None
    return None

def extract_at_users_from_message(data: dict, self_id: str = None) -> List[str]:
    """从消息数据中提取被@的用户ID列表（不包括机器人自己）
    
    Args:
        data: 消息数据字典
        self_id: 机器人自己的ID，如果提供则排除
    
    Returns:
        List[str]: 被@的用户ID列表
    """
    at_users = []
    if not data:
        return at_users
    
    if self_id is None:
        self_id = data.get('self_id')
    
    message_segments = data.get('message', [])
    
    for seg in message_segments:
        if seg.get('type') == 'at':
            at_qq = seg.get('data', {}).get('qq', '')
            if at_qq and str(at_qq) != str(self_id):
                at_users.append(str(at_qq))
    
    return at_users


def text_from_segments(segments) -> str:
    """从 OneBot 消息段列表中拼接纯文本（仅 text 段）。"""
    if not segments:
        return ''
    return ''.join(
        seg.get('data', {}).get('text', '')
        for seg in segments
        if seg.get('type') == 'text'
    )


def is_management_command(content: str) -> bool:
    """检查是否是管理命令
    
    Args:
        content: 消息内容
    
    Returns:
        bool: 是否是管理命令
    """
    if not content.startswith('/'):
        return False
    
    # 获取命令部分
    parts = content.split()
    if not parts:
        return False
    
    command = parts[0].lower()
    
    # 管理命令列表
    management_commands = [
        '/help',  '/sessions', '/stats',  '/voices', '/replymode',
        '/blacklist', '/word', '/violations', '/recall', '/filter', 
        '/trigger', '/group', '/banned', '/admin', '/mute', '/unmute', '/manager'
    ]
    
    return command in management_commands


def strip_plain_at_mentions_from_text(text: str) -> str:
    """去掉正文里手打的 @ 称呼，只保留称呼本身，再送给大模型（避免与协议 at 段重复）。

    仅处理行首或空白后的 @，避免误伤邮箱 a@b.com。
    """
    if not text:
        return text
    pat = re.compile(r'(^|[\s\u200b])@+([^\s@\n]+)')
    out = text
    for _ in range(64):
        n = pat.sub(lambda m: m.group(1) + m.group(2), out)
        if n == out:
            return n
        out = n
    return out


def extract_card_from_comment(comment: str) -> str:
    """从验证消息中提取群名片
    
    格式: <群名片> <其他内容>
    分隔符可能是: 空格、逗号、/、。、|
    
    如果验证消息包含换行符，则忽略换行符之前的内容（通常为问题），
    只从换行符之后的内容中提取群名片（通常为答案）。
    
    Args:
        comment: 验证消息
    
    Returns:
        提取的群名片，如果提取失败返回空字符串
    """
    if not comment:
        return ''
    
    # 去除首尾空白
    comment = comment.strip()
    
    # 如果包含换行符，忽略换行符之前的内容（问题部分），只处理换行符之后的内容（答案部分）
    if '\n' in comment:
        # 找到最后一个换行符，取换行符之后的内容
        # 如果有多个换行符，取最后一个换行符之后的内容
        parts = comment.split('\n')
        # 取最后一部分（答案部分）
        answer_part = parts[-1].strip()
        
        if not answer_part:
            return ''
        
        # 去除"答案："、"答："等常见前缀（不单独匹配"答"，避免"答案："被错误处理）
        answer_part = re.sub(r'^(答案[：:]|答[：:])\s*', '', answer_part)
        answer_part = answer_part.strip()
        
        if not answer_part:
            return ''
        
        # 从答案部分提取群名片（提取第一个部分，以空格、逗号等分隔；支持中文逗号，忽略前导多空格）
        pattern = r'^\s*([^\s,，/。|\t]+)'
        match = re.match(pattern, answer_part)
        
        if match:
            card = match.group(1).strip()
            if card:
                return card
        
        # 如果没有匹配到，返回答案部分的第一部分（去除前缀后）
        return answer_part.split()[0] if answer_part.split() else ''
    
    # 如果没有换行符，按原来的逻辑处理
    # 使用正则表达式匹配第一个部分（群名片）
    # 分隔符：空格、逗号（含中文逗号），/、。、|、制表符；忽略前导多空格
    # 匹配模式：提取第一个非分隔符的连续字符
    pattern = r'^\s*([^\s,，/。|\t]+)'
    match = re.match(pattern, comment)
    
    if match:
        card = match.group(1).strip()
        if card:
            return card
    
    # 如果没有匹配到，返回原comment（去除首尾空白）
    return comment

def extract_image_files_from_message(data: dict) -> List[str]:
    """
    从消息数据中提取图片文件名
    注意：此方法只从消息段中提取图片，回复消息中的图片不会出现在消息段中
    因此，此方法只会提取当前消息的图片，不会包括被回复消息中的图片
    
    Args:
        data: 消息数据
    
    Returns:
        图片文件名列表（只包括当前消息的图片）
    """
    image_files = []
    try:
        message_segments = data.get('message', [])
        for seg in message_segments:
            if seg.get('type') == 'image':
                # 从data.file获取文件名
                image_file = seg.get('data', {}).get('file', '')
                if image_file:
                    image_files.append(image_file)
    except Exception as e:
        # 不导入logger，避免循环依赖，使用print或静默处理
        pass
    return image_files

def get_original_message_content(message_id: str, group_id: str = None, master_user_id: str = None) -> Tuple[Optional[str], List[str]]:
    """调用 HTTP 接口获取原始消息并格式化返回 (text, image_urls)。
    
    Args:
        message_id: 消息ID
        group_id: 群ID（可选），用于获取群名片
        master_user_id: 主人ID（可选），用于识别主人
    
    Returns:
        Tuple[Optional[str], List[str]]: (文本内容, 图片URL列表)
    """
    try:
        import http_api
        result = http_api.get_msg(int(message_id))
        if isinstance(result, dict) and result.get('status') == 'ok':
            data = result.get('data', {})
            message_value = data.get('message')
            text, imgs = parse_message_segments(message_value, group_id=group_id, master_user_id=master_user_id)
            return text, imgs
        return None, []
    except Exception:
        return None, []

def calculate_similarity(str1: str, str2: str) -> float:
    """计算两个字符串的相似度（0-1之间）
    
    Args:
        str1: 第一个字符串
        str2: 第二个字符串
    
    Returns:
        相似度值，范围0-1
    """
    return SequenceMatcher(None, str1.lower(), str2.lower()).ratio()

def get_songmid(song_name: str) -> Optional[Tuple[str, str, str]]:
    """搜索歌曲并获取 songmid，通过相似度匹配找到最佳结果。

    Args:
        song_name: 歌曲名称（用户输入）

    Returns:
        (songmid, 歌名, 歌手) 歌手可能为空字符串；失败返回 None
    """
    # 设置通用 headers（模拟浏览器）
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Referer": "https://y.qq.com/",
        "Origin": "https://y.qq.com",
        "Accept": "application/json",
        "Cookie": ACCOUNT_COOKIE
    }
    
    search_url = f"https://i.y.qq.com/splcloud/fcgi-bin/smartbox_new.fcg?format=json&key={urllib.parse.quote(song_name)}"
    try:
        response = requests.get(search_url, headers=headers, timeout=10)
        data = response.json()
        if 'data' in data and 'song' in data['data'] and data['data']['song']['itemlist']:
            itemlist = data['data']['song']['itemlist']
            
            # 遍历所有结果，找到匹配度最高的
            best_match = None
            best_similarity = 0
            
            for item in itemlist:
                item_name = item.get('name', '')
                similarity = calculate_similarity(song_name, item_name)
                
                logger.debug(f"候选歌曲: {item_name} (相似度: {similarity:.2%})")
                if similarity > best_similarity:
                    best_similarity = similarity
                    best_match = item
            
            if best_match:
                songmid = best_match["mid"]
                name = (best_match.get("name") or "").strip()
                singer_raw = best_match.get("singer")
                if isinstance(singer_raw, list):
                    singer = " / ".join(str(x).strip() for x in singer_raw if x).strip()
                else:
                    singer = (str(singer_raw).strip() if singer_raw is not None else "")
                if not name:
                    name = song_name.strip()
                log_line = f"{name}--{singer}" if singer else name
                logger.info(
                    f"找到最佳匹配歌曲: {log_line} (相似度: {best_similarity:.2%}), songmid: {songmid}"
                )
                return songmid, name, singer
            else:
                logger.warning(f"未找到匹配的歌曲: {song_name}")
                return None
        else:
            logger.warning(f"未找到相关歌曲: {song_name}")
            return None
    except Exception as e:
        logger.error(f"搜索歌曲失败: {e}", exc_info=True)
        return None

def get_play_url(songmid: str):
    """获取歌曲播放链接
    
    Args:
        songmid: 歌曲ID
    
    Returns:
        播放链接URL，如果失败返回 None
    """
    if not songmid:
        return None

    # 设置通用 headers（模拟浏览器）
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Referer": "https://y.qq.com/",
        "Origin": "https://y.qq.com",
        "Accept": "application/json",
        "Content-Type": "application/json",
        "Cookie": ACCOUNT_COOKIE
    }

    payload = {
        "comm": {"uin": 0, "format": "json", "ct": 24, "cv": 1},
        "req_0": {
            "module": "vkey.GetVkeyServer",
            "method": "CgiGetVkey",
            "param": {
                "guid": "10000",
                "songmid": [songmid],
                "songtype": [0],
                "uin": "0",
                "loginflag": 1,
                "platform": "20"
            }
        }
    }

    url = "https://u.y.qq.com/cgi-bin/musicu.fcg"
    try:
        response = requests.post(url, data=json.dumps(payload), headers=headers, timeout=10)
        data = response.json()

        if data.get('code') == 0:
            purl = data['req_0']['data']['midurlinfo'][0].get('purl')
            if purl:
                # 使用官方域名拼接（ws.stream.qqmusic.qq.com 更稳定）
                play_url = f"https://ws.stream.qqmusic.qq.com/{purl}"
                logger.info(f"获取播放链接成功: {play_url}")
                return play_url
            else:
                logger.warning(f"purl 为空，可能受版权或地区限制，songmid: {songmid}")
                return None
        else:
            logger.warning(f"接口错误: code={data.get('code')}, songmid: {songmid}")
            return None
    except Exception as e:
        logger.error(f"获取播放链接失败: {e}", exc_info=True)
        return None