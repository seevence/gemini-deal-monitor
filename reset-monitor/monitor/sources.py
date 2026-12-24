"""Fetch and normalize quota-reset signals from X and tracker fallbacks."""

from __future__ import annotations

import html
import json
import logging
import re
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import requests
from bs4 import BeautifulSoup

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36 codex-agy-reset-monitor/1.0"
)
REQUEST_TIMEOUT_SECONDS = 12
STATUS_ID_RE = re.compile(r"/status/(\d+)")
NEXT_DATA_RE = re.compile(r'<script[^>]+id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.DOTALL)
SEED_RE = re.compile(r'data-seed="([^"]+)"')
TWEET_ID_RE = re.compile(r"^\d{5,25}$")
HANDLE_RE = re.compile(r"^[A-Za-z0-9_]{1,30}$")
CODEX_HANDLES = frozenset({"thsottiaux"})
AGY_HANDLES = frozenset({"_mohansolo", "antigravity"})
MAX_TEXT_LENGTH = 2000
LIMITDIGEST_LINK_RE = re.compile(r"x\.com/_mohansolo/status/(\d+)")
LIMITDIGEST_DATE_RE = re.compile(r"([A-Z][a-z]{2})\s+(\d{1,2})\s+(\d{1,2}):(\d{2})\s*([AP]M)\s*ET")
MONTHS = {month: index for index, month in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], start=1
)}

log = logging.getLogger("monitor.sources")


def _iso_to_ts(value: str) -> float:
    if not value:
        return 0.0
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def _tweet_created_ts(value: str) -> float:
    if not value:
        return 0.0
    try:
        return datetime.strptime(value, "%a %b %d %H:%M:%S %z %Y").timestamp()
    except ValueError:
        return 0.0


def _strip_html(text: str) -> str:
    return BeautifulSoup(text or "", "html.parser").get_text(" ", strip=True)


def _canonical_tweet_url(handle: str, tweet_id: str) -> str:
    return f"https://x.com/{handle}/status/{tweet_id}"


def _valid_handle(handle: str, allowed: frozenset[str]) -> str:
    lowered = (handle or "").strip().lower()
    return lowered if lowered in allowed else ""


def _item(
    item_id: str,
    text: str,
    url: str,
    published_ts: float,
    hint_kind: str = "",
) -> dict:
    cleaned = " ".join((text or "").split())[:MAX_TEXT_LENGTH]
    return {
        "id": item_id,
        "text": cleaned,
        "url": url,
        "published_ts": published_ts,
        "hint_kind": hint_kind,
    }


def _walk_tweets(node: Any, found: list[dict]) -> None:
    if isinstance(node, dict):
        if node.get("id_str") and (node.get("full_text") or node.get("text")) and node.get("created_at"):
            found.append(node)
        for value in node.values():
            _walk_tweets(value, found)
    elif isinstance(node, list):
        for value in node:
            _walk_tweets(value, found)


def parse_x_syndication(page_html: str, handle: str) -> list[dict]:
    match = NEXT_DATA_RE.search(page_html or "")
    if not match:
        raise ValueError("no __NEXT_DATA__ found in X timeline page")
    data = json.loads(match.group(1))
    tweets: list[dict] = []
    _walk_tweets(data, tweets)
    items: list[dict] = []
    seen: set[str] = set()
    for tweet in tweets:
        tweet_id = str(tweet.get("id_str") or "")
        if not TWEET_ID_RE.match(tweet_id) or tweet_id in seen:
            continue
        text = tweet.get("full_text") or tweet.get("text") or ""
        if text.startswith("RT @") or tweet.get("retweeted_status_result"):
            continue
        seen.add(tweet_id)
        screen_name = _valid_handle(
            (tweet.get("user") or {}).get("screen_name") or handle,
            CODEX_HANDLES | AGY_HANDLES,
        )
        if not screen_name:
            continue
        items.append(
            _item(
                tweet_id,
                text,
                _canonical_tweet_url(screen_name, tweet_id),
                _tweet_created_ts(tweet.get("created_at") or ""),
            )
        )
    return items


def parse_xcancel_rss(xml_text: str, handle: str) -> list[dict]:
    root = ET.fromstring(xml_text)
    items: list[dict] = []
    for node in root.iter("item"):
        title = (node.findtext("title") or "").strip()
        link = (node.findtext("link") or "").strip()
        guid = (node.findtext("guid") or "").strip()
        description = _strip_html(node.findtext("description") or "")
        if title.startswith("RT by @") or title.startswith("RT @"):
            continue
        text = title or description
        if not text:
            continue
        match = STATUS_ID_RE.search(link) or STATUS_ID_RE.search(guid)
        if not match or not TWEET_ID_RE.match(match.group(1)):
            continue
        tweet_id = match.group(1)
        if not HANDLE_RE.match(handle or ""):
            continue
        url = _canonical_tweet_url(handle, tweet_id)
        published_ts = 0.0
        raw_date = node.findtext("pubDate") or ""
        if raw_date:
            try:
                published_ts = parsedate_to_datetime(raw_date).timestamp()
            except (TypeError, ValueError):
                published_ts = 0.0
        items.append(_item(tweet_id, text, url, published_ts))
    return items


