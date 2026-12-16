"""小工具：URL 归一化。"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

_BV_RE = re.compile(r"^(BV[0-9A-Za-z]{10})$", re.IGNORECASE)
_AV_RE = re.compile(r"^(av\d+)$", re.IGNORECASE)
_ALLOWED_HOSTS = ("bilibili.com", "bilibili.cn", "b23.tv")


def normalize_bilibili_url(value: str) -> str:
    """把裸 BV / av 号补成完整 B 站链接；已经是链接的原样返回。"""
    text = (value or "").strip()
    match = _BV_RE.match(text) or _AV_RE.match(text)
    if match:
        return f"https://www.bilibili.com/video/{match.group(1)}"
    return text


def is_allowed_bilibili_url(value: str) -> bool:
    """Only Bilibili hosts may receive our cookies.

    Non-URL strings (e.g. a bare id) are left to yt-dlp; full URLs must have a
    bilibili-family host so the scoped Cookie header cannot leak elsewhere.
    """
    parsed = urlsplit((value or "").strip())
    if parsed.scheme not in ("http", "https"):
        return True
    host = (parsed.hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in _ALLOWED_HOSTS)
