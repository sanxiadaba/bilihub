import io
import json
import unittest
from contextlib import redirect_stdout, redirect_stderr
from unittest.mock import patch

from bilibili_video_downloader import cli
from bilibili_video_downloader.cookies import (
    AnonymousCookieProvider,
    BridgeCookieProvider,
    FileCookieProvider,
    StringCookieProvider,
)
from bilibili_video_downloader.errors import ConfigurationError
from bilibili_video_downloader.models import DownloadResult


class CliTests(unittest.TestCase):
    def test_provider_resolution(self):
        parser = cli.build_parser()
        self.assertIsInstance(cli.resolve_provider(parser.parse_args(["BV1"])), BridgeCookieProvider)
        self.assertIsInstance(
            cli.resolve_provider(parser.parse_args(["BV1", "--no-cookie"])), AnonymousCookieProvider
        )
        self.assertIsInstance(
            cli.resolve_provider(parser.parse_args(["BV1", "--cookie", "SESSDATA=x"])), StringCookieProvider
        )
        self.assertIsInstance(
            cli.resolve_provider(parser.parse_args(["BV1", "--cookie-file", "cookies.txt"])), FileCookieProvider
        )

    def test_options_mapping(self):
        args = cli.build_parser().parse_args([
            "BV1", "--parts", "1,3", "--quality", "720", "--no-cover", "--no-metadata",
            "--retries", "9", "--dry-run",
        ])
        options = cli.build_options(args)
        self.assertEqual(options.parts, "1,3")
        self.assertEqual(options.quality, "720")
        self.assertFalse(options.cover)
        self.assertFalse(options.metadata)
        self.assertEqual(options.retries, 9)
        self.assertTrue(options.dry_run)

    def test_main_json_success(self):
        result = DownloadResult(url="BV1", files=[], downloaded_entries=1)
        fake = type("Fake", (), {"download": lambda self: result})
        with patch.object(cli, "BilibiliVideoDownloader", return_value=fake()):
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = cli.main(["BV1", "--json"])
        self.assertEqual(code, 0)
        payload = json.loads(buf.getvalue())
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["downloaded_entries"], 1)

    def test_bad_cookie_has_no_traceback(self):
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(buf):
            code = cli.main(["BV1", "--cookie", ""])
        self.assertEqual(code, 1)
        self.assertNotIn("Traceback", buf.getvalue())

    def test_cookie_profile_mapping(self):
        parser = cli.build_parser()
        provider = cli.resolve_provider(parser.parse_args(["BV1", "--cookie-profile", "automation"]))
        self.assertFalse(provider.live)

    def test_main_json_error(self):
        fake = type("Fake", (), {"download": lambda self: (_ for _ in ()).throw(ConfigurationError("bad"))})
        with patch.object(cli, "BilibiliVideoDownloader", return_value=fake()):
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = cli.main(["BV1", "--json"])
        self.assertEqual(code, 1)
        self.assertFalse(json.loads(buf.getvalue())["ok"])


if __name__ == "__main__":
    unittest.main()