def parse_codexreset_live_api(data: dict) -> list[dict]:
    items: list[dict] = []
    for row in data.get("tweets", []):
        text = row.get("text") or ""
        tweet_id = str(row.get("id") or "")
        if not text or not TWEET_ID_RE.match(tweet_id):
            continue
        items.append(
            _item(
                tweet_id,
                text,
                _canonical_tweet_url("thsottiaux", tweet_id),
                _iso_to_ts(row.get("at") or row.get("created_at") or ""),
            )
        )
    return items


def parse_agyreset_status_api(data: dict) -> list[dict]:
    items: list[dict] = []
    for row in data.get("events", []):
        text = row.get("text") or ""
        source = row.get("source") or {}
        tweet_id = str(source.get("postId") or "")
        if not text or not TWEET_ID_RE.match(tweet_id):
            continue
        handle = _valid_handle(
            ((source.get("author") or {}).get("handle") if isinstance(source.get("author"), dict) else "")
            or source.get("handle")
            or "_mohansolo",
            AGY_HANDLES,
        )
        if not handle:
            continue
        items.append(
            _item(
                tweet_id,
                text,
                _canonical_tweet_url(handle, tweet_id),
                _iso_to_ts(row.get("announcedAt") or ""),
                hint_kind=str(row.get("kind") or ""),
            )
        )
    return items


def parse_gemini_resets_api(data: dict) -> list[dict]:
    items: list[dict] = []
    for row in data.get("data", []):
        text = row.get("text") or ""
        tweet_id = str(row.get("id") or "")
        if not text or not TWEET_ID_RE.match(tweet_id):
            continue
        source = row.get("source") or {}
        raw_handle = source.get("author")
        handle = _valid_handle(raw_handle if isinstance(raw_handle, str) else "", AGY_HANDLES)
        if not handle:
            continue
        items.append(
            _item(
                tweet_id,
                text,
                _canonical_tweet_url(handle, tweet_id),
                _iso_to_ts(row.get("announced_at") or ""),
                hint_kind=str(row.get("kind") or ""),
            )
        )
    return items


def parse_codexreset_api(data: dict) -> list[dict]:
    items: list[dict] = []
    for row in data.get("items", []):
        text = row.get("text") or row.get("summary") or ""
        tweet_id = str(row.get("id") or "")
        if not text or not TWEET_ID_RE.match(tweet_id):
            continue
        items.append(
            _item(
                tweet_id,
                text,
                _canonical_tweet_url("thsottiaux", tweet_id),
                _iso_to_ts(row.get("published_at") or row.get("announced_at") or ""),
                hint_kind=str(row.get("kind") or ""),
            )
        )
    return items


def parse_antigravityreset_page(page_html: str) -> list[dict]:
    match = SEED_RE.search(page_html or "")
    if not match:
        raise ValueError("no data-seed found in antigravityreset page")
    seed = json.loads(html.unescape(match.group(1)))
    items: list[dict] = []
    for row in seed.get("events", []):
        text = row.get("text") or ""
        if not text:
            continue
        tweet_id = str(row.get("id") or "")
        handle = _valid_handle(row.get("handle") or "_mohansolo", AGY_HANDLES)
        if not text or not TWEET_ID_RE.match(tweet_id) or not handle:
            continue
        items.append(
            _item(
                tweet_id,
                text,
                _canonical_tweet_url(handle, tweet_id),
                _iso_to_ts(row.get("at") or ""),
                hint_kind=str(row.get("kind") or ""),
            )
        )
    return items


def _parse_et_timestamp(month_name: str, day: int, hour: int, minute: int, ampm: str) -> float:
    month = MONTHS.get(month_name)
    if not month:
        return 0.0
    hour_24 = hour % 12 + (12 if ampm.upper() == "PM" else 0)
    et = timezone(timedelta(hours=-5))
    now = datetime.now(timezone.utc)
    try:
        stamp = datetime(now.year, month, day, hour_24, minute, tzinfo=et)
    except ValueError:
        return 0.0
    if stamp.timestamp() > now.timestamp() + 86400:
        try:
            stamp = datetime(now.year - 1, month, day, hour_24, minute, tzinfo=et)
        except ValueError:
            return 0.0
    return stamp.timestamp()


