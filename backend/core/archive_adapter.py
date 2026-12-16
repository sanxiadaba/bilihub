"""把归档工具的 handle_* 业务方法接到 FastAPI 上，不改动其源码。

归档的 server.py 是 ~1874 行的成熟实现，含全部数据安全保护。这里用一个适配器
提供 BaseHTTPRequestHandler 风格的最小接口（headers/path/rfile/send_json/...），
直接调用原 handle_* 方法；HTTP 传输、安全与静态资源交给统一 FastAPI 应用。
"""

from __future__ import annotations

import gzip
import io
import json
from typing import Any
from urllib.parse import urlparse

from starlette.requests import Request

import app_logging
import server as archive_server
from errors import BadRequestError, RequestTooLargeError
from http_utils import parse_content_length, parse_json_object_body, MAX_JSON_BODY_BYTES


class _Headers(dict):
    def __init__(self, source):
        super().__init__()
        for key, value in source.items():
            self[key.lower()] = value

    def get(self, key, default=None):
        return super().get(str(key).lower(), default)


class ArchiveHandlerAdapter(archive_server.CommentDanmakuServer):
    """每次请求实例化一次；结果通过 ``payload`` / ``status`` 读取。

    继承原 handler 以复用其路径解析、导出编排等辅助方法；HTTP I/O 全部覆盖。
    """

    def __init__(self, request: Request, raw_body: bytes, *, json_body: dict | None = None):
        self.path = request.url.path + (f"?{request.url.query}" if request.url.query else "")
        self.method = request.method
        self.command = request.method
        self.client_address = (request.client.host if request.client else "127.0.0.1", 0)
        headers = _Headers(request.headers)
        headers["content-length"] = str(len(raw_body))
        self.headers = headers
        self.rfile = io.BytesIO(raw_body)
        self.close_connection = False
        self.request_id = app_logging.new_request_id()
        self.response_status = 200
        self._json_body_override = json_body
        self.payload: Any = None
        self.status = 200

        settings = None
        try:
            from core.config import current

            settings = current()
        except RuntimeError:
            pass
        self.db_path = archive_server.DEFAULT_DB
        self.static_dir = archive_server.DEFAULT_STATIC
        self.log_dir = archive_server.DEFAULT_LOG_DIR
        self.database_dir = archive_server.DEFAULT_DATABASE_DIR
        if settings is not None:
            self.db_path = settings.db_file
            self.static_dir = settings.static_dir
            self.log_dir = settings.log_dir
            self.database_dir = settings.database_dir

    # --- BaseHTTPRequestHandler 风格的最小 I/O 接口 ---
    def send_json(self, payload, status=200):
        self.payload = payload
        self.status = status
        self.response_status = status

    def send_response(self, code, message=None):
        self.response_status = code

    def send_header(self, key, value):
        return None

    def end_headers(self):
        return None

    def send_error(self, code, message=None, explain=None):
        self.payload = {"error": message or f"HTTP {code}"}
        self.status = code
        self.response_status = code

    def start_request_log(self, method):
        return None

    def finish_request_log(self, path):
        return None

    def log_unhandled_exception(self, exc, path):
        app_logging.log_exception("api.archive.unhandled", str(exc), path=path)

    def read_json_body(self):
        if self._json_body_override is not None:
            return dict(self._json_body_override)
        length = parse_content_length(self.headers.get("Content-Length"))
        if length <= 0:
            return {}
        if length > MAX_JSON_BODY_BYTES:
            raise RequestTooLargeError(f"请求体过大，JSON 上限为 {MAX_JSON_BODY_BYTES} 字节")
        raw = self.read_exact_body(length)
        return parse_json_object_body(raw)

    def read_exact_body(self, length):
        raw = self.rfile.read(length)
        if len(raw) != length:
            self.close_connection = True
            raise BadRequestError("请求体不完整")
        return raw


# 路径 -> (HTTP 方法, handler 方法名, 是否需要 body, 是否传 parsed)
ROUTES: dict[str, tuple[str, str, bool, bool]] = {
    "GET:/api/databases": ("GET", "handle_databases_api", False, False),
    "GET:/api/videos": ("GET", "handle_videos_api", False, False),
    "GET:/api/comments": ("GET", "handle_comments_api", False, True),
    "GET:/api/danmaku": ("GET", "handle_danmaku_api", False, True),
    "GET:/api/progress": ("GET", "handle_progress_api", False, False),
    "GET:/api/health": ("GET", "handle_health_api", False, False),
    "GET:/api/cookie/status": ("GET", "handle_cookie_status_api", False, False),
    "POST:/api/videos/parse": ("POST", "handle_parse_video_api", True, False),
    "POST:/api/space/archive": ("POST", "handle_space_archive_api", True, False),
    "POST:/api/space/tasks/control": ("POST", "handle_space_task_control_api", True, False),
    "POST:/api/danmaku/refresh": ("POST", "handle_danmaku_refresh_api", False, True),
    "POST:/api/refresh": ("POST", "handle_refresh_api", False, True),
    "POST:/api/tasks/stop": ("POST", "handle_task_stop_api", True, False),
    "POST:/api/cookie/save": ("POST", "handle_cookie_save_api", True, False),
    "POST:/api/cookie/clear": ("POST", "handle_cookie_clear_api", True, False),
    "POST:/api/auth/qrcode": ("POST", "handle_auth_qrcode_api", False, False),
    "POST:/api/auth/qrcode/poll": ("POST", "handle_auth_qrcode_poll_api", True, False),
    "POST:/api/databases/import": ("POST", "handle_database_import_api", True, False),
    "POST:/api/databases/import-file": ("POST", "handle_database_import_file_api", False, False),
    "POST:/api/database/export": ("POST", "handle_database_export_api", True, False),
    "POST:/api/system/open-path": ("POST", "handle_open_path_api", True, False),
    "POST:/api/archive/delete": ("POST", "handle_archive_delete_api", True, False),
}


async def dispatch(request: Request, legacy_path: str) -> tuple[Any, int]:
    """调用归档原 handler，返回 (payload, status)。"""
    key = f"{request.method}:{legacy_path}"
    entry = ROUTES.get(key)
    if entry is None:
        return {"error": f"未知 API：{legacy_path}"}, 404
    _method, handler_name, needs_body, passes_parsed = entry
    raw = await request.body()
    json_body = None
    if needs_body and "json" in request.headers.get("content-type", "").lower():
        try:
            json_body = json.loads(raw) if raw else {}
        except (ValueError, UnicodeDecodeError):
            json_body = {}
        if not isinstance(json_body, dict):
            json_body = {}

    handler = ArchiveHandlerAdapter(request, raw, json_body=json_body)
    parsed = urlparse(f"{legacy_path}?{request.url.query}" if request.url.query else legacy_path)
    try:
        method = getattr(archive_server.CommentDanmakuServer, handler_name)
        if passes_parsed:
            method(handler, parsed)
        else:
            method(handler)
    except BadRequestError as exc:
        return {"error": str(exc)}, 400
    except RequestTooLargeError as exc:
        return {"error": str(exc)}, 413
    except Exception as exc:  # noqa: BLE001 - preserve the original 500 contract
        app_logging.log_exception("api.archive.unhandled", str(exc), path=legacy_path)
        return {"error": f"服务器内部错误：{exc}"}, 500
    if handler.payload is None:
        # 原 handler 没写响应（极端分支）：按原服务的未知错误语义兜底。
        return {"error": "服务器内部错误：未生成响应"}, 500
    return handler.payload, handler.status
