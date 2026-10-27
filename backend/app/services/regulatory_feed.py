"""
RegulatoryFeed: the Government Regulatory API actor in Figure Gu.

The prototype serves bulletins from backend/data/regulatory_feed.json. A source
listed in `offline_sources` behaves as unreachable, so the demo can show the
Unreachable -> Suspended path (UC P01 A1). Setting REGULATORY_RSS switches
chosen sources to a real regulator RSS/Atom feed (HttpRegulatoryFeed).
"""

from __future__ import annotations

import json
import os
import re
import xml.etree.ElementTree as ET
from abc import ABC, abstractmethod
from datetime import datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

import httpx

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


class HttpRegulatoryFeed(RegulatoryFeed):
    """Polls real regulator RSS/Atom feeds for the sources given in `rss_urls`.

    Other sources are served by `fallback` (the demo file), so one real feed can
    run next to the curated demo bulletins. A network or parse error raises
    SourceUnreachable, which drives the same Unreachable -> Suspended path.
    """

    def __init__(self, rss_urls: dict[str, str], fallback: FileRegulatoryFeed, timeout_s: float = 10,
                 transport: httpx.AsyncBaseTransport | None = None):
        self.rss_urls = rss_urls
        self.fallback = fallback
        self.offline_sources = fallback.offline_sources  # the demo outage switch still works
        self.timeout_s = timeout_s
        self.transport = transport

    async def fetch_updates(self, source_id: str, since: datetime | None) -> list[dict[str, Any]]:
        url = self.rss_urls.get(source_id)
        if url is None or source_id in self.offline_sources:
            return await self.fallback.fetch_updates(source_id, since)
        try:
            async with httpx.AsyncClient(timeout=self.timeout_s, follow_redirects=True, transport=self.transport,
                                         headers={"User-Agent": "AI-Compliance-Policy-Agent/0.1"}) as client:
                resp = await client.get(url)
                resp.raise_for_status()
            items = parse_feed(resp.text, url)
        except (httpx.HTTPError, ET.ParseError) as exc:
            raise SourceUnreachable(f"{source_id}: {type(exc).__name__}: {exc}") from exc
        if since is not None:
            items = [i for i in items if datetime.fromisoformat(i["published"]) > since.replace(tzinfo=None)]
        return items


def parse_feed(xml_text: str, feed_url: str) -> list[dict[str, Any]]:
    """RSS 2.0 or Atom -> bulletins {id, published, title, text, url}."""
    root = ET.fromstring(xml_text)
    atom = "{http://www.w3.org/2005/Atom}"
    entries = root.findall(".//item") or root.findall(f".//{atom}entry")
    bulletins = []
    for e in entries[:20]:
        def text(*tags: str) -> str:
            for tag in tags:
                node = e.find(tag)
                if node is not None and (node.text or "").strip():
                    return node.text.strip()
            return ""
        link = text("link")
        if not link:
            node = e.find(f"{atom}link")
            link = node.get("href", "") if node is not None else ""
        published = text("pubDate", f"{atom}updated", f"{atom}published")
        try:
            when = parsedate_to_datetime(published) if "," in published else datetime.fromisoformat(published)
        except (TypeError, ValueError):
            when = datetime.now()
        body = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text("description", f"{atom}summary", f"{atom}content")))
        bulletins.append({"id": text("guid", f"{atom}id") or link or text("title", f"{atom}title"),
                          "published": when.replace(tzinfo=None).isoformat(timespec="seconds"),
                          "title": text("title", f"{atom}title"), "text": body.strip(),
                          "url": link or feed_url})
    return bulletins


def build_feed() -> RegulatoryFeed:
    """REGULATORY_RSS="oaic=https://...,fwc=https://..." switches those sources to live feeds.

    Empty by default, so the Week 13 demo never depends on the internet.
    """
    file_feed = FileRegulatoryFeed()
    pairs = [p.split("=", 1) for p in os.getenv("REGULATORY_RSS", "").split(",") if "=" in p]
    urls = {k.strip(): v.strip() for k, v in pairs if v.strip()}
    return HttpRegulatoryFeed(urls, file_feed) if urls else file_feed


regulatory_feed = build_feed()