def parse_limitdigest_page(page_html: str) -> list[dict]:
    soup = BeautifulSoup(page_html or "", "html.parser")
    items: list[dict] = []
    seen: set[str] = set()
    for link in soup.find_all("a", href=LIMITDIGEST_LINK_RE):
        match = LIMITDIGEST_LINK_RE.search(link.get("href", ""))
        row = link.find_parent("tr")
        if not match or row is None:
            continue
        tweet_id = match.group(1)
        if tweet_id in seen or not TWEET_ID_RE.match(tweet_id):
            continue
        row_text = row.get_text(" ", strip=True)
        date_match = LIMITDIGEST_DATE_RE.search(row_text)
        if not date_match:
            continue
        seen.add(tweet_id)
        published_ts = _parse_et_timestamp(
            date_match.group(1),
            int(date_match.group(2)),
            int(date_match.group(3)),
            int(date_match.group(4)),
            date_match.group(5),
        )
        items.append(
            _item(
                tweet_id,
                row_text[date_match.end() :].strip(),
                f"https://x.com/_mohansolo/status/{tweet_id}",
                published_ts,
                hint_kind="reset",
            )
        )
    return items


def _source_url(source: dict) -> str:
    url = source.get("url") or ""
    if not url.startswith("https://"):
        raise ValueError(f"refusing non-https source url: {url}")
    return url


def fetch_source(source: dict) -> list[dict]:
    source_type = source["type"]
    headers = {"User-Agent": USER_AGENT}
    if source_type == "x_syndication":
        handle = source["handle"]
        if not HANDLE_RE.match(handle):
            raise ValueError(f"invalid handle: {handle}")
        url = f"https://syndication.twitter.com/srv/timeline-profile/screen-name/{handle}"
        response = requests.get(url, headers=headers, timeout=REQUEST_TIMEOUT_SECONDS)
        response.raise_for_status()
        parsed = parse_x_syndication(response.text, handle)
    elif source_type == "x_xcancel_rss":
        handle = source["handle"]
        if not HANDLE_RE.match(handle):
            raise ValueError(f"invalid handle: {handle}")
        url = f"https://xcancel.com/{handle}/rss"
        response = requests.get(url, headers=headers, timeout=REQUEST_TIMEOUT_SECONDS)
        response.raise_for_status()
        parsed = parse_xcancel_rss(response.text, handle)
    elif source_type == "codexreset_live_api":
        response = requests.get(
            _source_url(source), headers={**headers, "Accept": "application/json"}, timeout=REQUEST_TIMEOUT_SECONDS
        )
        response.raise_for_status()
        parsed = parse_codexreset_live_api(response.json())
    elif source_type == "agyreset_status_api":
        response = requests.get(
            _source_url(source), headers={**headers, "Accept": "application/json"}, timeout=REQUEST_TIMEOUT_SECONDS
        )
        response.raise_for_status()
        parsed = parse_agyreset_status_api(response.json())
    elif source_type == "gemini_resets_api":
        response = requests.get(
            _source_url(source), headers={**headers, "Accept": "application/json"}, timeout=REQUEST_TIMEOUT_SECONDS
        )
        response.raise_for_status()
        parsed = parse_gemini_resets_api(response.json())
    elif source_type == "codexreset_api":
        response = requests.get(
            _source_url(source), headers={**headers, "Accept": "application/json"}, timeout=REQUEST_TIMEOUT_SECONDS
        )
        response.raise_for_status()
        parsed = parse_codexreset_api(response.json())
    elif source_type == "antigravityreset_page":
        response = requests.get(_source_url(source), headers=headers, timeout=REQUEST_TIMEOUT_SECONDS)
        response.raise_for_status()
        parsed = parse_antigravityreset_page(response.text)
    elif source_type == "limitdigest_page":
        response = requests.get(_source_url(source), headers=headers, timeout=REQUEST_TIMEOUT_SECONDS)
        response.raise_for_status()
        parsed = parse_limitdigest_page(response.text)
    else:
        raise ValueError(f"unknown source type: {source_type}")
    for item in parsed:
        item["platform"] = source["platform"]
        item["source_key"] = source["key"]
    return parsed


def fetch_all(sources: list[dict]) -> tuple[list[dict], int, int]:
    enabled = [source for source in sources if source.get("enabled", True)]
    items: list[dict] = []
    ok = 0
    if not enabled:
        return items, 0, 0
    with ThreadPoolExecutor(max_workers=min(6, len(enabled))) as pool:
        futures = {pool.submit(fetch_source, source): source for source in enabled}
        for future, source in futures.items():
            try:
                fetched = future.result()
            except Exception as exc:  # one source failing must not stop the run
                log.warning("[source] %s failed: %s", source["key"], exc)
                continue
            ok += 1
            log.info("[source] %s: fetched=%d", source["key"], len(fetched))
            items.extend(fetched)
    return items, ok, len(enabled)
