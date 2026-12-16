"""等价静态层：SPA fallback、JSON 404、ETag/304、缓存与安全头、JSON gzip。

API/WS 路由必须在挂载此兜底之前注册。
"""

from __future__ import annotations

import gzip
import mimetypes
import re
from email.utils import formatdate
from pathlib import Path

from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response

HASHED_ASSET_PATTERN = re.compile(r"-[0-9A-Za-z_]{8,}\.(?:js|css|woff2?|png|svg|jpg|jpeg|webp)$")


def _cache_control(name: str) -> str:
    if name == "index.html":
        return "no-cache"
    if HASHED_ASSET_PATTERN.search(name):
        return "public, max-age=31536000, immutable"
    return "public, max-age=3600"


def _headers(name: str, stat) -> dict[str, str]:
    etag = f'"{stat.st_mtime_ns:x}-{stat.st_size:x}"'
    return {
        "ETag": etag,
        "Last-Modified": formatdate(stat.st_mtime, usegmt=True),
        "Cache-Control": _cache_control(name),
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "same-origin",
    }


async def static_response(request: Request, root: Path, path: str) -> Response:
    if path.startswith("api/"):
        # API 404 必须是 JSON；不能被 SPA fallback 伪装成 200 HTML。
        return JSONResponse({"error": "未知 API"}, status_code=404)
    root = root.resolve()
    if path in {"", "/"}:
        relative = "index.html"
    else:
        relative = path.lstrip("/")
    candidate = (root / relative).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        return JSONResponse({"error": "文件不存在"}, status_code=404)
    if not candidate.is_file():
        if "." not in Path(relative).name:
            candidate = root / "index.html"
            if not candidate.is_file():
                return JSONResponse({"error": "文件不存在"}, status_code=404)
        else:
            return JSONResponse({"error": "文件不存在"}, status_code=404)
    stat = candidate.stat()
    headers = _headers(candidate.name, stat)
    if request.headers.get("if-none-match") == headers["ETag"]:
        return Response(status_code=304, headers={"ETag": headers["ETag"]})
    media = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
    headers["Content-Type"] = media
    return FileResponse(candidate, headers=headers, media_type=media)


def json_response(payload, status: int = 200, accept_encoding: str = "") -> Response:
    """归档风格的 JSON 响应：no-store、可选 gzip（>=1024B）。"""
    body = __import__("json").dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "same-origin",
    }
    if "gzip" in accept_encoding.lower() and len(body) >= 1024:
        body = gzip.compress(body, compresslevel=5)
        headers["Content-Encoding"] = "gzip"
        headers["Vary"] = "Accept-Encoding"
    return Response(content=body, status_code=status, media_type="application/json; charset=utf-8", headers=headers)
