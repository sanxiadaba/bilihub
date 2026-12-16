import unittest

from bilibili_video_downloader.errors import ConfigurationError
from bilibili_video_downloader.options import DownloadOptions, QUALITY_FORMATS
from bilibili_video_downloader.utils import normalize_bilibili_url


class OptionsTests(unittest.TestCase):
    def test_default_template_translation(self):
        options = DownloadOptions(output="{uploader}/{title}_{bvid}/P{p:02}-{ptitle}.{ext}")
        self.assertEqual(
            options.output_template,
            "%(uploader)s/%(title)s_%(id)s/P%(playlist_index)02d-%(title)s.%(ext)s",
        )

    def test_quality_mapping(self):
        self.assertEqual(DownloadOptions(quality="1080").format_selector, QUALITY_FORMATS["1080"])
        self.assertEqual(DownloadOptions(quality="best").format_selector, "bestvideo+bestaudio/best")
        self.assertEqual(DownloadOptions(quality="audio").format_selector, "bestaudio/best")
        self.assertEqual(DownloadOptions(format="bestaudio/best").format_selector, "bestaudio/best")
        self.assertEqual(DownloadOptions(quality="bv*+ba").format_selector, "bv*+ba")
        self.assertIn("height<=360", DownloadOptions(quality="360").format_selector)

    def test_playlist_title_alias(self):
        self.assertIn(
            "%(playlist_title)s",
            DownloadOptions(output="{playlist_title}/{bvid}.{ext}").output_template,
        )

    def test_bare_bv_is_normalized(self):
        self.assertEqual(
            normalize_bilibili_url("BV1GJ411x7h7"),
            "https://www.bilibili.com/video/BV1GJ411x7h7",
        )
        self.assertEqual(
            DownloadOptions(url="av123").url,
            "https://www.bilibili.com/video/av123",
        )
        self.assertEqual(
            normalize_bilibili_url("https://www.bilibili.com/video/BV1GJ411x7h7"),
            "https://www.bilibili.com/video/BV1GJ411x7h7",
        )

    def test_default_subtitle_langs_exclude_danmaku(self):
        self.assertIn("-danmaku", DownloadOptions().subtitle_langs)

    def test_parts_conflict(self):
        with self.assertRaises(ConfigurationError):
            DownloadOptions(url="BV1", parts="1,3", all_parts=True).validate()

    def test_empty_url(self):
        with self.assertRaises(ConfigurationError):
            DownloadOptions().validate()

    def test_non_bilibili_host_rejected(self):
        with self.assertRaises(ConfigurationError):
            DownloadOptions(url="https://example.com/video/123").validate()

    def test_invalid_retries(self):
        with self.assertRaises(ConfigurationError):
            DownloadOptions(url="BV1", retries=-1).validate()


if __name__ == "__main__":
    unittest.main()
