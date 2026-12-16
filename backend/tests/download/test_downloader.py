import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from bilibili_video_downloader.cookies import AnonymousCookieProvider, StringCookieProvider
from bilibili_video_downloader.downloader import BilibiliVideoDownloader
from bilibili_video_downloader.errors import ConfigurationError
from bilibili_video_downloader.options import DownloadOptions


class FakeYDL:
    instances = []
    info = {"id": "BV1", "title": "标题"}
    output_dir = None

    def __init__(self, opts):
        self.opts = dict(opts)
        self.cookie_content = ""
        if opts.get("cookiefile"):
            with open(opts["cookiefile"], encoding="utf-8") as handle:
                self.cookie_content = handle.read()
        FakeYDL.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def extract_info(self, url, download=False):
        return FakeYDL.info

    def download(self, urls):
        for hook in self.opts.get("progress_hooks", []):
            target = Path(FakeYDL.output_dir) / "video.mp4"
            target.write_bytes(b"fake")
            hook({"status": "finished", "filename": str(target)})
        cover = Path(FakeYDL.output_dir) / "video.jpg"
        cover.write_bytes(b"fake")
        meta = Path(FakeYDL.output_dir) / "video.info.json"
        meta.write_text("{}", encoding="utf-8")

    def prepare_filename(self, info):
        return str(Path(FakeYDL.output_dir) / "video.mp4")


class DownloaderTests(unittest.TestCase):
    def setUp(self):
        FakeYDL.instances = []
        FakeYDL.info = {"id": "BV1", "title": "标题"}
        self.tmp = tempfile.TemporaryDirectory()
        FakeYDL.output_dir = self.tmp.name
        module = types.ModuleType("yt_dlp")
        module.YoutubeDL = FakeYDL
        self.modules_patch = patch.dict(sys.modules, {"yt_dlp": module})
        self.modules_patch.start()

    def tearDown(self):
        self.modules_patch.stop()
        self.tmp.cleanup()

    def make_downloader(self, **kwargs):
        options = DownloadOptions(url="BV1", **kwargs)
        return BilibiliVideoDownloader(options, cookie_provider=StringCookieProvider("SESSDATA=abc"))

    def test_opts_include_cookie_and_flags(self):
        self.make_downloader(parts="1,3", quality="1080").download()
        probe_opts = FakeYDL.instances[0].opts
        opts = FakeYDL.instances[1].opts
        self.assertTrue(probe_opts.get("cookiefile"))
        self.assertIn("SESSDATA\tabc", FakeYDL.instances[0].cookie_content)
        self.assertEqual(opts["proxy"], "")
        self.assertFalse(probe_opts["writeinfojson"])
        self.assertEqual(opts["playlist_items"], "1,3")
        self.assertIn("height<=1080", opts["format"])
        self.assertTrue(opts["writesubtitles"])
        self.assertTrue(opts["writeautomaticsub"])
        self.assertTrue(opts["writethumbnail"])
        self.assertTrue(opts["writeinfojson"])
        self.assertEqual(opts["merge_output_format"], "mp4")

    def test_anonymous_no_cookie_header(self):
        options = DownloadOptions(url="BV1")
        BilibiliVideoDownloader(options, cookie_provider=AnonymousCookieProvider()).download()
        self.assertNotIn("cookiefile", FakeYDL.instances[0].opts)

    def test_multipart_requires_explicit_choice(self):
        FakeYDL.info = {
            "id": "BV1",
            "entries": [{"id": "p1"}, {"id": "p2"}],
        }
        with self.assertRaises(ConfigurationError):
            self.make_downloader().download()

    def test_multipart_with_all_parts_ok(self):
        FakeYDL.info = {
            "id": "BV1",
            "entries": [{"id": "p1"}, {"id": "p2"}],
        }
        result = self.make_downloader(all_parts=True).download()
        self.assertEqual(result.downloaded_entries, 2)
        self.assertTrue(any(p.name == "video.mp4" for p in result.files))
        self.assertTrue(any(p.name == "video.jpg" for p in result.files))

    def test_dry_run_skips_download(self):
        result = self.make_downloader(dry_run=True).download()
        download_opts = FakeYDL.instances[1].opts
        self.assertTrue(download_opts["skip_download"])
        self.assertEqual(result.downloaded_entries, 0)

    def test_extract_info_does_not_download(self):
        info = self.make_downloader().extract_info()
        self.assertEqual(info["id"], "BV1")
        self.assertTrue(FakeYDL.instances[0].opts["skip_download"])

    def test_dry_run_ignores_stale_files(self):
        stale = Path(FakeYDL.output_dir) / "video.mp4"
        stale.write_bytes(b"stale")
        (Path(FakeYDL.output_dir) / "video.jpg").write_bytes(b"stale")
        (Path(FakeYDL.output_dir) / "video.info.json").write_text("{}", encoding="utf-8")
        result = self.make_downloader(dry_run=True).download()
        self.assertEqual(result.files, [])
        self.assertEqual(result.downloaded_entries, 0)

    def test_single_entry_generator_does_not_lose_stats(self):
        FakeYDL.info = {"id": "BV1", "entries": (e for e in [{"id": "p1"}])}
        result = self.make_downloader().download()
        self.assertEqual(result.downloaded_entries, 1)

    def test_companions_gated_by_options(self):
        result = self.make_downloader(cover=False, metadata=False).download()
        self.assertTrue(all(p.suffix != ".jpg" for p in result.files))
        self.assertTrue(not any(p.name.endswith(".info.json") for p in result.files))

    def test_yt_dlp_error_is_wrapped(self):
        class BoomYDL(FakeYDL):
            def download(self, urls):
                raise RuntimeError("boom")

        module = types.ModuleType("yt_dlp")
        module.YoutubeDL = BoomYDL
        module.utils = types.SimpleNamespace(DownloadError=RuntimeError)
        with patch.dict(sys.modules, {"yt_dlp": module}):
            with self.assertRaisesRegex(Exception, "yt-dlp failed"):
                self.make_downloader().download()


if __name__ == "__main__":
    unittest.main()
