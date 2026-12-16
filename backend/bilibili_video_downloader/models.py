"""下载结果。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class DownloadResult:
    url: str
    files: list[Path] = field(default_factory=list)
    downloaded_entries: int = 0

    def to_dict(self) -> dict:
        return {
            "url": self.url,
            "files": [str(p) for p in self.files],
            "downloaded_entries": self.downloaded_entries,
        }
