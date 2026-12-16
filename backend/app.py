"""BiliHub 统一 FastAPI 入口。

启动顺序很重要：core.config.configure() 必须在任何业务模块导入前执行，
否则各模块的 import-time 默认路径会指向错误的数据目录。
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

from core import config as hub_config

settings = hub_config.configure(
    data_dir=Path(os.environ["BILIHUB_DATA_DIR"]) if os.environ.get("BILIHUB_DATA_DIR") else None,
    static_dir=Path(os.environ["BILIHUB_STATIC_DIR"]) if os.environ.get("BILIHUB_STATIC_DIR") else None,
)

import legacy_migration  # noqa: E402
import server as archive_server  # noqa: E402
from app_logging import configure_logging, log_event, shutdown_logging  # noqa: E402
from hot_server import config as hot_config  # noqa: E402
from hot_server import images, store  # noqa: E402
from hot_server.logs import log_manager  # noqa: E402

from core import tasks as unified_tasks  # noqa: E402
from core.security import security_middleware  # noqa: E402
from core.static import static_response  # noqa: E402
from routers import archive, download, hot, system  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from starlette.requests import Request  # noqa: E402

_lock = archive_server.SingleInstanceLock(name="bilihub", lock_dir=settings.data_dir)


@asynccontextmanager
async def lifespan(_: FastAPI):
    configure_logging(log_dir=settings.log_dir)
    if not _lock.acquire():
        log_event("startup.lock", "已有 BiliHub 实例在运行", level="warning")
    legacy_migration.migrate_legacy_database(settings.db_file, settings.database_dir, retire=True)

    # 恢复归档的三类待处理任务（服务对象方法均为无参）。
    for service in (
        archive_server.video_parse_service,
        archive_server.space_archive_service,
        archive_server.archive_delete_service,
    ):
        if service is not None:
            service.start_pending_tasks()

    hot_config.ensure_dirs()
    await log_manager.start()
    images.rebuild()
    store.startup()
    if hot_config.PRELOAD and (not store.cache["videos"] or store.is_stale()):
        store.schedule()
    log_event("startup.ready", f"BiliHub 已启动，数据目录 {settings.data_dir}")
    try:
        yield
    finally:
        await store.stop()
        await log_manager.stop()
        for task in list(unified_tasks.queue._tasks.values()):
            process = task.process
            if process is not None and process.poll() is None:
                process.terminate()
        shutdown_logging()
        _lock.release()


app = FastAPI(title="BiliHub · B站工具箱", version="1.0.0", lifespan=lifespan)
app.middleware("http")(security_middleware)


@app.middleware("http")
async def no_store(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


# API / WS 必须先于静态兜底注册。
app.include_router(system.router)
app.include_router(archive.router)
app.include_router(hot.router)
app.include_router(download.router)


@app.get("/{path:path}", include_in_schema=False)
async def spa(path: str, request: Request):
    return await static_response(request, settings.static_dir, path)
