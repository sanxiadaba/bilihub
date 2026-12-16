"""统一任务队列：归档三队列保持原样，下载/热门刷新接入同一进度面。

归档长任务继续使用 server.py 的 SpaceArchiveService / VideoParseTaskService /
ArchiveDeleteTaskService（各自可暂停/恢复/停止并落盘）。这里新增的
UnifiedTaskQueue 管理下载子进程与热门刷新，并把进度写入 progress_state，
使 /api/archive/progress 与统一 /api/progress 看到同一份快照。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import progress_state
from app_logging import log_event

_BACKEND = Path(__file__).resolve().parent.parent
_WORKER = _BACKEND / "workers" / "download_worker.py"
_STOP_GRACE_SECONDS = 10.0


@dataclass
class UnifiedTask:
    id: str
    kind: str
    status: str = "queued"  # queued | running | done | cancelled | error
    progress: dict = field(default_factory=dict)
    result: dict = field(default_factory=dict)
    error: str = ""
    process: Any = None
    thread: Any = None
    cancel_event: threading.Event = field(default_factory=threading.Event)
    started_at: float = 0.0


class UnifiedTaskQueue:
    def __init__(self):
        self._tasks: dict[str, UnifiedTask] = {}
        self._lock = threading.RLock()
        progress_state.set_queue_snapshot_provider(self.snapshot)

    def submit_download(self, options: dict, cookie_header: str = "") -> UnifiedTask:
        task = UnifiedTask(id=uuid.uuid4().hex[:12], kind="download")
        with self._lock:
            self._tasks[task.id] = task
        progress_state.start_progress("download", options.get("url", ""), "下载任务已排队")
        thread = threading.Thread(
            target=self._run_download,
            args=(task, options, cookie_header),
            name=f"bili-download-{task.id}",
            daemon=True,
        )
        task.thread = thread
        thread.start()
        return task

    def _run_download(self, task: UnifiedTask, options: dict, cookie_header: str):
        task.status = "running"
        task.started_at = time.time()
        payload = json.dumps({"options": options, "cookie_header": cookie_header}, ensure_ascii=False)
        # 每个任务独立临时目录：worker 被强杀时，其 Netscape Cookie 临时文件
        # 无法走 finally 清理，由父进程在任务结束时整体删除，避免明文 Cookie 残留。
        temp_dir = tempfile.TemporaryDirectory(prefix="bilihub-dl-")
        child_env = dict(os.environ)
        child_env["TMPDIR"] = temp_dir.name
        child_env["TEMP"] = temp_dir.name
        child_env["TMP"] = temp_dir.name
        try:
            process = subprocess.Popen(
                [sys.executable, "-B", str(_WORKER)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                bufsize=1,
                cwd=str(_BACKEND),
                env=child_env,
            )
        except OSError as exc:
            task.status = "error"
            task.error = str(exc)
            progress_state.fail_progress("download", options.get("url", ""), str(exc))
            temp_dir.cleanup()
            return
        with self._lock:
            task.process = process
        try:
            process.stdin.write(payload + "\n")
            process.stdin.flush()
        except (BrokenPipeError, OSError) as exc:
            task.status = "error"
            task.error = str(exc)
            progress_state.fail_progress("download", options.get("url", ""), str(exc))
            temp_dir.cleanup()
            return

        for line in process.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except ValueError:
                continue
            kind = event.get("event")
            if kind == "progress":
                task.progress = event
                progress_state.update_progress("download", options.get("url", ""), f"下载中 {event.get('percent', '')}")
            elif kind == "file":
                task.result.setdefault("files", []).append(event.get("path", ""))
            elif kind == "done":
                task.status = "done"
                task.result.update({"files": event.get("files", []), "downloaded_entries": event.get("downloaded_entries", 0)})
            elif kind == "cancelled":
                task.status = "cancelled"
                task.result.update(event)
            elif kind == "error":
                task.status = "error"
                task.error = str(event.get("message", "下载失败"))
        code = process.wait()
        if task.status == "running":
            task.status = "done" if code == 0 else "error"
            if code != 0:
                task.error = f"worker 退出码 {code}"
        if task.status == "done":
            progress_state.finish_progress("download", options.get("url", ""), "下载完成")
        elif task.status == "cancelled":
            progress_state.fail_progress("download", options.get("url", ""), "已停止")
        else:
            progress_state.fail_progress("download", options.get("url", ""), task.error or "下载失败")
        temp_dir.cleanup()

    def control(self, task_id: str, action: str) -> dict:
        with self._lock:
            task = self._tasks.get(task_id)
        if task is None:
            return {"ok": False, "error": "任务不存在"}
        if action == "stop":
            task.cancel_event.set()
            process = task.process
            if process is not None and process.poll() is None:
                try:
                    process.stdin.write("STOP\n")
                    process.stdin.flush()
                except (BrokenPipeError, OSError):
                    pass
                try:
                    process.wait(timeout=_STOP_GRACE_SECONDS)
                except subprocess.TimeoutExpired:
                    process.terminate()
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        process.kill()
            return {"ok": True}
        if action == "retry":
            return {"ok": False, "error": "下载任务不支持自动重试，请新建任务"}
        return {"ok": False, "error": "不支持的操作"}

    def get(self, task_id: str) -> dict | None:
        with self._lock:
            task = self._tasks.get(task_id)
        if task is None:
            return None
        return {
            "id": task.id,
            "kind": task.kind,
            "status": task.status,
            "progress": task.progress,
            "result": task.result,
            "error": task.error,
        }

    def snapshot(self) -> dict:
        with self._lock:
            active = None
            recent = []
            queued = []
            for task in reversed(list(self._tasks.values())):
                item = self.get(task.id)
                if item is None:
                    continue
                if item["status"] in {"queued", "running"}:
                    queued.append(item)
                else:
                    recent.append(item)
            if queued:
                active = queued[-1]
            return {"active": active, "queued": queued, "recent": recent[:20], "persist_pending": False}


queue = UnifiedTaskQueue()


def register_hot_refresh() -> UnifiedTask:
    """登记热门刷新任务并轮询进度。

    真正的抓取由 async 端点在事件循环里调用 hot_server.store.schedule() 启动；
    这里只做统一队列登记与 /api/progress 上报，不在线程里 create_task。
    """
    task = UnifiedTask(id=uuid.uuid4().hex[:12], kind="hot-refresh")
    with queue._lock:
        queue._tasks[task.id] = task
    progress_state.start_progress("hot", "popular", "热门数据刷新已排队")

    def runner():
        import time as _time

        from hot_server import store as hot_store

        task.status = "running"
        deadline = _time.time() + 360.0
        error_seen = ""
        try:
            while _time.time() < deadline:
                snapshot = hot_store.status()
                if snapshot.get("last_error"):
                    error_seen = str(snapshot["last_error"])
                if not snapshot.get("is_updating"):
                    if error_seen or not snapshot.get("total"):
                        raise RuntimeError(error_seen or "刷新结束但没有数据，请查看日志")
                    task.status = "done"
                    task.result = snapshot
                    progress_state.finish_progress("hot", "popular", "热门数据已刷新")
                    return
                progress_state.update_progress("hot", "popular", "热门数据抓取中…")
                _time.sleep(0.5)
            raise TimeoutError("热门刷新超时，请查看日志")
        except Exception as exc:  # noqa: BLE001
            task.status = "error"
            task.error = str(exc)
            progress_state.fail_progress("hot", "popular", str(exc))

    thread = threading.Thread(target=runner, name=f"bili-hot-{task.id}", daemon=True)
    task.thread = thread
    thread.start()
    return task
