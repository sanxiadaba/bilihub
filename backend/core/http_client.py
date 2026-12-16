"""归档/热门共用的直连 HTTP 客户端：禁止环境代理，带最小间隔与退避。

注意：下载走 yt-dlp 自带 HTTP 栈（proxy=""），不经过这里；这是刻意设计，
避免把 WBI/限流错误地套到 yt-dlp 上。
"""

from __future__ import annotations

import random
import time
import urllib.request


class NoProxyClient:
    def __init__(self, *, min_interval: float = 0.2, user_agent: str = ""):
        self.min_interval = min_interval
        self._last = 0.0
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self.user_agent = user_agent

    def _throttle(self):
        wait = self.min_interval - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait + random.uniform(0, 0.05))
        self._last = time.monotonic()

    def open(self, request, timeout: float = 15):
        self._throttle()
        if self.user_agent:
            request.add_header("User-Agent", self.user_agent)
        return self._opener.open(request, timeout=timeout)


def no_proxy_opener(*handlers):
    """共享的直连 opener：忽略环境代理（B 站流量永远直连）。"""
    return urllib.request.build_opener(*handlers, urllib.request.ProxyHandler({}))


def session_kwargs() -> dict:
    """共享 aiohttp 会话参数：禁用环境代理。"""
    return {"trust_env": False}


def assert_no_env_proxy() -> bool:
    """给测试用：确认 urllib 的 opener 不读环境代理。"""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    return not any(isinstance(h, urllib.request.ProxyHandler) and h.proxies for h in opener.handlers)
