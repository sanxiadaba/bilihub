"""把三个旧项目的本地数据搬到 BiliHub 的统一 data/ 目录。

只复制，不删除旧目录；已存在的目标默认跳过（幂等），--force 才覆盖。
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

LEGACY_ARCHIVE = ROOT.parent / "bilibili-comment-danmaku-tool"
LEGACY_HOT = ROOT.parent / "bilibili-hot100"

COPY_ITEMS: list[tuple[str, str, bool]] = [
    ("data/cookie.txt", "cookie.txt", False),
    ("data/bilibili_backoff_state.json", "bilibili_backoff_state.json", False),
    ("data/bilibili_backoff_state.json.lock", "bilibili_backoff_state.json.lock", False),
    ("data/wbi_mixin_key.json", "wbi_mixin_key.json", False),
    ("data/databases", "databases", True),
    ("data/exports", "exports", True),
    ("data/space_cache", "space_cache", True),
]

HOT_ITEMS: list[tuple[str, str, bool]] = [
    ("data/snapshot.json", "snapshot.json", False),
    ("data/images", "images", True),
]


def copy_item(source: Path, target: Path, is_dir: bool, force: bool) -> dict:
    if not source.exists():
        return {"source": str(source), "status": "missing"}
    if target.exists() and not force:
        return {"source": str(source), "target": str(target), "status": "skipped"}
    target.parent.mkdir(parents=True, exist_ok=True)
    if is_dir:
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(source, target)
    else:
        shutil.copy2(source, target)
    return {"source": str(source), "target": str(target), "status": "copied"}


def migrate_legacy_database(target_data: Path) -> dict:
    """旧单文件库 -> 每视频一库；由保留模块自己处理 schema 与缩水保护。"""
    legacy = LEGACY_ARCHIVE / "data" / "comment_danmaku.db"
    if not legacy.is_file():
        return {"status": "missing"}
    from legacy_migration import migrate_legacy_database as do_migrate

    return {"status": "done", **do_migrate(legacy, target_data / "databases", retire=False)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="迁移旧项目数据到统一 data/")
    parser.add_argument("--data-dir", default=str(ROOT / "data"))
    parser.add_argument("--force", action="store_true", help="覆盖已存在的目标文件")
    args = parser.parse_args(argv)
    data = Path(args.data_dir).expanduser().resolve()
    data.mkdir(parents=True, exist_ok=True)

    report: dict = {"archive": [], "hot": [], "legacy_database": {}}
    for rel_src, rel_dst, is_dir in COPY_ITEMS:
        report["archive"].append(
            copy_item(LEGACY_ARCHIVE / rel_src, data / rel_dst, is_dir, args.force)
        )
    report["legacy_database"] = migrate_legacy_database(data)
    for rel_src, rel_dst, is_dir in HOT_ITEMS:
        report["hot"].append(copy_item(LEGACY_HOT / rel_src, data / rel_dst, is_dir, args.force))

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
