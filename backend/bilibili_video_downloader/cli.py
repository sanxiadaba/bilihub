"""命令行入口：bili-dl。"""

from __future__ import annotations

import argparse
import json
import shlex
import sys
from typing import Any, Optional, Sequence

from .cookies import (
    AnonymousCookieProvider,
    BridgeCookieProvider,
    CookieProvider,
    FileCookieProvider,
    StringCookieProvider,
)
from .downloader import BilibiliVideoDownloader
from .errors import DownloaderError
from .options import DEFAULT_OUTPUT_TEMPLATE, DownloadOptions


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bili-dl",
        description="下载 B 站视频：视频、字幕、分 P、封面、元数据，参数全部显式。",
    )
    parser.add_argument("url", help="B 站视频链接或 BV 号")
    parser.add_argument(
        "--quality", default="best",
        help="best / 1080 / 720 / 480 / audio，任意数字高度，或 yt-dlp format 串（默认 best）",
    )
    parser.add_argument(
        "--format", dest="format_", metavar="FORMAT",
        help="直接传 yt-dlp format 串，覆盖 --quality",
    )
    parser.add_argument("--parts", help="指定分 P，如 1,3 或 1-4；多 P 视频必须指定本参数或 --all-parts")
    parser.add_argument("--all-parts", action="store_true", help="下载全部分 P")
    parser.add_argument(
        "--output", default=DEFAULT_OUTPUT_TEMPLATE,
        help="输出模板，见 README；这是本机路径模板，可写任意你有权限的位置",
    )

    cookie_group = parser.add_mutually_exclusive_group()
    cookie_group.add_argument("--cookie", help="直接给 Cookie header 字符串")
    cookie_group.add_argument("--cookie-file", help="从 Netscape 导出文件或 header 文本读 Cookie")
    cookie_group.add_argument("--no-cookie", action="store_true", help="显式匿名，不取 Cookie")
    parser.add_argument("--cookie-command", default=None, help="bridge 命令（默认自动找 dshedge / node CLI）")
    parser.add_argument("--cookie-url", default="https://www.bilibili.com", help="bridge 取 Cookie 用的 URL")
    parser.add_argument(
        "--cookie-profile", choices=("live", "automation"), default="live",
        help="从 bridge 的哪个 Edge 配置取 Cookie（默认 live，即日常浏览器）",
    )

    parser.add_argument("--subtitles", dest="subtitles", action="store_true", default=True, help="下载字幕（默认开）")
    parser.add_argument("--no-subtitles", dest="subtitles", action="store_false", help="不下载字幕")
    parser.add_argument("--subtitle-langs", default="zh-Hans,zh-Hant,zh-CN,en-US,-danmaku", help="字幕语言，逗号分隔；要全部语言传 all,-danmaku（默认常用中文/英文，排除弹幕轨）")
    parser.add_argument("--no-auto-subtitles", action="store_true", help="不下载自动生成字幕")
    parser.add_argument("--subtitles-format", "--subtitle-format", dest="subtitles_format", default="vtt", help="字幕格式（默认 vtt）")
    parser.add_argument("--cover", dest="cover", action="store_true", default=True, help="下载封面（默认开）")
    parser.add_argument("--no-cover", dest="cover", action="store_false", help="不下载封面")
    parser.add_argument("--metadata", dest="metadata", action="store_true", default=True, help="写 info.json（默认开）")
    parser.add_argument("--no-metadata", dest="metadata", action="store_false", help="不写 info.json")

    parser.add_argument("--merge-format", default="mp4", help="合并格式（默认 mp4）")
    parser.add_argument("--ffmpeg-path", help="ffmpeg 所在路径")
    parser.add_argument("--retries", type=int, default=3, help="网络重试次数（默认 3）")
    parser.add_argument("--fragment-retries", type=int, default=3, help="分片重试次数（默认 3）")
    parser.add_argument("--concurrent-fragments", type=int, default=4, help="并发分片数（默认 4）")
    parser.add_argument("--concurrent-downloads", type=int, default=1, help="多条目并发数（默认 1）")
    parser.add_argument("--socket-timeout", type=int, default=None, help="socket 超时秒数（默认交给 yt-dlp）")
    parser.add_argument("--no-continue", dest="continue_download", action="store_false", default=True, help="禁用断点续传")
    parser.add_argument("--limit-rate", default=None, help="限速，如 2M（默认不限）")
    parser.add_argument("--overwrite", action="store_true", help="覆盖已存在文件")
    parser.add_argument("--ignore-errors", action="store_true", help="忽略单个条目的错误继续下")
    parser.add_argument("--dry-run", action="store_true", help="只解析不下载，且零文件写入")
    parser.add_argument("--quiet", action="store_true", help="减少 yt-dlp 输出")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出结果，方便其它工具调用")
    return parser


def resolve_provider(args: argparse.Namespace) -> CookieProvider:
    if args.no_cookie:
        return AnonymousCookieProvider()
    if args.cookie is not None:
        return StringCookieProvider(args.cookie)
    if args.cookie_file is not None:
        return FileCookieProvider(args.cookie_file)
    command = shlex.split(args.cookie_command) if args.cookie_command else None
    return BridgeCookieProvider(
        command=command,
        url=args.cookie_url,
        live=args.cookie_profile == "live",
    )


def build_options(args: argparse.Namespace) -> DownloadOptions:
    return DownloadOptions(
        url=args.url,
        quality=args.quality,
        format=args.format_,
        parts=args.parts,
        all_parts=args.all_parts,
        output=args.output,
        subtitles=args.subtitles,
        subtitle_langs=args.subtitle_langs,
        automatic_subtitles=not args.no_auto_subtitles,
        subtitles_format=args.subtitles_format,
        cover=args.cover,
        metadata=args.metadata,
        merge_output_format=args.merge_format,
        ffmpeg_path=args.ffmpeg_path,
        retries=args.retries,
        fragment_retries=args.fragment_retries,
        concurrent_fragments=args.concurrent_fragments,
        concurrent_downloads=args.concurrent_downloads,
        socket_timeout=args.socket_timeout,
        continue_download=args.continue_download,
        rate_limit=args.limit_rate,
        overwrite=args.overwrite,
        ignore_errors=args.ignore_errors,
        dry_run=args.dry_run,
        quiet=args.quiet or args.json,
    )


def extra_ydl_opts(args: argparse.Namespace) -> dict[str, Any]:
    if args.json:
        return {"logtostderr": True}
    return {}


def main(argv: Optional[Sequence[str]] = None) -> int:
    try:
        args = build_parser().parse_args(argv)
        downloader = BilibiliVideoDownloader(
            build_options(args),
            cookie_provider=resolve_provider(args),
            ydl_opts=extra_ydl_opts(args),
        )
        result = downloader.download()
    except DownloaderError as exc:
        message = str(exc)
    except Exception as exc:  # noqa: BLE001 - CLI must never dump a traceback at users
        message = f"{type(exc).__name__}: {exc}"
    else:
        message = ""

    if message:
        if 'args' in locals() and args.json:
            print(json.dumps({"ok": False, "error": message}, ensure_ascii=False))
        else:
            print(f"错误：{message}", file=sys.stderr)
        return 1

    if args.json:
        payload = {"ok": True, **result.to_dict()}
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"完成：{result.downloaded_entries} 个条目，{len(result.files)} 个文件")
        for path in result.files:
            print(f"  {path}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
