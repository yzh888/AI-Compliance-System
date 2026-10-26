"""
RegulatoryFeed: the Government Regulatory API actor in Figure Gu.

The prototype serves bulletins from backend/data/regulatory_feed.json. A source
listed in `offline_sources` behaves as unreachable, so the demo can show the
Unreachable -> Suspended path (UC P01 A1). Replace HttpRegulatoryFeed's body to
poll a real endpoint such as the Federal Register of Legislation.
"""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from datetime import datetime
from pathlib import Path
from typing import Any

from ..config import DATA_DIR


class SourceUnreachable(Exception):
    pass


class RegulatoryFeed(ABC):
    @abstractmethod
    async def fetch_updates(self, source_id: str, since: datetime | None) -> list[dict[str, Any]]:
        """Return raw bulletins: {id, published, title, text, url}."""


class FileRegulatoryFeed(RegulatoryFeed):
    def __init__(self, path: Path = DATA_DIR / "regulatory_feed.json"):
        self.path = path
        self.offline_sources: set[str] = set()

    async def fetch_updates(self, source_id: str, since: datetime | None) -> list[dict[str, Any]]:
        if source_id in self.offline_sources:
            raise SourceUnreachable(f"{source_id}: connection timed out")
        feed = json.loads(self.path.read_text(encoding="utf-8"))
        items = feed.get(source_id)
        if items is None:
            raise SourceUnreachable(f"{source_id}: unknown source")
        if since is None:
            return items
        return [i for i in items if datetime.fromisoformat(i["published"]) > since.replace(tzinfo=None)]


# TODO(Zihao): optional HttpRegulatoryFeed polling one real regulator RSS feed.
regulatory_feed = FileRegulatoryFeed()
