"""统一配置：单一数据目录、路径注入、代理隔离。

必须在导入任何业务模块之前调用 :func:`configure`。归档模块用
``BILIBILI_TOOL_DATA_DIR``，热门模块用 ``BILIBILI_DATA_DIR``；这里把两者指向
同一个目录，并把所有 import 时固化的模块级路径改写为新目录，避免旧默认路径
把 cookie/队列/快照写回代码目录。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
ROOT = BACKEND.parent


class Settings:
    def __init__(self, data_dir: Path, static_dir: Path, port: int = 8001):
        self.data_dir = data_dir
        self.static_dir = static_dir
        self.port = port
        self.database_dir = data_dir / "databases"
        self.exports_dir = data_dir / "exports"
        self.downloads_dir = data_dir / "downloads"
        self.space_cache_dir = data_dir / "space_cache"
        self.images_dir = data_dir / "images"
        self.log_dir = data_dir / "logs"
        self.cookie_file = data_dir / "cookie.txt"
        self.snapshot_file = data_dir / "snapshot.json"
        self.db_file = data_dir / "comment_danmaku.db"
        self.port_file = data_dir / ".server-port"


_settings: Settings | None = None


def current() -> Settings:
    if _settings is None:
        raise RuntimeError("core.config.configure() 尚未调用")
    return _settings


def configure(data_dir: Path | None = None, static_dir: Path | None = None, port: int = 8001) -> Settings:
    global _settings
    data_dir = (data_dir or Path(os.environ.get("BILIHUB_DATA_DIR") or (ROOT / "data"))).expanduser().resolve()
    static_dir = (static_dir or (ROOT / "dist")).expanduser().resolve()
    settings = Settings(data_dir, static_dir, port)
    for path in (
        data_dir,
        settings.database_dir,
        settings.exports_dir,
        settings.downloads_dir,
        settings.space_cache_dir,
        settings.images_dir,
        settings.log_dir,
    ):
        path.mkdir(parents=True, exist_ok=True)

    # B 站流量永远直连：禁止把本机 Git 代理或环境变量代理注入任何 B 站请求。
    # 这里的 env 清理保护 aiohttp / yt-dlp / urllib 的默认行为；显式的 no-proxy
    # 客户端（core/http_client.py、downloader 的 proxy=""）是第二道保险。
    # 注意：不清除 HTTP_PROXY 本身，避免影响用户其它工具；由各客户端 trust_env=False 保证。

    # 在业务模块导入前发布数据目录环境变量。
    os.environ["BILIBILI_TOOL_DATA_DIR"] = str(data_dir)
    os.environ["BILIBILI_DATA_DIR"] = str(data_dir)

    if str(BACKEND) not in sys.path:
        sys.path.insert(0, str(BACKEND))

    import database_registry as db_registry
    import server as archive_server
    from bilibili_comment_danmaku import paths as archive_paths
    from hot_server import config as hot_config

    archive_paths.publish_data_dir(data_dir)

    # 修正 import 时固化的默认路径。
    archive_server.ROOT = ROOT
    archive_server.DEFAULT_DB = settings.db_file
    archive_server.DEFAULT_STATIC = static_dir
    archive_server.DEFAULT_COOKIE_FILE = settings.cookie_file
    archive_server.DEFAULT_LOG_DIR = settings.log_dir
    archive_server.DEFAULT_SPACE_CACHE_DIR = settings.space_cache_dir
    archive_server.CommentDanmakuServer.db_path = settings.db_file
    archive_server.CommentDanmakuServer.static_dir = static_dir
    archive_server.CommentDanmakuServer.log_dir = settings.log_dir
    archive_server.CommentDanmakuServer.database_dir = settings.database_dir

    db_registry.ROOT = ROOT
    db_registry.DEFAULT_DB = settings.db_file
    db_registry.DEFAULT_DATABASE_DIR = settings.database_dir
    db_registry.DEFAULT_EXPORT_DIR = settings.exports_dir

    hot_config.ROOT = ROOT
    hot_config.DATA_DIR = data_dir
    hot_config.SNAPSHOT_FILE = settings.snapshot_file
    hot_config.IMAGE_DIR = settings.images_dir
    hot_config.WEB_DIST = static_dir
    hot_config.ensure_dirs()

    # server.py 在 import 时以默认路径调用过一次；这里用最终路径重建服务。
    archive_server.configure_task_services(
        cookie_file=settings.cookie_file,
        space_cache_dir=settings.space_cache_dir,
        persist=True,
    )

    settings.port_file.write_text(str(port), encoding="utf-8")
    _settings = settings
    return settings
