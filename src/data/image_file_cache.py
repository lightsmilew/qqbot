#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
拉图还原用图片缓存：仅存磁盘文件（不按文件名存 SQLite）。
目录由 config.IMAGE_CACHE_DIR 指定（相对项目根目录）。
"""

from __future__ import annotations

import base64
import os
import re
import time
from typing import Optional

from logger_config import get_logger

logger = get_logger("image_file_cache")

_DATA_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.dirname(os.path.dirname(_DATA_DIR))

_SAFE_NAME_RE = re.compile(r"^[a-zA-Z0-9._-]{1,255}$")


def _cache_dir() -> str:
    try:
        from config import IMAGE_CACHE_DIR
    except ImportError:
        IMAGE_CACHE_DIR = "cache/images"
    path = os.path.join(_PROJECT_ROOT, IMAGE_CACHE_DIR)
    os.makedirs(path, exist_ok=True)
    return path


def safe_image_cache_basename(file_name: str) -> Optional[str]:
    """仅允许单层安全文件名，防止路径穿越。"""
    if not file_name or not str(file_name).strip():
        return None
    base = os.path.basename(str(file_name).strip())
    if not base or base in (".", ".."):
        return None
    if os.path.sep in base or (os.altsep and os.altsep in base):
        return None
    if not _SAFE_NAME_RE.match(base):
        logger.warning("跳过不安全的图片缓存文件名: %r", file_name)
        return None
    return base


def cache_image_file(file_name: str, image_base64: str) -> bool:
    """将 base64 图片写入缓存目录，按文件名覆盖。成功返回 True。"""
    if not image_base64:
        return False
    safe = safe_image_cache_basename(file_name)
    if not safe:
        return False
    raw = image_base64.strip()
    if raw.startswith("base64://"):
        raw = raw[len("base64://") :]
    try:
        data = base64.b64decode(raw, validate=False)
    except Exception as e:
        logger.warning("图片 base64 解码失败 %s: %s", safe, e)
        return False
    if not data:
        return False
    path = os.path.join(_cache_dir(), safe)
    try:
        with open(path, "wb") as f:
            f.write(data)
        return True
    except OSError as e:
        logger.error("写入图片缓存失败 %s: %s", path, e, exc_info=True)
        return False


def get_cached_image_base64(file_name: str) -> Optional[str]:
    """按 QQ 图片 file 名读取缓存，返回纯 base64 字符串（无 base64:// 前缀）。"""
    safe = safe_image_cache_basename(file_name)
    if not safe:
        return None
    path = os.path.join(_cache_dir(), safe)
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "rb") as f:
            return base64.b64encode(f.read()).decode("ascii")
    except OSError as e:
        logger.error("读取图片缓存失败 %s: %s", path, e, exc_info=True)
        return None


def count_cached_image_files() -> int:
    d = _cache_dir()
    if not os.path.isdir(d):
        return 0
    n = 0
    for name in os.listdir(d):
        if os.path.isfile(os.path.join(d, name)):
            n += 1
    return n


def clear_all_cached_images() -> int:
    """删除缓存目录下所有文件，返回删除数量。"""
    d = _cache_dir()
    if not os.path.isdir(d):
        return 0
    removed = 0
    for name in os.listdir(d):
        fp = os.path.join(d, name)
        if not os.path.isfile(fp):
            continue
        try:
            os.remove(fp)
            removed += 1
        except OSError as e:
            logger.warning("删除缓存图片失败 %s: %s", fp, e)
    return removed


def cleanup_old_cached_images(days: int) -> int:
    """按文件 mtime 删除早于阈值天的缓存文件（与日志清理策略一致，按天）。"""
    if days < 1:
        return 0
    d = _cache_dir()
    if not os.path.isdir(d):
        return 0
    threshold = time.time() - days * 86400
    removed = 0
    for name in os.listdir(d):
        fp = os.path.join(d, name)
        if not os.path.isfile(fp):
            continue
        try:
            if os.path.getmtime(fp) < threshold:
                os.remove(fp)
                removed += 1
        except OSError as e:
            logger.warning("按时间清理缓存图片失败 %s: %s", fp, e)
    return removed
