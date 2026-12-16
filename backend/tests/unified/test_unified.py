"""统一层回归：路由命名空间、安全、静态层、代理隔离、下载校验。"""

from __future__ import annotations

import os
import tempfile
import unittest
import time
from pathlib import Path
from unittest import mock

_TMP = tempfile.mkdtemp(prefix="bilihub-test-")
os.environ["BILIHUB_DATA_DIR"] = _TMP
os.environ["BILIBILI_PRELOAD"] = "0"

from fastapi.testclient import TestClient  # noqa: E402

import app as unified_app  # noqa: E402
from core.http_client import NoProxyClient  # noqa: E402
from core.static import _cache_control, json_response  # noqa: E402


class UnifiedApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(unified_app.app, base_url="http://127.0.0.1:8001")

    def test_health_and_namespaced_archive_routes(self):
        with self.client:
            health = self.client.get("/api/health")
            self.assertEqual(health.status_code, 200)
            self.assertTrue(health.json()["ok"])
            videos = self.client.get("/api/archive/videos")
            self.assertEqual(videos.status_code, 200)
            self.assertIn("videos", videos.json())
            self.assertEqual(self.client.get("/api/archive/progress").status_code, 200)

    def test_shared_auth_and_cookie_routes(self):
        with self.client:
            self.assertEqual(self.client.get("/api/cookie/status").status_code, 200)
            self.assertEqual(self.client.get("/api/progress").status_code, 200)

    def test_hot_alias_contract(self):
        with self.client:
            self.assertIn(self.client.get("/api/status").status_code, (200, 503))
            self.assertEqual(self.client.get("/api/export").status_code, 200)
            self.assertEqual(self.client.get("/api/logs").status_code, 200)

    def test_mutating_request_requires_local_origin_and_header(self):
        with self.client:
            foreign = self.client.post(
                "/api/archive/tasks/stop",
                json={"kind": "all"},
                headers={"Origin": "http://evil.example"},
            )
            self.assertEqual(foreign.status_code, 403)
            no_header = self.client.post(
                "/api/archive/tasks/stop",
                json={"kind": "all"},
                headers={"Origin": "http://127.0.0.1:8001"},
            )
            self.assertEqual(no_header.status_code, 403)
            allowed = self.client.post(
                "/api/archive/tasks/stop",
                json={"kind": "all"},
                headers={"Origin": "http://127.0.0.1:8001", "X-Bilibili-Tool-Request": "1"},
            )
            self.assertEqual(allowed.status_code, 200)

    def test_foreign_host_rejected(self):
        client = TestClient(unified_app.app, base_url="http://evil.example")
        with client:
            self.assertEqual(client.get("/api/health").status_code, 403)

    def test_static_shell_and_missing_asset_json_404(self):
        with self.client:
            index = self.client.get("/")
            self.assertEqual(index.status_code, 200)
            self.assertIn("text/html", index.headers["content-type"])
            self.assertEqual(index.headers["x-content-type-options"], "nosniff")
            missing = self.client.get("/definitely-missing.js")
            self.assertEqual(missing.status_code, 404)
            self.assertIn("application/json", missing.headers["content-type"])

    def test_download_route_validation(self):
        with self.client:
            headers = {"X-Bilibili-Tool-Request": "1"}
            bad_host = self.client.post(
                "/api/download", json={"url": "https://evil.example/x", "all_parts": True}, headers=headers
            )
            self.assertEqual(bad_host.status_code, 400)
            no_parts = self.client.post(
                "/api/download", json={"url": "BV1xx411c7mD"}, headers=headers
            )
            self.assertEqual(no_parts.status_code, 400)

    def test_hot_refresh_task_runs_without_event_loop_error(self):
        """热门刷新登记在线程里轮询状态，不再在线程里 create_task。"""
        from core import tasks as unified_tasks

        snapshot = {"is_updating": False, "total": 10, "last_error": None}
        with mock.patch("hot_server.store.status", return_value=snapshot):
            task = unified_tasks.register_hot_refresh()
            for _ in range(40):
                if task.status in {"done", "error"}:
                    break
                time.sleep(0.05)
        self.assertEqual(task.status, "done", task.error)
        self.assertNotIn("event loop", task.error)

    def test_unknown_api_returns_json_404(self):
        with self.client:
            response = self.client.get("/api/nonexistent")
            self.assertEqual(response.status_code, 404)
            self.assertIn("application/json", response.headers["content-type"])

    def test_websocket_rejects_foreign_origin(self):
        with self.client:
            with self.assertRaises(Exception):
                with self.client.websocket_connect(
                    "/api/logs/ws", headers={"Origin": "http://evil.example"}
                ):
                    pass

    def test_download_output_must_be_relative(self):
        with self.client:
            response = self.client.post(
                "/api/download",
                json={
                    "url": "BV1xx411c7mD",
                    "all_parts": True,
                    "output": "C:/Windows/Temp/evil.%(ext)s",
                    "X-Bilibili-Tool-Request": "1",
                },
                headers={"X-Bilibili-Tool-Request": "1"},
            )
            self.assertEqual(response.status_code, 400)


