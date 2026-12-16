"""下载核心：封装 yt-dlp，不自己维护 B 站接口。"""

from __future__ import annotations

import os
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Optional

from .cookies import BridgeCookieProvider, CookieProvider
from .errors import ConfigurationError, DependencyMissingError, DownloadFailedError
from .models import DownloadResult
from .options import DownloadOptions


class BilibiliVideoDownloader:
    """可复用的下载器。传入 options 和可选 cookie_provider 即可。

    cookie_provider 传 None 或不传都使用默认的 BridgeCookieProvider；
    想显式匿名请传 AnonymousCookieProvider()。
    """

    def __init__(
        self,
        options: Optional[DownloadOptions] = None,
        cookie_provider: Optional[CookieProvider] = None,
        ydl_opts: Optional[dict[str, Any]] = None,
    ):
        self.options = options or DownloadOptions()
        self.cookie_provider: CookieProvider = (
            BridgeCookieProvider() if cookie_provider is None else cookie_provider
        )
        self._extra_ydl_opts = dict(ydl_opts or {})
        self._cookie_header_cache: Optional[str] = None
        self._cookie_header_loaded = False

    def _cookie_header(self) -> str:
        if not self._cookie_header_loaded:
            self._cookie_header_cache = self.cookie_provider.get_cookie_header()
            self._cookie_header_loaded = True
        return self._cookie_header_cache or ""

    def _import_yt_dlp(self):
        try:
            import yt_dlp
        except ImportError as exc:  # pragma: no cover - 依赖缺失分支
            raise DependencyMissingError("缺少 yt-dlp，请先执行 pip install yt-dlp") from exc
        return yt_dlp

    @staticmethod
    def _yt_errors(yt_dlp: Any) -> tuple[type[Exception], ...]:
        utils = getattr(yt_dlp, "utils", None)
        names = ("DownloadError", "ExtractorError", "UnsupportedURL")
        found = tuple(getattr(utils, name) for name in names if utils and getattr(utils, name, None))
        return found  # type: ignore[return-value]

    def _build_ydl_opts(self) -> dict[str, Any]:
        options = self.options
        opts: dict[str, Any] = {
            "outtmpl": options.output_template,
            "format": options.format_selector,
            "merge_output_format": options.merge_output_format,
            "retries": options.retries,
            "fragment_retries": options.fragment_retries,
            "concurrent_fragments": options.concurrent_fragments,
            "concurrent_downloads": options.concurrent_downloads,
            "continuedl": options.continue_download,
            "overwrites": options.overwrite,
            "ignoreerrors": options.ignore_errors,
            "quiet": options.quiet,
            "no_warnings": options.quiet,
            # Never let environment proxy variables leak into Bilibili traffic.
            "proxy": "",
        }
        if options.parts:
            opts["playlist_items"] = options.parts
        if options.subtitles:
            opts["writesubtitles"] = True
            opts["subtitleslangs"] = [
                lang.strip() for lang in options.subtitle_langs.split(",") if lang.strip()
            ]
            opts["subtitlesformat"] = options.subtitles_format
        if options.automatic_subtitles:
            opts["writeautomaticsub"] = True
        if options.cover:
            opts["writethumbnail"] = True
        if options.metadata:
            opts["writeinfojson"] = True
        if options.ffmpeg_path:
            opts["ffmpeg_location"] = options.ffmpeg_path
        if options.socket_timeout is not None:
            opts["socket_timeout"] = options.socket_timeout
        if options.rate_limit:
            opts["ratelimit"] = options.rate_limit
        opts.update(self._extra_ydl_opts)
        opts.update(options.extra)
        # B 站流量永远直连；不允许 extra / 调用方覆盖。
        opts["proxy"] = ""
        return opts

    @contextmanager
    def _cookie_opts(self) -> Iterator[dict[str, Any]]:
        """Write cookies to a temporary Netscape file for domain-scoped loading.

        This is yt-dlp's recommended path: no deprecation warning, and cookies
        are scoped to .bilibili.com in the jar rather than sent as a raw header
        to every host.
        """
        header = self._cookie_header()
        if not header:
            yield {}
            return
        fd, path = tempfile.mkstemp(prefix="bili-dl-cookies-", suffix=".txt")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write("# Netscape HTTP Cookie File\n")
                for part in header.split(";"):
                    if "=" not in part:
                        continue
                    name, value = part.split("=", 1)
                    name, value = name.strip(), value.strip()
                    if name and value:
                        handle.write(f".bilibili.com\tTRUE\t/\tFALSE\t0\t{name}\t{value}\n")
            yield {"cookiefile": path}
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass

    def extract_info(self) -> dict[str, Any]:
        """只解析信息，不下载。多 P 未指定范围时也允许解析。"""
        self.options.validate()
        yt_dlp = self._import_yt_dlp()
        opts = self._build_ydl_opts()
        opts["skip_download"] = True
        with self._cookie_opts() as cookie_opts:
            opts.update(cookie_opts)
            try:
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info = ydl.extract_info(self.options.url, download=False)
            except self._yt_errors(yt_dlp) as exc:
                raise DownloadFailedError(f"yt-dlp failed: {exc}") from exc
        if not isinstance(info, dict):
            raise DownloadFailedError("yt-dlp 没有返回视频信息")
        return info

    def download(self) -> DownloadResult:
        self.options.validate()
        yt_dlp = self._import_yt_dlp()
        opts = self._build_ydl_opts()

        with self._cookie_opts() as cookie_opts:
            opts.update(cookie_opts)
            probe_opts = dict(opts)
            probe_opts["skip_download"] = True
            probe_opts["writesubtitles"] = False
            probe_opts["writeautomaticsub"] = False
            probe_opts["writethumbnail"] = False
            probe_opts["writeinfojson"] = False
            try:
                with yt_dlp.YoutubeDL(probe_opts) as ydl:
                    info = ydl.extract_info(self.options.url, download=False)
                if not isinstance(info, dict):
                    raise DownloadFailedError("yt-dlp 没有返回视频信息")
                # Materialize once: entries may be a one-shot generator.
                entries = self._entries(info)
                if self._needs_explicit_parts(entries):
                    raise ConfigurationError(
                        "这是分 P 视频：请显式指定 --parts 1,3 或 --all-parts，不会默认全部下载"
                    )
            except self._yt_errors(yt_dlp) as exc:
                raise DownloadFailedError(f"yt-dlp failed: {exc}") from exc

            finished: list[str] = []

            def progress_hook(done: dict[str, Any]) -> None:
                if isinstance(done, dict) and done.get("status") == "finished":
                    filename = done.get("filename")
                    if isinstance(filename, str):
                        finished.append(filename)

            do_opts = dict(opts)
            do_opts["skip_download"] = self.options.dry_run
            if self.options.dry_run:
                do_opts["writesubtitles"] = False
                do_opts["writeautomaticsub"] = False
                do_opts["writethumbnail"] = False
                do_opts["writeinfojson"] = False
            # 合并注入的 hooks（worker 的停止检查/IPC）与内部文件收集 hook，
            # 不能覆盖：否则协作停止与进度上报静默失效。
            injected_hooks = list(opts.get("progress_hooks") or [])
            do_opts["progress_hooks"] = [*injected_hooks, progress_hook]
            try:
                with yt_dlp.YoutubeDL(do_opts) as ydl:
                    ydl.download([self.options.url])
                    files = [] if self.options.dry_run else self._collect_files(ydl, entries, finished)
            except self._yt_errors(yt_dlp) as exc:
                raise DownloadFailedError(f"yt-dlp failed: {exc}") from exc

        result = DownloadResult(url=self.options.url, files=files)
        result.downloaded_entries = len(entries) if not self.options.dry_run else 0
        return result

    def _needs_explicit_parts(self, entries: list[Any]) -> bool:
        if self.options.parts or self.options.all_parts:
            return False
        return len(entries) > 1

    @staticmethod
    def _entries(info: dict[str, Any]) -> list[Any]:
        entries = info.get("entries")
        if entries is None:
            return [info] if info else []
        try:
            return list(entries)
        except TypeError:
            return []

    def _collect_files(self, ydl: Any, entries: list[Any], finished: list[str]) -> list[Path]:
        files: list[Path] = []
        seen: set[str] = set()

        def add(path: Path) -> None:
            key = str(path)
            if key in seen:
                return
            seen.add(key)
            files.append(path)

        for item in finished:
            path = Path(item)
            if path.exists():
                add(path)

        subtitle_exts = {"vtt", "srt", "ass", "json3"}
        configured = self.options.subtitles_format.lower().lstrip(".")
        if configured:
            subtitle_exts.add(configured)

        for entry in entries:
            if not isinstance(entry, dict):
                continue
            try:
                base = Path(ydl.prepare_filename(entry))
            except Exception:
                continue
            if base.exists():
                add(base)
            if self.options.cover:
                cover = base.with_suffix(".jpg")
                if cover.exists():
                    add(cover)
            if self.options.metadata:
                meta = base.with_suffix(".info.json")
                if meta.exists():
                    add(meta)
            if self.options.subtitles or self.options.automatic_subtitles:
                stem = base.with_suffix("")
                for subtitle in base.parent.glob(stem.name + ".*"):
                    if subtitle.is_file() and subtitle.suffix.lower().lstrip(".") in subtitle_exts:
                        add(subtitle)
        return files
