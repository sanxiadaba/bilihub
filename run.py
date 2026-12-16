#!/usr/bin/env python3
"""一条命令启动 BiliHub：虚拟环境、依赖、前端构建、服务、浏览器。

用法::

    python run.py                    # 默认 8001 端口，自动开浏览器
    python run.py --port 8010        # 换端口
    python run.py --no-browser       # 不自动开浏览器
    python run.py --rebuild          # 强制重建前端
    python run.py --data-dir D:\\bili  # 换数据目录
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import socket
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
FRONTEND = ROOT / "frontend"
DIST = ROOT / "dist"
REQUIREMENTS = ROOT / "requirements.txt"
MIN_PYTHON = (3, 11)
MIN_NODE = (22, 12)


def step(message: str) -> None:
    print(f"\n{message}", flush=True)


def info(message: str) -> None:
    print(f"  {message}", flush=True)


def fail(message: str) -> int:
    print(f"\n[错误] {message}", file=sys.stderr, flush=True)
    return 1


def venv_python() -> Path:
    return VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def run(command: list[str], cwd: Path | None = None) -> None:
    subprocess.run(command, cwd=str(cwd) if cwd else None, check=True)


def in_venv() -> bool:
    """判断当前解释器是不是仓库里的 .venv（不能比较 resolve 后的路径）。"""
    return Path(sys.prefix).resolve() == VENV.resolve()


def ensure_venv() -> int:
    if not venv_python().exists():
        if sys.version_info < MIN_PYTHON:
            return fail(
                f"需要 Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]}+，当前是 "
                f"{sys.version_info.major}.{sys.version_info.minor}"
            )
        step("创建虚拟环境 .venv ...")
        try:
            run([sys.executable, "-m", "venv", str(VENV)])
        except subprocess.CalledProcessError:
            return fail("创建虚拟环境失败")
        info("完成")

    if not in_venv():
        result = subprocess.run(
            [str(venv_python()), str(Path(__file__).resolve()), *sys.argv[1:]], check=False
        )
        raise SystemExit(result.returncode)

    digest = hashlib.sha256(
        REQUIREMENTS.read_bytes() + f"{sys.version_info[:2]}".encode()
    ).hexdigest()
    marker = VENV / ".requirements"
    marker_digest = marker.read_text(encoding="utf-8").strip() if marker.exists() else None
    if marker_digest == digest:
        return 0
    if marker_digest is None:
        installed = (
            subprocess.run(
                [sys.executable, "-c", "import fastapi, uvicorn, aiohttp, pydantic, yt_dlp"],
                check=False,
                capture_output=True,
            ).returncode
            == 0
        )
        if installed:
            marker.write_text(digest, encoding="utf-8")
            return 0

    step("安装后端依赖 ...")
    uv = shutil.which("uv")
    try:
        if uv:
            run([uv, "pip", "install", "--python", sys.executable, "-r", str(REQUIREMENTS)])
        else:
            run(
                [
                    sys.executable,
                    "-m",
                    "pip",
                    "install",
                    "--disable-pip-version-check",
                    "--quiet",
                    "-r",
                    str(REQUIREMENTS),
                ]
            )
    except subprocess.CalledProcessError:
        return fail("后端依赖安装失败")
    marker.write_text(digest, encoding="utf-8")
    info("完成")
    return 0


def newest_mtime(paths: list[Path]) -> float:
    newest = 0.0
    for path in paths:
        if path.is_file():
            newest = max(newest, path.stat().st_mtime)
        elif path.is_dir():
            newest = max(newest, newest_mtime(list(path.rglob("*"))))
    return newest


def needs_build() -> bool:
    entry = DIST / "index.html"
    if not entry.exists():
        return True
    sources = [
        FRONTEND / "src",
        FRONTEND / "public",
        FRONTEND / "index.html",
        FRONTEND / "vite.config.ts",
        ROOT / "package.json",
        ROOT / "pnpm-lock.yaml",
    ]
    return newest_mtime([path for path in sources if path.exists()]) > entry.stat().st_mtime


def ensure_web(force: bool) -> int:
    if not needs_build() and not force:
        return 0
    node = shutil.which("node")
    pnpm = shutil.which("pnpm")
    if not node or not pnpm:
        return fail("需要 Node.js 22.12+ 和 pnpm 才能构建前端")
    version = subprocess.run([node, "--version"], capture_output=True, text=True, check=False)
    try:
        major, minor = (int(part) for part in version.stdout.strip().lstrip("v").split(".")[:2])
    except ValueError:
        return fail(f"无法识别 Node 版本：{version.stdout.strip()}")
    if (major, minor) < MIN_NODE:
        return fail(f"需要 Node.js {MIN_NODE[0]}.{MIN_NODE[1]}+，当前是 {version.stdout.strip()}")
    step("安装前端依赖 ...")
    try:
        run([pnpm, "install", "--no-frozen-lockfile"], cwd=ROOT)
    except subprocess.CalledProcessError:
        return fail("前端依赖安装失败")
    step("构建前端 ...")
    try:
        run([pnpm, "exec", "vite", "build", "--config", "frontend/vite.config.ts"], cwd=ROOT)
    except subprocess.CalledProcessError:
        return fail("前端构建失败")
    info("完成")
    return 0


def port_free(port: int) -> bool:
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        probe.bind(("127.0.0.1", port))
        return True
    except OSError:
        return False
    finally:
        probe.close()


def port_number(value: str) -> int:
    port = int(value)
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("端口必须在 1-65535 之间")
    return port


def next_free_port(port: int) -> int:
    while not port_free(port) and port < 65535:
        port += 1
    return port


def main() -> int:
    parser = argparse.ArgumentParser(description="BiliHub · B站工具箱")
    parser.add_argument("--port", type=port_number, default=8001, help="监听端口（默认 8001，占用顺延）")
    parser.add_argument("--no-browser", action="store_true", help="不自动打开浏览器")
    parser.add_argument("--rebuild", action="store_true", help="强制重新构建前端")
    parser.add_argument("--data-dir", help="数据目录（默认 data/）")
    args = parser.parse_args()

    code = ensure_venv()
    if code:
        return code
    code = ensure_web(args.rebuild)
    if code:
        return code

    port = next_free_port(args.port)
    data_dir = Path(args.data_dir).expanduser().resolve() if args.data_dir else ROOT / "data"
    os.environ["BILIHUB_DATA_DIR"] = str(data_dir)
    os.environ["BILIHUB_STATIC_DIR"] = str(DIST)
    os.environ["BILIHUB_PORT"] = str(port)
    sys.path.insert(0, str(ROOT / "backend"))

    url = f"http://127.0.0.1:{port}"
    print(f"\n  BiliHub: {url}")
    print(f"  数据目录: {data_dir}")
    print("  按 Ctrl+C 停止\n", flush=True)

    if not args.no_browser:
        timer = threading.Timer(1.2, webbrowser.open, args=[url])
        timer.daemon = True
        timer.start()

    import uvicorn

    uvicorn.run("app:app", host="127.0.0.1", port=port, log_level="info")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\n已停止", flush=True)
        raise SystemExit(0) from None
