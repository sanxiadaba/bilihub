"""下载子进程：JSON 行 IPC，支持协作停止与强杀兜底。

协议（stdin）：
  第一行：JSON 对象 {"options": {...}, "cookie_header": "..."}
  之后每行："STOP" 请求停止
协议（stdout，每行 JSON）：
  {"event": "progress"|"file"|"done"|"cancelled"|"error", ...}
退出码：0 成功 / 2 取消 / 1 失败
"""

from __future__ import annotations

import json
import os
import sys
import threading
import traceback
import time
from pathlib import Path

from bilibili_video_downloader import BilibiliVideoDownloader, DownloadOptions
from bilibili_video_downloader.cookies import AnonymousCookieProvider, StringCookieProvider
from bilibili_video_downloader.errors import DownloaderError

_OPTION_FIELDS = set(DownloadOptions.__dataclass_fields__)
_stop = threading.Event()


class DownloadCancelled(Exception):
    pass


def emit(event: str, **fields):
    print(json.dumps({"event": event, **fields}, ensure_ascii=False), flush=True)


def watch_stdin():
    try:
        for line in sys.stdin:
            if line.strip() == "STOP":
                _stop.set()
                return
    except Exception:  # noqa: BLE001 - watcher must never kill the worker
        pass


def make_progress_hook():
    def hook(info):
        if _stop.is_set():
            raise DownloadCancelled("用户请求停止下载")
        status = info.get("status", "")
        if status == "finished":
            emit("file", path=info.get("filename", ""))
        elif status == "downloading":
            emit(
                "progress",
                percent=(info.get("_percent_str") or "").strip(),
                speed=(info.get("_speed_str") or "").strip(),
                eta=(info.get("_eta_str") or "").strip(),
            )

    return hook


def partial_files(*roots: str) -> list[str]:
    """在真实下载根目录下按时间窗定位半文件；只上报、不静默删除。"""
    found: list[str] = []
    cutoff = time.time() - 24 * 3600
    for raw in roots:
        parent = Path(raw)
        if not parent.is_absolute() or not parent.is_dir():
            continue
        try:
            for path in Path(parent).rglob("*"):
                if path.suffix.lower() not in {".part", ".ytdl"} or not path.is_file():
                    continue
                try:
                    if path.stat().st_mtime >= cutoff:
                        found.append(str(path))
                except OSError:
                    continue
        except OSError:
            continue
    return found


def report_partials(options):
    roots = []
    data_dir = os.environ.get("BILIHUB_DATA_DIR", "")
    if data_dir:
        roots.append(str(Path(data_dir) / "downloads"))
    return partial_files(*roots)


def main() -> int:
    try:
        first = sys.stdin.readline()
        if not first.strip():
            emit("error", message="worker 未收到任务参数")
            return 1
        payload = json.loads(first)
        raw_options = dict(payload.get("options") or {})
        options = DownloadOptions(**{k: v for k, v in raw_options.items() if k in _OPTION_FIELDS})
        options.validate()
        cookie_header = str(payload.get("cookie_header") or "")
        provider = StringCookieProvider(cookie_header) if cookie_header.strip() else AnonymousCookieProvider()
        threading.Thread(target=watch_stdin, daemon=True).start()

        downloader = BilibiliVideoDownloader(
            options,
            cookie_provider=provider,
            ydl_opts={
                "proxy": "",  # B 站流量永远直连；禁止环境代理注入。
                "logtostderr": True,
                "progress_hooks": [make_progress_hook()],
            },
        )
        try:
            result = downloader.download()
        except DownloadCancelled:
            emit("cancelled", partial_files=report_partials(options))
            return 2
        emit(
            "done",
            files=[str(p) for p in result.files],
            downloaded_entries=result.downloaded_entries,
        )
        return 0
    except DownloaderError as exc:
        emit("error", message=str(exc))
        return 1
    except Exception as exc:  # noqa: BLE001
        emit("error", message=f"{type(exc).__name__}: {exc}", trace=traceback.format_exc(limit=3))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
