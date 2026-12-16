"""Bilibili 视频下载库：可复用、参数显式、只依赖 yt-dlp。"""

from .cookies import (
    AnonymousCookieProvider,
    BridgeCookieProvider,
    CookieProvider,
    FileCookieProvider,
    StringCookieProvider,
    default_bridge_command,
)
from .downloader import BilibiliVideoDownloader
from .errors import (
    BridgeCookieError,
    ConfigurationError,
    CookieError,
    DependencyMissingError,
    DownloaderError,
    DownloadFailedError,
)
from .models import DownloadResult
from .options import DEFAULT_OUTPUT_TEMPLATE, DownloadOptions

__all__ = [
    "BilibiliVideoDownloader",
    "DownloadOptions",
    "DownloadResult",
    "CookieProvider",
    "AnonymousCookieProvider",
    "StringCookieProvider",
    "FileCookieProvider",
    "BridgeCookieProvider",
    "default_bridge_command",
    "DownloaderError",
    "CookieError",
    "BridgeCookieError",
    "DownloadFailedError",
    "DependencyMissingError",
    "ConfigurationError",
    "DEFAULT_OUTPUT_TEMPLATE",
]

__version__ = "0.1.0"
