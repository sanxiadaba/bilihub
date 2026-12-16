"""跨平台后端测试入口：统一设置 sys.path，逐个跑四套 unittest。"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
PYTHONPATH = os.pathsep.join([str(BACKEND), str(ROOT), os.environ.get("PYTHONPATH", "")])

SUITES = [
    ROOT / "tests" / "backend",
    BACKEND / "tests" / "hot",
    BACKEND / "tests" / "download",
    BACKEND / "tests" / "unified",
]


def main() -> int:
    env = dict(os.environ)
    env["PYTHONPATH"] = PYTHONPATH
    env.setdefault("BILIBILI_PRELOAD", "0")
    for directory in SUITES:
        if not directory.is_dir():
            print(f"跳过缺失的测试目录：{directory}")
            continue
        print(f"\n=== {directory.relative_to(ROOT)} ===", flush=True)
        result = subprocess.run(
            [sys.executable, "-B", "-m", "unittest", "discover", "-s", str(directory), "-p", "test_*.py"],
            cwd=str(ROOT),
            env=env,
            check=False,
        )
        if result.returncode != 0:
            return result.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
