"""共享路由：认证、Cookie、进度、健康。"""

from __future__ import annotations

import json

from core.archive_adapter import dispatch
from core.static import json_response
from fastapi import APIRouter
from starlette.requests import Request

router = APIRouter()


async def _legacy(request: Request, legacy_path: str):
    payload, status = await dispatch(request, legacy_path)
    return json_response(payload, status, request.headers.get("accept-encoding", ""))


@router.api_route("/api/auth/{subpath:path}", methods=["GET", "POST"])
async def auth(subpath: str, request: Request):
    return await _legacy(request, "/api/auth/" + subpath)


@router.api_route("/api/cookie/{subpath:path}", methods=["GET", "POST"])
async def cookie(subpath: str, request: Request):
    return await _legacy(request, "/api/cookie/" + subpath)


@router.get("/api/progress")
async def progress(request: Request):
    return await _legacy(request, "/api/progress")


@router.get("/api/health")
async def health(request: Request):
    return await _legacy(request, "/api/health")
