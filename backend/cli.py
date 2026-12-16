"""统一命令行：bilihub archive|hot|download。

归档与下载保留各自原有 CLI 参数；热门提供 refresh/status。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from core import config as hub_config

hub_config.configure(
    data_dir=Path(os.environ["BILIHUB_DATA_DIR"]) if os.environ.get("BILIHUB_DATA_DIR") else None,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="bilihub", description="BiliHub · B站工具箱")
    sub = parser.add_subparsers(dest="module", required=True)
    sub.add_parser("archive", help="评论/弹幕归档（透传 app_cli.py 参数）")
    sub.add_parser("hot", help="热门榜（refresh / status）")
    sub.add_parser("download", help="视频下载（透传 bili-dl 参数）")
    return parser


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        build_parser().print_help()
        return 0
    module, rest = argv[0], argv[1:]
    if module == "archive":
        import app_cli

        return int(app_cli.main(rest) or 0)
    if module == "download":
        from bilibili_video_downloader import cli as dl_cli

        return int(dl_cli.main(rest) or 0)
    if module == "hot":
        import asyncio

        from hot_server import store

        if not rest or rest[0] == "status":
            snapshot = store.status()
            print(json.dumps(snapshot, ensure_ascii=False, indent=2))
            return 0
        if rest[0] == "refresh":
            # CLI 没有运行中的事件循环；直接 await 刷新协程。
            asyncio.run(store.refresh())
            print("已请求热门数据刷新")
            return 0
        print(f"未知的热门命令：{rest[0]}", file=sys.stderr)
        return 2
    print(f"未知模块：{module}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