class ProxyIsolationTests(unittest.TestCase):
    def test_shared_client_builds_no_proxy_opener(self):
        opener = NoProxyClient()._opener
        proxies = [h.proxies for h in opener.handlers if hasattr(h, "proxies")]
        self.assertTrue(all(not item for item in proxies))

    def test_downloader_ydl_opts_force_direct(self):
        from bilibili_video_downloader.downloader import BilibiliVideoDownloader
        from bilibili_video_downloader.options import DownloadOptions

        options = DownloadOptions(url="BV1xx411c7mD", all_parts=True)
        downloader = BilibiliVideoDownloader(options)
        opts = downloader._build_ydl_opts()
        self.assertEqual(opts["proxy"], "")

    def test_extra_cannot_override_proxy(self):
        from bilibili_video_downloader.downloader import BilibiliVideoDownloader
        from bilibili_video_downloader.options import DownloadOptions

        options = DownloadOptions(
            url="BV1xx411c7mD", all_parts=True, extra={"proxy": "http://evil-proxy:8080"}
        )
        self.assertEqual(BilibiliVideoDownloader(options)._build_ydl_opts()["proxy"], "")

    def test_injected_progress_hooks_survive_download(self):
        """worker 的停止/IPC hook 不能被内部 hook 覆盖。"""
        import sys
        from types import ModuleType
        from unittest import mock

        from bilibili_video_downloader.downloader import BilibiliVideoDownloader
        from bilibili_video_downloader.options import DownloadOptions

        captured: list[dict] = []

        class FakeYDL:
            def __init__(self, opts):
                captured.append(opts)

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def download(self, urls):
                return None

            def extract_info(self, url, download=False):
                return {"id": "BV1xx411c7mD", "title": "t", "entries": None}

        fake = ModuleType("yt_dlp")
        fake.YoutubeDL = FakeYDL
        fake.utils = ModuleType("yt_dlp.utils")
        with mock.patch.dict(sys.modules, {"yt_dlp": fake}):
            downloader = BilibiliVideoDownloader(
                DownloadOptions(url="BV1xx411c7mD", all_parts=True),
                ydl_opts={"progress_hooks": [lambda info: None]},
            )
            with mock.patch.object(downloader, "_collect_files", return_value=[]):
                downloader.download()
        do_opts = captured[-1]
        self.assertGreaterEqual(len(do_opts["progress_hooks"]), 2)


class StaticContractTests(unittest.TestCase):
    def test_cache_control_contract(self):
        self.assertEqual(_cache_control("index.html"), "no-cache")
        self.assertIn("immutable", _cache_control("app-AbCdEf12.js"))
        self.assertIn("3600", _cache_control("logo.png"))

    def test_json_gzip_and_no_store(self):
        response = json_response({"data": "x" * 2000}, 200, "gzip")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual(response.headers["content-encoding"], "gzip")


class DownloadWorkerSerializationTests(unittest.TestCase):
    def test_done_event_files_are_json_serializable(self):
        """回归：result.files 含 WindowsPath 时，done 事件必须能被 json.dumps 序列化。

        旧实现 emit("done", files=list(result.files)) 把 Path 对象交给 json.dumps，
        抛 TypeError 后被 main 的兜底 except 转成 error 事件，任务被误标 error。
        """
        import io
        import json as jsonlib
        import sys as syslib
        from contextlib import redirect_stdout

        from bilibili_video_downloader.models import DownloadResult
        from workers import download_worker

        payload = jsonlib.dumps(
            {
                "options": {"url": "BV18tUAzhExv", "all_parts": True, "quality": "audio"},
                "cookie_header": "",
            }
        ) + "\n"

        fake_result = DownloadResult(
            url="https://www.bilibili.com/video/BV18tUAzhExv",
            files=[Path("downloads/audio.m4a"), Path("downloads/cover.jpg")],
            downloaded_entries=1,
        )
        fake_downloader = mock.MagicMock()
        fake_downloader.download.return_value = fake_result

        stdout = io.StringIO()
        with mock.patch.object(
            download_worker, "BilibiliVideoDownloader", return_value=fake_downloader
        ), mock.patch.object(syslib, "stdin", io.StringIO(payload)), redirect_stdout(stdout):
            code = download_worker.main()

        self.assertEqual(code, 0)
        events = [jsonlib.loads(line) for line in stdout.getvalue().splitlines() if line.strip()]
        kinds = [e["event"] for e in events]
        self.assertNotIn("error", kinds, events)
        done = [e for e in events if e["event"] == "done"]
        self.assertEqual(len(done), 1, events)
        self.assertEqual(done[0]["files"], [str(p) for p in fake_result.files])
        self.assertTrue(all(isinstance(p, str) for p in done[0]["files"]))
        jsonlib.dumps(done[0])  # done 事件的 payload 必须可被序列化


if __name__ == "__main__":
    unittest.main()
