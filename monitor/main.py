"""Monitor pipeline entrypoint."""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from .clustering import ClusterRules, cluster_items, load_cluster_rules
from .diffing import change_signal, normalize_lines, page_hash
from .feeds import (
    entry_media,
    entry_published_ts,
    entry_text,
    extract_duration,
    fetch_feed,
    parse_entries,
)
from .filtering import KeywordRules, entry_id, is_blocked_media, is_relevant, load_keyword_rules
from .notify import build_email, send_email, smtp_config_from_env
from .pages import capture_pages
from .state import load_state, mark_seen, save_state, seen_first_seen

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
STATE_PATH = ROOT / "state" / "state.json"
MAX_EMAIL_ITEMS = 40
EMAIL_TZ = timezone(timedelta(hours=8))
TITLE_NOISE_RE = re.compile(r"[\W_]+", re.UNICODE)
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"

log = logging.getLogger("monitor")


def load_config(name: str) -> dict:
    return json.loads((CONFIG_DIR / name).read_text(encoding="utf-8"))


def normalize_link(link: str) -> str:
    if not link:
        return ""
    parts = urlsplit(link)
    return f"{parts.netloc.lower()}{parts.path}".rstrip("/")


def normalize_title(title: str) -> str:
    return TITLE_NOISE_RE.sub("", title.lower())


def format_published(ts: float) -> str:
    if not ts:
        return ""
    return datetime.fromtimestamp(ts, tz=EMAIL_TZ).strftime("%m-%d %H:%M")


def dedupe_items(items: list[dict]) -> list[dict]:
    seen_links: set[str] = set()
    seen_titles: set[str] = set()
    result: list[dict] = []
    for item in items:
        link_key = normalize_link(item.get("link", ""))
        title_key = normalize_title(item.get("title", ""))
        if (link_key and link_key in seen_links) or (title_key and title_key in seen_titles):
            continue
        if link_key:
            seen_links.add(link_key)
        if title_key:
            seen_titles.add(title_key)
        result.append(item)
    return result


def select_email_items(items: list[dict], rules: ClusterRules) -> list[dict]:
    ordered = sorted(items, key=lambda item: item.get("published_ts", 0.0), reverse=True)
    deduped = dedupe_items(ordered)
    clustered = cluster_items(deduped, rules)
    return clustered[:MAX_EMAIL_ITEMS]


def collect_feed_items(
    sources: list[dict], state: dict, rules: KeywordRules, window_days: int
) -> tuple[list[dict], int]:
    feed_items: list[dict] = []
    fetch_ok = 0
    now_ts = datetime.now(timezone.utc).timestamp()
    cutoff_ts = now_ts - window_days * 86400
    for source in sources:
        source_key = source["source_key"]
        try:
            entries = parse_entries(fetch_feed(source["url"]))[: int(source.get("limit", 60))]
        except Exception as exc:  # one source failing must not stop the run
            log.warning("[feed] %s failed: %s", source_key, exc)
            continue
        fetch_ok += 1
        first_seen_map = seen_first_seen(state, source_key)
        first_encounter = source_key not in state["feeds"]
        fallback_media = source["name"].split(":")[0].strip()
        reported_ids: list[str] = []
        for entry in entries:
            item_id = entry_id(entry)
            published_ts = entry_published_ts(entry)
            if published_ts and published_ts < cutoff_ts:
                continue
            media = entry_media(entry) or fallback_media
            if is_blocked_media(media, rules):
                continue
            text = entry_text(entry)
            relevant, hits = is_relevant(text, rules)
            if not relevant:
                continue
            is_new = item_id not in first_seen_map
            first_seen_ts = now_ts if is_new else first_seen_map[item_id]
            reported_ids.append(item_id)
            feed_items.append(
                {
                    "source_key": source_key,
                    "source_name": source["name"],
                    "media": media,
                    "title": entry.get("title", "") or "(untitled)",
                    "link": entry.get("link", ""),
                    "published_ts": published_ts,
                    "published_display": format_published(published_ts),
                    "first_seen_ts": first_seen_ts,
                    "is_new": is_new,
                    "age_days": max((now_ts - first_seen_ts) / 86400, 0.0) if first_seen_ts else 0.0,
                    "duration": extract_duration(text),
                    "hits": hits,
                }
            )
        mark_seen(state, source_key, reported_ids, now_ts)
        log.info(
            "[feed] %s: fetched=%d relevant=%d mode=%s",
            source_key,
            len(entries),
            len(reported_ids),
            "startup" if first_encounter else "daily",
        )
    return feed_items, fetch_ok


