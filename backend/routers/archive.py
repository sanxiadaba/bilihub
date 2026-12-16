"""归档模块：/api/archive/* -> 原 server.py 的 /api/*。"""

from __future__ import annotations

from starlette.requests import Request

from core.archive_adapter import dispatch
from core.static import json_response
from fastapi import APIRouter

router = APIRouter(prefix="/api/archive")


@router.api_route("/{subpath:path}", methods=["GET", "POST"])
async def archive_endpoint(subpath: str, request: Request):
    if subpath in {"delete", "archive/delete"}:
        legacy = "/api/archive/delete"
    else:
        legacy = "/api/" + subpath
    payload, status = await dispatch(request, legacy)
    return json_response(payload, status, request.headers.get("accept-encoding", ""))
