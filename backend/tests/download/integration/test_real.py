"""真实下载集成测试：默认跳过。

启用：
    $env:BILI_DOWNLOADER_INTEGRATION='1'
    $env:BILI_TEST_URL='https://www.bilibili.com/video/BV...'
    python -m unittest discover -s tests/integration -p 'test_*.py'
"""

import os
import tempfile
import unittest
from pathlib import Path

from bilibili_video_downloader import BilibiliVideoDownloader, DownloadOptions
from bilibili_video_downloader.cookies import AnonymousCookieProvider, BridgeCookieProvider


@unittest.skipUnless(os.environ.get("BILI_DOWNLOADER_INTEGRATION") == "1", "默认不跑真实下载")
class RealDownloadTests(unittest.TestCase):
    def test_download_one_entry(self):
        url = os.environ.get("BILI_TEST_URL")
        if not url:
            self.skipTest("未设置 BILI_TEST_URL")
        provider = (
            BridgeCookieProvider()
            if os.environ.get("BILI_TEST_BRIDGE") == "1"
            else AnonymousCookieProvider()
        )
        with tempfile.TemporaryDirectory() as tmp:
            options = DownloadOptions(
                url=url,
                all_parts=True,
                output=str(Path(tmp) / "%(id)s.%(ext)s"),
                subtitles=False,
                automatic_subtitles=False,
                cover=True,
                metadata=True,
            )
            result = BilibiliVideoDownloader(options, cookie_provider=provider).download()
        self.assertTrue(result.files)
        self.assertTrue(any(p.suffix == ".mp4" for p in result.files))


if __name__ == "__main__":
    unittest.main()