def collect_page_changes(page_configs: list[dict], state: dict, rules: KeywordRules) -> tuple[list[dict], int]:
    changes: list[dict] = []
    pages_ok = 0
    try:
        captures = capture_pages(page_configs)
    except Exception as exc:  # browser launch failure is non-fatal
        log.warning("[page] browser capture failed entirely: %s", exc)
        return changes, 0
    for config in page_configs:
        page_key = config["page_key"]
        text = captures.get(page_key)
        if not text:
            continue
        pages_ok += 1
        lines = normalize_lines(text)
        new_digest = page_hash(lines)
        previous = state["pages"].get(page_key)
        state["pages"][page_key] = {
            "hash": new_digest,
            "lines": lines,
            "captured_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        if previous is None:
            log.info("[page] %s baseline captured (%d lines)", page_key, len(lines))
            continue
        if previous.get("hash") == new_digest:
            continue
        should_notify, diff_lines = change_signal(
            previous.get("lines", []), lines, rules.watch_terms, config.get("interest_terms")
        )
        if should_notify:
            changes.append({"page_key": page_key, "name": config["name"], "url": config["url"], "diff": diff_lines})
            log.info("[page] %s changed and alerted", page_key)
        else:
            log.info("[page] %s changed below alert threshold, baseline updated", page_key)
    return changes, pages_ok


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)

    parser = argparse.ArgumentParser(description="Monitor Google AI Pro deals and page changes.")
    parser.add_argument("--dry-run", action="store_true", help="print email instead of sending; state is not saved")
    parser.add_argument("--skip-pages", action="store_true", help="skip headless-browser page capture")
    args = parser.parse_args(argv)

    rules = load_keyword_rules(CONFIG_DIR / "keywords.json")
    cluster_rules = load_cluster_rules(CONFIG_DIR / "clustering.json")
    sources_config = load_config("sources.json")
    sources = sources_config["feeds"]
    window_days = int(sources_config.get("window_days", 30))
    page_configs = load_config("pages.json")["pages"]
    state = load_state(STATE_PATH)

    feed_items, feeds_ok = collect_feed_items(sources, state, rules, window_days)
    raw_count = len(feed_items)
    feed_items = select_email_items(feed_items, cluster_rules)
    new_count = sum(1 for item in feed_items if item.get("is_new"))
    if args.skip_pages:
        page_changes, pages_ok = [], 0
        log.info("[page] skipped by --skip-pages")
    else:
        page_changes, pages_ok = collect_page_changes(page_configs, state, rules)

    pages_total = 0 if args.skip_pages else len(page_configs)
    stats = {
        "feeds_ok": feeds_ok,
        "feeds_total": len(sources),
        "pages_ok": pages_ok,
        "pages_total": pages_total,
        "window_days": window_days,
        "raw_count": raw_count,
        "new_count": new_count,
    }
    log.info(
        "[summary] feeds_ok=%d/%d pages_ok=%d/%d raw_items=%d email_items=%d new_items=%d "
        "page_changes=%d window_days=%d",
        feeds_ok,
        len(sources),
        pages_ok,
        pages_total,
        raw_count,
        len(feed_items),
        new_count,
        len(page_changes),
        window_days,
    )

    if feeds_ok == 0 and (args.skip_pages or pages_ok == 0):
        log.error("no source reachable; aborting without notification")
        return 2

    if not feed_items and not page_changes:
        save_state(STATE_PATH, state)
        log.info("no active items; state saved")
        return 0

    subject, html_body, text_body = build_email(feed_items, page_changes, stats)
    if args.dry_run:
        print(text_body)
        log.info("dry run: email not sent, state not saved")
        return 0

    smtp_config = smtp_config_from_env()
    if smtp_config is None:
        log.error("SMTP not configured; email skipped and state not saved (exit 3)")
        return 3

    try:
        send_email(smtp_config, subject, html_body, text_body)
    except Exception as exc:  # delivery errors are reported by exit code for workflow visibility
        log.error("email delivery failed: %s", exc)
        return 1
    save_state(STATE_PATH, state)
    log.info("email sent: %s", subject)
    return 0


if __name__ == "__main__":
    sys.exit(main())