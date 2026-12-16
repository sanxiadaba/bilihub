"""Cookie 获取：可注入的 CookieProvider，默认走 dsh-edge-bridge。

库本身只关心最终的字符串 Cookie header；怎么拿到它交给 provider。
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Iterable, Optional, Sequence

from .errors import BridgeCookieError, CookieError

BILIBILI_URL = "https://www.bilibili.com"
BILIBILI_DOMAINS = ("bilibili.com", "bilibili.cn", "b23.tv")


def default_bridge_command() -> list[str]:
    """Find a runnable dshedge command.

    On Windows the installer exposes ``dshedge.ps1``, which subprocess cannot
    execute directly. Fall back to the Node CLI the installer links into
    ``~/.dsh/browser/app/cli.mjs``.
    """
    found = shutil.which("dshedge")
    if found and not found.lower().endswith(".ps1"):
        return [found]
    node = shutil.which("node")
    cli = Path.home() / ".dsh" / "browser" / "app" / "cli.mjs"
    if node and cli.is_file():
        return [node, str(cli)]
    return ["dshedge"]


class CookieProvider:
    """Cookie provider 接口。自定义实现只要返回 Cookie header 字符串即可。"""

    def get_cookie_header(self) -> str:  # pragma: no cover - 接口定义
        raise NotImplementedError


class AnonymousCookieProvider(CookieProvider):
    """显式匿名：不发送任何 Cookie。"""

    def get_cookie_header(self) -> str:
        return ""


class StringCookieProvider(CookieProvider):
    """直接用调用方给的 Cookie header。"""

    def __init__(self, cookie: str):
        if not isinstance(cookie, str) or not cookie.strip():
            raise CookieError("Cookie 字符串不能为空")
        self._cookie = cookie.strip()

    def get_cookie_header(self) -> str:
        return self._cookie


class FileCookieProvider(CookieProvider):
    """从文件读 Cookie：支持普通 header 文本和 Netscape 导出格式。"""

    def __init__(self, path: str | Path, domains: Iterable[str] = BILIBILI_DOMAINS):
        self.path = Path(path)
        self.domains = tuple(d.lower().lstrip(".") for d in domains)

    def get_cookie_header(self) -> str:
        if not self.path.is_file():
            raise CookieError(f"Cookie 文件不存在：{self.path}")
        # utf-8-sig 兼容带/不带 BOM 的文件（BOM 会让 Cookie header 编码失败）。
        text = self.path.read_text(encoding="utf-8-sig", errors="ignore").strip()
        if not text:
            raise CookieError(f"Cookie 文件为空：{self.path}")
        pairs = parse_cookie_text(text, domains=self.domains)
        if not pairs:
            raise CookieError(f"Cookie 文件里没有 bilibili 域名下的 Cookie：{self.path}")
        return "; ".join(pairs)


class BridgeCookieProvider(CookieProvider):
    """默认 provider：调 dsh-edge-bridge 的 CDP cookies 接口。

    注意 dshedge 的 human 输出会把 Cookie 值截断到 80 字符，
    所以必须带 ``--json`` 读完整值。
    """

    def __init__(
        self,
        command: Optional[Sequence[str]] = None,
        url: str = BILIBILI_URL,
        timeout: float = 30.0,
        domains: Iterable[str] = BILIBILI_DOMAINS,
        live: bool = True,
    ):
        resolved = list(command) if command else default_bridge_command()
        if not resolved:
            raise BridgeCookieError("bridge 命令不能为空")
        self.command = resolved
        self.url = url
        self.timeout = timeout
        self.domains = tuple(d.lower().lstrip(".") for d in domains)
        self.live = live

    def get_cookie_header(self) -> str:
        prefix = [*self.command, "--json"]
        if self.live:
            prefix.append("live")
        args = [*prefix, "cookies", "--url", self.url]
        try:
            completed = subprocess.run(
                args,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout,
                check=False,
            )
        except FileNotFoundError as exc:
            raise BridgeCookieError(
                f"找不到 {self.command[0]}，请安装 dsh-edge-bridge 或用 --cookie / --no-cookie"
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise BridgeCookieError(f"{self.command[0]} 取 Cookie 超时（{self.timeout}s）") from exc
        except OSError as exc:
            raise BridgeCookieError(f"{self.command[0]} 无法执行：{type(exc).__name__}") from exc

        if completed.returncode != 0:
            # Never echo bridge output: it may contain full Cookie values.
            raise BridgeCookieError(f"{self.command[0]} cookies failed (exit {completed.returncode})")

        try:
            payload = json.loads(completed.stdout)
        except (TypeError, ValueError) as exc:
            raise BridgeCookieError(f"{self.command[0]} 没有返回合法 JSON") from exc

        cookies = payload.get("cookies") if isinstance(payload, dict) else None
        if not isinstance(cookies, list):
            raise BridgeCookieError(f"{self.command[0]} 返回的 JSON 里没有 cookies 数组")

        pairs = []
        for item in cookies:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "")
            value = str(item.get("value") or "")
            domain = str(item.get("domain") or "").lower().lstrip(".")
            if not name or not value or not domain_matches(domain, self.domains):
                continue
            pairs.append(f"{name}={value}")

        if not pairs:
            raise BridgeCookieError(f"没拿到 {self.url} 的 Cookie，先 dshedge live ensure 并确认已登录")
        return "; ".join(pairs)


def domain_matches(domain: str, domains: Sequence[str]) -> bool:
    domain = domain.lower().lstrip(".")
    return any(domain == d or domain.endswith("." + d) for d in domains)


def parse_cookie_text(text: str, domains: Sequence[str] = BILIBILI_DOMAINS) -> list[str]:
    """把 Netscape 导出文件或普通 header 文本解析成 name=value 列表。"""
    text = text.strip()
    if not text:
        return []

    lines = [line for line in text.splitlines() if line.strip()]
    # A single tab-separated line is enough to identify a Netscape export.
    # Stray lines (comments, BOM, blank) are skipped rather than flipping the
    # whole file back to header mode.
    if any("\t" in line for line in lines):
        pairs = []
        for line in lines:
            if line.startswith("#"):
                if not line.startswith("#HttpOnly_"):
                    continue
                line = line[len("#HttpOnly_"):]
            fields = line.split("\t")
            if len(fields) < 7:
                continue
            domain = fields[0]
            name, value = fields[5], fields[6]
            if name and value and domain_matches(domain, domains):
                pairs.append(f"{name}={value}")
        return pairs

    # 普通 header：SESSDATA=xxx; bili_jct=yyy
    pairs = []
    for part in text.replace("\n", ";").split(";"):
        part = part.strip()
        if not part or "=" not in part:
            continue
        name, value = part.split("=", 1)
        name, value = name.strip(), value.strip()
        if name and value:
            pairs.append(f"{name}={value}")
    return pairs
