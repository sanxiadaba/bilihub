"""下载参数。每个影响产出的能力都是显式参数。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from .errors import ConfigurationError
from .utils import is_allowed_bilibili_url, normalize_bilibili_url

DEFAULT_OUTPUT_TEMPLATE = "%(uploader)s/%(title)s [%(id)s]/P%(playlist_index)02d-%(title)s.%(ext)s"

# quality 名到 yt-dlp format 串的映射；未知值原样透传，方便直接写 yt-dlp 语法。
QUALITY_FORMATS = {
    "best": "bestvideo+bestaudio/best",
    "1080": "bv*[height<=1080]+ba/b[height<=1080]/bestvideo+bestaudio/best/best",
    "720": "bv*[height<=720]+ba/b[height<=720]/bestvideo+bestaudio/best/best",
    "480": "bv*[height<=480]+ba/b[height<=480]/bestvideo+bestaudio/best/best",
    "audio": "bestaudio/best",
}

_TEMPLATE_ALIASES = {
    "{uploader}": "%(uploader)s",
    # For multi-P entries yt-dlp's %(title)s is the part title; use
    # {playlist_title} for the overall video title.
    "{title}": "%(title)s",
    "{playlist_title}": "%(playlist_title)s",
    "{bvid}": "%(id)s",
    "{p:02}": "%(playlist_index)02d",
    "{p}": "%(playlist_index)02d",
    "{ptitle}": "%(title)s",
    "{playlist_index:02d}": "%(playlist_index)02d",
    "{ext}": "%(ext)s",
    "{id}": "%(id)s",
    "{playlist_index}": "%(playlist_index)02d",
}


@dataclass
class DownloadOptions:
    url: str = ""
    quality: str = "best"
    format: Optional[str] = None
    parts: Optional[str] = None
    all_parts: bool = False
    output: str = DEFAULT_OUTPUT_TEMPLATE
    subtitles: bool = True
    subtitle_langs: str = "zh-Hans,zh-Hant,zh-CN,en-US,-danmaku"
    automatic_subtitles: bool = True
    subtitles_format: str = "vtt"
    cover: bool = True
    metadata: bool = True
    merge_output_format: str = "mp4"
    ffmpeg_path: Optional[str] = None
    retries: int = 3
    fragment_retries: int = 3
    concurrent_fragments: int = 4
    concurrent_downloads: int = 1
    socket_timeout: Optional[int] = None
    continue_download: bool = True
    rate_limit: Optional[str] = None
    overwrite: bool = False
    ignore_errors: bool = False
    dry_run: bool = False
    quiet: bool = False
    extra: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.url = normalize_bilibili_url(self.url)

    def validate(self) -> None:
        if self.parts and self.all_parts:
            raise ConfigurationError("--parts 和 --all-parts 不能同时使用")
        if self.retries < 0 or self.fragment_retries < 0:
            raise ConfigurationError("重试次数不能为负数")
        if self.concurrent_fragments < 1 or self.concurrent_downloads < 1:
            raise ConfigurationError("并发数至少为 1")
        if not self.url.strip():
            raise ConfigurationError("URL 不能为空")
        if not is_allowed_bilibili_url(self.url):
            raise ConfigurationError("只支持 bilibili.com / bilibili.cn / b23.tv 的链接")

    @property
    def format_selector(self) -> str:
        if self.format:
            return self.format
        mapped = QUALITY_FORMATS.get(self.quality)
        if mapped:
            return mapped
        # Any numeric height works, e.g. 360 or 2160.
        if self.quality.isdigit():
            return f"bv*[height<={self.quality}]+ba/b[height<={self.quality}]/bestvideo+bestaudio/best/best"
        return self.quality

    @property
    def output_template(self) -> str:
        template = self.output
        for alias, field_name in _TEMPLATE_ALIASES.items():
            template = template.replace(alias, field_name)
        return template
