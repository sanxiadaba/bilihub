"""统一 mutating 请求防护：本地 Host + 本地 Origin + 浏览器防护头。

语义与归档工具原实现一致：
* 无 Origin：允许本地脚本/CLI 直接调用；
* 有 Origin：必须同时是本机来源且带 ``X-Bilibili-Tool-Request: 1``；
* 非本机 Host：一律 403 JSON。

WebSocket 握手无法由浏览器设置自定义头，显式豁免（仅 same-origin）。
"""

from __future__ import annotations

from starlette.requests import Request
from starlette.responses import JSONResponse

LOCAL_BROWSER_REQUEST_HEADER = "X-Bilibili-Tool-Request"
MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _is_local_host(host: str) -> bool:
    host = (host or "").strip().rstrip(".").lower()
    if host.startswith("["):  # [::1] 或 [::1]:port
        host = host[1:].split("]", 1)[0]
    else:
        host = host.split(":", 1)[0]
    return host in {"127.0.0.1", "localhost", "::1"}


def _is_local_origin(origin: str) -> bool:
    origin = (origin or "").strip()
    if origin in {"null", ""}:
        return False
    try:
        from urllib.parse import urlparse

        parsed = urlparse(origin)
    except ValueError:
        return False
    return parsed.scheme in {"http", "https"} and _is_local_host(parsed.hostname or "")


async def security_middleware(request: Request, call_next):
    if request.url.path.startswith("/api/") or request.url.path == "/api":
        if not _is_local_host(request.headers.get("host", "")):
            return JSONResponse({"error": "只接受本机 Host 的请求"}, status_code=403)
        origin = request.headers.get("origin", "")
        if request.method in MUTATING_METHODS and origin:
            if not _is_local_origin(origin) or request.headers.get(LOCAL_BROWSER_REQUEST_HEADER) != "1":
                return JSONResponse({"error": "浏览器状态变更请求必须来自本机页面"}, status_code=403)
    return await call_next(request)
