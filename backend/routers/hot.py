"""热门模块：保留原路径别名供 E2E 契约使用，同时提供命名空间路径。"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse

from core import tasks as unified_tasks
from hot_server import config as hot_config
from hot_server import images, store
from hot_server.logs import log_manager

router = APIRouter()


@router.get("/api/hot100")
@router.get("/api/hot/data")
async def get_hot100():
    if not store.cache["videos"]:
        raise HTTPException(status_code=503, detail="正在抓取，请稍候")
    if store.is_stale():
        store.schedule()
    return {
        "data": store.cache["videos"],
        "update_time": store.cache["update_time"],
        "is_partial": store.cache["is_partial"],
        "source": store.cache["source"],
        "is_stale": store.is_stale(),
        "is_updating": store.cache["is_updating"],
    }


@router.post("/api/hot/refresh", status_code=202)
async def refresh(request: Request):
    # store.schedule() 内部用 asyncio.create_task，必须在事件循环里调用。
    store.schedule()
    task = unified_tasks.register_hot_refresh()
    return {"ok": True, "task_id": task.id, "message": "已请求刷新"}


@router.get("/api/hot/status")
@router.get("/api/status")
async def status():
    return store.status()


@router.get("/api/hot/export")
@router.get("/api/export")
async def export_data():
    payload = {
        "videos": store.cache["videos"],
        "update_time": store.cache["update_time"],
        "is_partial": store.cache["is_partial"],
        "source": store.cache["source"],
    }
    import json

    return Response(
        content=json.dumps(payload, ensure_ascii=False, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="bilibili-hot100.json"'},
    )


@router.get("/img/{name}")
async def image(name: str):
    target = (hot_config.IMAGE_DIR / name).resolve()
    try:
        target.relative_to(hot_config.IMAGE_DIR.resolve())
    except ValueError:
        raise HTTPException(status_code=404, detail="not found")
    if not target.is_file():
        raise HTTPException(status_code=404, detail="not found")
    return FileResponse(target)


@router.get("/api/logs")
async def get_logs():
    return {"logs": list(log_manager.logs)}


@router.delete("/api/logs")
async def clear_logs():
    log_manager.clear()
    return {"ok": True}


@router.websocket("/api/logs/ws")
async def logs_ws(websocket: WebSocket):
    # WebSocket 不走 HTTP middleware；握手时显式校验本机来源。
    from core.security import _is_local_host, _is_local_origin

    origin = websocket.headers.get("origin", "")
    if not _is_local_host(websocket.headers.get("host", "")) or (
        origin and not _is_local_origin(origin)
    ):
        await websocket.close(code=1008)
        return
    await websocket.accept()
    log_manager.clients.add(websocket)
    try:
        for entry in list(log_manager.logs):
            await websocket.send_json({"type": "log", "data": entry})
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        log_manager.disconnect(websocket)
