# -*- coding: utf-8 -*-
"""音乐播放页：仅用路径中的随机 token 标识歌曲；使用 ThreadingHTTPServer 避免并发访问时单线程阻塞。"""
import html
import re
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Dict, Optional, Tuple
from urllib.parse import urlparse

import tools as tl
from config import MUSIC_PLAY_TOKEN_TTL_SECONDS
from logger_config import get_logger

logger = get_logger("music_web")

_MUSIC_LOCK = threading.Lock()
# token -> {"songmid": str, "title": str, "exp": monotonic}
_MUSIC_ENTRIES: Dict[str, dict] = {}
_MUSIC_TOKEN_TTL = float(MUSIC_PLAY_TOKEN_TTL_SECONDS)
_MUSIC_TOKEN_TTL_MINUTES = max(1, int(MUSIC_PLAY_TOKEN_TTL_SECONDS // 60))
_MUSIC_MAX_ENTRIES = 4000


def register_music_play(songmid: str, title: str) -> str:
    """登记一次播放，返回仅用于 URL 的随机 token（线程安全）。"""
    exp = time.monotonic() + _MUSIC_TOKEN_TTL
    with _MUSIC_LOCK:
        _music_prune_locked()
        for _ in range(8):
            token = secrets.token_urlsafe(12)
            if token not in _MUSIC_ENTRIES:
                _MUSIC_ENTRIES[token] = {"songmid": songmid, "title": title, "exp": exp}
                return token
        token = secrets.token_urlsafe(16)
        _MUSIC_ENTRIES[token] = {"songmid": songmid, "title": title, "exp": exp}
        return token


def _music_prune_locked() -> None:
    now = time.monotonic()
    dead = [k for k, v in _MUSIC_ENTRIES.items() if v["exp"] < now]
    for k in dead:
        del _MUSIC_ENTRIES[k]
    if len(_MUSIC_ENTRIES) > _MUSIC_MAX_ENTRIES:
        items = sorted(_MUSIC_ENTRIES.items(), key=lambda kv: kv[1]["exp"])
        for k, _ in items[: max(500, len(items) // 2)]:
            _MUSIC_ENTRIES.pop(k, None)


def lookup_music_play(token: str) -> Optional[Tuple[str, str]]:
    """根据 token 返回 (songmid, title)；无效或过期返回 None。"""
    if not token or "/" in token or "\\" in token:
        return None
    with _MUSIC_LOCK:
        _music_prune_locked()
        rec = _MUSIC_ENTRIES.get(token)
        if not rec:
            return None
        if rec["exp"] < time.monotonic():
            del _MUSIC_ENTRIES[token]
            return None
        return rec["songmid"], rec["title"]


_TITLE_PAIR = re.compile(r"^《(.+?)》--(.+)$")
_TITLE_SOLO = re.compile(r"^《(.+?)》$")


def _doc_tab_title(title: str) -> str:
    """浏览器标签页标题：无书名号，有歌手时为「歌名 - 歌手」。"""
    t = title.strip()
    m = _TITLE_PAIR.match(t)
    if m:
        return html.escape(f"{m.group(1)} - {m.group(2)}", quote=True)
    m2 = _TITLE_SOLO.match(t)
    if m2:
        return html.escape(m2.group(1), quote=True)
    return html.escape(t, quote=True)


def _title_head_html(title: str) -> str:
    """页面大标题区：歌名与歌手均居中，歌名不显示书名号。"""
    t = title.strip()
    m = _TITLE_PAIR.match(t)
    if m:
        song, singer = m.group(1), m.group(2)
        es, ev = html.escape(song, quote=True), html.escape(singer, quote=True)
        return f"""<div class="head-block">
<div class="song-line">{es}</div>
<div class="singer-row">{ev}</div>
</div>"""
    m2 = _TITLE_SOLO.match(t)
    if m2:
        es = html.escape(m2.group(1), quote=True)
        return f'<div class="head-block"><div class="song-line">{es}</div></div>'
    et = html.escape(t, quote=True)
    return f'<div class="head-block"><div class="song-line">{et}</div></div>'


_MUSIC_BASE_CSS = """
:root {
  --bg0: #eef1f8;
  --bg1: #e4e9f2;
  --card: #ffffff;
  --card-border: rgba(15, 23, 42, 0.08);
  --text: #1a1f2e;
  --muted: #5a6270;
  --accent: #3d5afe;
  --accent-soft: rgba(61, 90, 254, 0.1);
  --danger: #c62828;
  --shadow: 0 14px 44px rgba(15, 23, 42, 0.1);
  --radius: 20px;
}
* { box-sizing: border-box; }
html { height: 100%; }
body {
  min-height: 100%;
  margin: 0;
  font-family: "Segoe UI", system-ui, -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif;
  color: var(--text);
  background: var(--bg0);
  background-image:
    radial-gradient(ellipse 100% 65% at 50% -15%, rgba(61, 90, 254, 0.12), transparent 48%),
    linear-gradient(180deg, var(--bg0) 0%, var(--bg1) 100%);
  -webkit-font-smoothing: antialiased;
}
.wrap {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: clamp(1rem, 4vw, 2.5rem);
}
.card {
  width: 100%;
  max-width: 28rem;
  padding: clamp(1.6rem, 5vw, 2.4rem);
  background: var(--card);
  border: 1px solid var(--card-border);
  border-radius: var(--radius);
  box-shadow: var(--shadow);
  text-align: center;
}
.badge {
  display: flex;
  width: 100%;
  justify-content: center;
  align-items: center;
  gap: 0.4rem;
  font-size: 0.7rem;
  font-weight: 650;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--accent);
  margin: 0 0 1.1rem;
}
.badge svg { width: 1.05rem; height: 1.05rem; opacity: 0.88; }
.head-block {
  margin-bottom: 1.35rem;
  text-align: center;
}
.song-line {
  font-size: clamp(1.35rem, 5.2vw, 1.85rem);
  font-weight: 750;
  letter-spacing: -0.02em;
  line-height: 1.25;
  background: linear-gradient(105deg, #1a1f2e 0%, #3d4a63 100%);
  -webkit-background-clip: text;
  background-clip: text;
  -webkit-text-fill-color: transparent;
  color: transparent;
}
@supports not ((-webkit-background-clip: text) or (background-clip: text)) {
  .song-line { color: var(--text); -webkit-text-fill-color: var(--text); }
}
.singer-row {
  margin-top: 0.5rem;
  font-size: clamp(0.95rem, 3vw, 1.05rem);
  line-height: 1.45;
  color: var(--muted);
  font-weight: 500;
  text-align: center;
}
.player-shell {
  padding: 0.85rem 0.55rem;
  margin: 0 auto;
  max-width: 100%;
  border-radius: 14px;
  background: #f4f6fa;
  border: 1px solid rgba(15, 23, 42, 0.06);
  text-align: left;
}
audio {
  display: block;
  width: 100%;
  height: 2.85rem;
  margin: 0;
  border-radius: 10px;
}
audio::-webkit-media-controls-panel {
  background: #f8f9fc;
}
.hint {
  margin: 0.9rem 0 0;
  font-size: 0.8rem;
  color: var(--accent);
  line-height: 1.45;
  padding: 0.7rem 0.85rem;
  border-radius: 11px;
  background: var(--accent-soft);
  border: 1px solid rgba(61, 90, 254, 0.22);
  text-align: center;
}
.note {
  margin: 1.05rem 0 0;
  font-size: 0.78rem;
  color: var(--muted);
  line-height: 1.55;
  text-align: center;
}
.err {
  margin: 0;
  font-size: 0.92rem;
  color: var(--danger);
  line-height: 1.55;
}
.err-title { margin: 0 0 0.45rem; font-size: 1.02rem; font-weight: 650; color: var(--text); }
"""

_MUSIC_ICON_SVG = """<svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true"><path d="M9 18V6l12-2v12" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/><circle cx="6" cy="18" r="3" stroke="currentColor" stroke-width="2"/><circle cx="18" cy="16" r="3" stroke="currentColor" stroke-width="2"/></svg>"""


def _music_doc(title_escaped: str, inner_body: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="color-scheme" content="light">
<meta name="theme-color" content="#eef1f8">
<title>{title_escaped}</title>
<style>{_MUSIC_BASE_CSS}</style>
</head>
<body>
<div class="wrap">
<div class="card">
{inner_body}
</div>
</div>
</body>
</html>"""


class _MusicPageHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        logger.info("%s - %s", self.address_string(), fmt % args)

    def _send(self, code: int, body: str, content_type: str = "text/html; charset=utf-8"):
        raw = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        try:
            parsed = urlparse(self.path)
            path = (parsed.path or "/").rstrip("/") or "/"

            if path.startswith("/music/"):
                token = path[7:]
                if not token or "/" in token:
                    inner = f"""<p class="badge">{_MUSIC_ICON_SVG} 无效</p>
<p class="err-title">链接格式不正确</p>
<p class="err">请使用机器人发送的完整播放链接。</p>"""
                    self._send(404, _music_doc("无效链接", inner))
                    return

                row = lookup_music_play(token)
                if not row:
                    inner = f"""<p class="badge">{_MUSIC_ICON_SVG} 已失效</p>
<p class="err-title">无法打开</p>
<p class="err">链接无效或已过期，请在 QQ 中重新使用 /music 获取新链接。</p>"""
                    self._send(404, _music_doc("链接已失效", inner))
                    return

                songmid, title = row
                play_url = tl.get_play_url(songmid)

                if not play_url:
                    inner = f"""<p class="badge">{_MUSIC_ICON_SVG} 无法播放</p>
{_title_head_html(title)}
<p class="err">暂时无法获取播放地址，可能受版权或接口限制。</p>
<p class="note">请稍后在 QQ 中重新搜索同一首歌。</p>"""
                    self._send(200, _music_doc(_doc_tab_title(title), inner))
                    return

                esc_url = html.escape(play_url, quote=True)
                inner = f"""<p class="badge">{_MUSIC_ICON_SVG} 播放</p>
{_title_head_html(title)}
<div class="player-shell">
<audio id="player" controls playsinline src="{esc_url}"></audio>
</div>
<p id="autoplay-hint" class="hint" hidden>若未自动播放，请点击播放器上的播放键。</p>
<p class="note">此链接约 {_MUSIC_TOKEN_TTL_MINUTES} 分钟内有效，过期后请在 QQ 中重新使用 /music。</p>
<script>
(function () {{
  var a = document.getElementById("player");
  var h = document.getElementById("autoplay-hint");
  if (!a || !h) return;
  a.play().then(function () {{ h.hidden = true; }}).catch(function () {{ h.hidden = false; }});
}})();
</script>"""
                self._send(200, _music_doc(_doc_tab_title(title), inner))
                return

            if path == "/music":
                inner = f"""<p class="badge">{_MUSIC_ICON_SVG} 提示</p>
<p class="err-title">缺少播放标识</p>
<p class="err">请打开由 QQ 机器人发送的完整链接（路径末尾会带一串随机字符）。</p>"""
                self._send(400, _music_doc("播放", inner))
                return

            inner404 = f"""<p class="badge">{_MUSIC_ICON_SVG} 404</p>
<p class="err-title">未找到</p>
<p class="err">该地址没有对应页面。</p>"""
            self._send(404, _music_doc("未找到", inner404))
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except Exception as e:
            logger.error("音乐页请求处理异常: %s", e, exc_info=True)
            try:
                inner_err = """<p class="badge">错误</p>
<p class="err-title">服务异常</p>
<p class="err">请稍后重试；若多次出现请重启机器人进程。</p>"""
                self._send(500, _music_doc("错误", inner_err))
            except Exception:
                pass


def start_music_web_server(bind: str, port: int) -> threading.Thread:
    def run():
        try:
            server = ThreadingHTTPServer((bind, port), _MusicPageHandler)
            logger.info(
                "音乐网页服务监听 http://%s:%s/music/<token>（多线程，避免并发请求互相阻塞）",
                bind,
                port,
            )
            server.serve_forever()
        except OSError as e:
            logger.error("音乐网页服务启动失败（若使用 80 端口，Windows 上通常需要管理员权限）: %s", e)

    thread = threading.Thread(target=run, name="music-web", daemon=True)
    thread.start()
    return thread
