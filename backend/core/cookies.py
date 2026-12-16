"""统一 Cookie 层：一个 CookieStore 供归档/热门/下载共用。

优先级：调用方显式选择 > 托管文件 data/cookie.txt > 可选 bridge。
bridge 仍是可选 provider，不是硬依赖；保留下载 CLI 自有参数兼容。
"""

from __future__ import annotations

from pathlib import Path

from auth_store import CookieStore
from bilibili_video_downloader.cookies import BridgeCookieProvider, CookieProvider


def managed_store() -> CookieStore:
    from core.config import current

    return CookieStore(current().cookie_file)


class UnifiedStoreCookieProvider(CookieProvider):
    """把统一 CookieStore 暴露成下载库的 CookieProvider。"""

    def __init__(self, store: CookieStore | None = None):
        self._store = store or managed_store()

    def get_cookie_header(self) -> str:
        # 不记录、不回显 Cookie 内容；异常也不携带 Cookie。
        try:
            return self._store.load() or ""
        except OSError:
            return ""


def resolve_download_provider(*, explicit: str | None = None, cookie_file=None, anonymous=False):
    """下载模块统一取 Cookie：显式 > 文件 > 托管 store > 可选 bridge > 匿名。"""
    from bilibili_video_downloader.cookies import (
        AnonymousCookieProvider,
        FileCookieProvider,
        StringCookieProvider,
    )

    if anonymous:
        return AnonymousCookieProvider()
    if explicit:
        return StringCookieProvider(explicit)
    if cookie_file:
        return FileCookieProvider(Path(cookie_file))
    header = UnifiedStoreCookieProvider().get_cookie_header()
    if header.strip():
        return StringCookieProvider(header)
    # 托管文件为空时退回可选 bridge（不硬依赖；不可用时由调用方按要求匿名/报错）。
    return BridgeCookieProvider()
