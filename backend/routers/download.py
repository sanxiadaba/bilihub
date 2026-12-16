"""下载模块：统一队列中的后台下载任务。"""

from __future__ import annotations

import json
from pathlib import Path

from bilibili_video_downloader.utils import is_allowed_bilibili_url
from core import tasks as unified_tasks
from core.cookies import managed_store
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/download")


class DownloadRequest(BaseModel):
    url: str
    quality: str = "best"
    parts: str | None = None
    all_parts: bool = False
    subtitles: bool = True
    cover: bool = True
    metadata: bool = True
    output: str | None = None
    cookie_header: str | None = None
    anonymous: bool = False
    dry_run: bool = False


def _default_output() -> str:
    from core.config import current

    return str(current().downloads_dir / "%(uploader)s/%(title)s [%(id)s]/P%(playlist_index)02d-%(title)s.%(ext)s")


@router.post("")
async def submit_download(req: DownloadRequest):
    url = req.url.strip()
    if not is_allowed_bilibili_url(url):
        raise HTTPException(status_code=400, detail="只支持 bilibili.com / bilibili.cn / b23.tv 的链接")
    if req.output:
        candidate = Path(req.output)
        if candidate.is_absolute() or ".." in candidate.parts:
            raise HTTPException(status_code=400, detail="输出模板必须是 downloads 目录内的相对路径")
    options = {
        "url": url,
        "quality": req.quality,
        "parts": req.parts,
        "all_parts": req.all_parts,
        "subtitles": req.subtitles,
        "cover": req.cover,
        "metadata": req.metadata,
        "dry_run": req.dry_run,
        "output": req.output or _default_output(),
        "extra": {"proxy": ""},
    }
    if not req.parts and not req.all_parts:
        raise HTTPException(status_code=400, detail="多 P 视频必须指定 parts 或 all_parts；单 P 请显式传 all_parts=true")
    cookie_header = ""
    if req.cookie_header is None and not req.anonymous:
        try:
            cookie_header = managed_store().load() or ""
        except OSError:
            cookie_header = ""
    task = unified_tasks.queue.submit_download(options, cookie_header)
    return {"ok": True, "task_id": task.id}


@router.get("")
async def list_downloads():
    return unified_tasks.queue.snapshot()


@router.get("/{task_id}")
async def get_download(task_id: str):
    task = unified_tasks.queue.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    return task


@router.post("/{task_id}/control")
async def control_download(task_id: str, payload: dict):
    action = str(payload.get("action", ""))
    result = unified_tasks.queue.control(task_id, action)
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error", "操作失败"))
    return result
