import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bilibili_video_downloader.cookies import (
    AnonymousCookieProvider,
    BridgeCookieProvider,
    FileCookieProvider,
    StringCookieProvider,
    default_bridge_command,
    domain_matches,
    parse_cookie_text,
)
from bilibili_video_downloader.errors import BridgeCookieError, CookieError


class FakeCompleted:
    def __init__(self, stdout="", stderr="", returncode=0):
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode


class StringProviderTests(unittest.TestCase):
    def test_accepts_header(self):
        self.assertEqual(StringCookieProvider(" SESSDATA=abc; bili_jct=def ").get_cookie_header(), "SESSDATA=abc; bili_jct=def")

    def test_rejects_empty(self):
        with self.assertRaises(CookieError):
            StringCookieProvider("  ")

    def test_anonymous_returns_empty(self):
        self.assertEqual(AnonymousCookieProvider().get_cookie_header(), "")


class ParseCookieTextTests(unittest.TestCase):
    def test_header(self):
        self.assertEqual(parse_cookie_text("a=1; b=2"), ["a=1", "b=2"])

    def test_netscape_with_httponly(self):
        text = "\n".join([
            "# Netscape HTTP Cookie File",
            "#HttpOnly_.bilibili.com\tTRUE\t/\tTRUE\t0\tSESSDATA\tabc",
            ".bilibili.com\tTRUE\t/\tFALSE\t0\tbili_jct\tdef",
            ".example.com\tTRUE\t/\tFALSE\t0\tbad\txxx",
        ])
        self.assertEqual(parse_cookie_text(text), ["SESSDATA=abc", "bili_jct=def"])

    def test_netscape_with_stray_line(self):
        text = "\n".join([
            "# Netscape HTTP Cookie File",
            ".bilibili.com\tTRUE\t/\tFALSE\t0\tSESSDATA\tabc",
            "stray-line",
            ".bilibili.com\tTRUE\t/\tFALSE\t0\tbili_jct\tdef",
        ])
        self.assertEqual(parse_cookie_text(text), ["SESSDATA=abc", "bili_jct=def"])

    def test_domain_matches(self):
        self.assertTrue(domain_matches(".bilibili.com", ("bilibili.com",)))
        self.assertTrue(domain_matches("www.bilibili.com", ("bilibili.com",)))
        self.assertFalse(domain_matches("evilbilibili.com", ("bilibili.com",)))


class FileProviderTests(unittest.TestCase):
    def test_reads_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cookies.txt"
            path.write_text("SESSDATA=abc; bili_jct=def", encoding="utf-8")
            self.assertEqual(FileCookieProvider(path).get_cookie_header(), "SESSDATA=abc; bili_jct=def")

    def test_missing_file(self):
        with self.assertRaises(CookieError):
            FileCookieProvider("D:/definitely/missing/cookie.txt").get_cookie_header()


class BridgeProviderTests(unittest.TestCase):
    def test_parses_json_and_filters_domains(self):
        payload = {
            "cookies": [
                {"name": "SESSDATA", "value": "v" * 120, "domain": ".bilibili.com", "path": "/"},
                {"name": "bili_jct", "value": "jct", "domain": "www.bilibili.com", "path": "/"},
                {"name": "other", "value": "x", "domain": ".example.com", "path": "/"},
            ]
        }
        with patch("subprocess.run", return_value=FakeCompleted(stdout=json.dumps(payload))) as run:
            header = BridgeCookieProvider(command=["dshedge"]).get_cookie_header()
        self.assertEqual(header, f"SESSDATA={'v' * 120}; bili_jct=jct")
        args = run.call_args.args[0]
        self.assertEqual(args[:4], ["dshedge", "--json", "live", "cookies"])
        self.assertIn("--url", args)

    def test_automation_profile_omits_live(self):
        with patch("subprocess.run", return_value=FakeCompleted(stdout=json.dumps({"cookies": []}))) as run:
            with self.assertRaises(BridgeCookieError):
                BridgeCookieProvider(command=["dshedge"], live=False).get_cookie_header()
        self.assertNotIn("live", run.call_args.args[0])

    def test_command_not_found(self):
        with patch("subprocess.run", side_effect=FileNotFoundError):
            with self.assertRaises(BridgeCookieError):
                BridgeCookieProvider().get_cookie_header()

    def test_nonzero_exit_does_not_leak_cookie(self):
        secret = "SESSDATA=super-secret-value"
        with patch("subprocess.run", return_value=FakeCompleted(stderr=secret, returncode=1)):
            with self.assertRaises(BridgeCookieError) as ctx:
                BridgeCookieProvider().get_cookie_header()
        self.assertNotIn(secret, str(ctx.exception))

    def test_empty_cookies(self):
        with patch("subprocess.run", return_value=FakeCompleted(stdout=json.dumps({"cookies": []}))):
            with self.assertRaises(BridgeCookieError):
                BridgeCookieProvider().get_cookie_header()

    def test_default_command_skips_ps1(self):
        with patch("shutil.which", side_effect=lambda name: "C:/x/dshedge.ps1" if name == "dshedge" else "/bin/node"), \
             patch("pathlib.Path.is_file", return_value=True):
            command = default_bridge_command()
        self.assertEqual(command[0], "/bin/node")

    def test_default_command_falls_back_to_node_cli(self):
        with patch("shutil.which", side_effect=lambda name: None if name == "dshedge" else "/bin/node"), \
             patch("pathlib.Path.is_file", return_value=True):
            command = default_bridge_command()
        self.assertEqual(command[0], "/bin/node")
        self.assertTrue(command[1].endswith("cli.mjs"))


if __name__ == "__main__":
    unittest.main()
