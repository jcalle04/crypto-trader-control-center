from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional

import feedparser
import requests


@dataclass
class NewsItem:
    source: str
    title: str
    url: str
    published_at: datetime
    summary: str
    raw: dict[str, Any]


class RssNewsFetcher:
    def __init__(self, feed_urls: list[str], timeout_seconds: int = 10) -> None:
        self.feed_urls = feed_urls
        self.timeout_seconds = timeout_seconds

    def fetch(self) -> list[NewsItem]:
        out: list[NewsItem] = []
        for url in self.feed_urls:
            parsed = feedparser.parse(url)
            source = parsed.feed.get("title", url)
            for entry in parsed.entries[:80]:
                published = self._extract_published(entry)
                out.append(
                    NewsItem(
                        source=source,
                        title=str(entry.get("title", "")).strip(),
                        url=str(entry.get("link", "")).strip(),
                        published_at=published,
                        summary=str(entry.get("summary", "")).strip(),
                        raw={"feed": url, "entry": dict(entry)},
                    )
                )
        return out

    def fetch_fear_greed(self) -> Optional[dict[str, Any]]:
        # Optional market sentiment source.
        # Docs: https://alternative.me/crypto/fear-and-greed-index/
        try:
            resp = requests.get("https://api.alternative.me/fng/?limit=1", timeout=self.timeout_seconds)
            resp.raise_for_status()
            payload = resp.json()
            data = (payload.get("data") or [{}])[0]
            return {
                "value": int(data.get("value", 0)),
                "value_classification": data.get("value_classification", ""),
                "timestamp": data.get("timestamp", ""),
            }
        except Exception:
            return None

    @staticmethod
    def _extract_published(entry: Any) -> datetime:
        if getattr(entry, "published_parsed", None):
            t = entry.published_parsed
            return datetime(t.tm_year, t.tm_mon, t.tm_mday, t.tm_hour, t.tm_min, t.tm_sec, tzinfo=timezone.utc)
        return datetime.now(tz=timezone.utc)
