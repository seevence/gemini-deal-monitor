"""Feed fetching and entry text extraction."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import feedparser
import requests
from bs4 import BeautifulSoup

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0 Safari/537.36 gemini-deal-monitor/1.0"
)
REQUEST_TIMEOUT_SECONDS = 20
RETRY_DELAY_SECONDS = 1.5
SUMMARY_LIMIT = 1000


def fetch_feed(url: str, retries: int = 1) -> bytes:
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        try:
            response = requests.get(url, timeout=REQUEST_TIMEOUT_SECONDS, headers={"User-Agent": USER_AGENT})
            response.raise_for_status()
            return response.content
        except requests.RequestException as exc:
            last_exc = exc
            if attempt < retries:
                time.sleep(RETRY_DELAY_SECONDS)
    raise RuntimeError(f"feed fetch failed after {retries + 1} attempts: {url}") from last_exc


def parse_entries(content: bytes) -> list:
    feed = feedparser.parse(content)
    head = content[:500].lower()
    if not feed.entries and (feed.bozo or b"<html" in head):
        reason = getattr(feed, "bozo_exception", "empty or invalid feed")
        raise ValueError(f"not a usable feed: {reason}")
    return feed.entries


def entry_text(entry) -> str:
    title = entry.get("title", "") or ""
    summary = entry.get("summary", entry.get("description", "")) or ""
    if "<" in summary:
        plain = BeautifulSoup(summary, "html.parser").get_text(" ", strip=True)
    else:
        plain = summary
    return f"{title} {plain}"[:SUMMARY_LIMIT]


def entry_published_ts(entry) -> float:
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if parsed:
        return datetime(*parsed[:6], tzinfo=timezone.utc).timestamp()
    raw = entry.get("published") or entry.get("updated") or ""
    if raw:
        try:
            published = parsedate_to_datetime(raw)
        except (TypeError, ValueError):
            return 0.0
        return published.timestamp() if published else 0.0
    return 0.0


def entry_media(entry) -> str:
    source = entry.get("source")
    return getattr(source, "title", "") if source else ""