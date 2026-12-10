"""Monitor pipeline entrypoint."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

from .diffing import change_signal, normalize_lines, page_hash
from .feeds import entry_published, entry_text, fetch_feed, parse_entries
from .filtering import KeywordRules, entry_id, is_relevant, load_keyword_rules
from .notify import build_email, send_email, smtp_config_from_env
from .pages import capture_pages
from .state import load_state, mark_seen, save_state, seen_ids

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
STATE_PATH = ROOT / "state" / "state.json"
STARTUP_ITEMS_PER_SOURCE = 5
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"

log = logging.getLogger("monitor")


def load_config(name: str) -> dict:
    return json.loads((CONFIG_DIR / name).read_text(encoding="utf-8"))


def collect_feed_items(sources: list[dict], state: dict, rules: KeywordRules) -> tuple[list[dict], int]:
    feed_items: list[dict] = []
    fetch_ok = 0
    for source in sources:
        source_key = source["source_key"]
        try:
            entries = parse_entries(fetch_feed(source["url"]))[: int(source.get("limit", 60))]
        except Exception as exc:  # one source failing must not stop the run
            log.warning("[feed] %s failed: %s", source_key, exc)
            continue
        fetch_ok += 1
        previously_seen = seen_ids(state, source_key)
        first_encounter = source_key not in state["feeds"]
        new_ids: list[str] = []
        relevant_items: list[dict] = []
        for entry in entries:
            item_id = entry_id(entry)
            if item_id in previously_seen:
                continue
            relevant, hits = is_relevant(entry_text(entry), rules)
            if not relevant:
                continue
            new_ids.append(item_id)
            relevant_items.append(
                {
                    "source_key": source_key,
                    "source_name": source["name"],
                    "title": entry.get("title", "") or "(untitled)",
                    "link": entry.get("link", ""),
                    "published": entry_published(entry),
                    "hits": hits,
                    "startup": first_encounter,
                }
            )
        mark_seen(state, source_key, new_ids)
        if first_encounter:
            relevant_items = relevant_items[:STARTUP_ITEMS_PER_SOURCE]
        feed_items.extend(relevant_items)
        log.info(
            "[feed] %s: fetched=%d relevant=%d mode=%s",
            source_key,
            len(entries),
            len(new_ids),
            "startup" if first_encounter else "incremental",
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
        should_notify, diff_lines = change_signal(previous.get("lines", []), lines, rules.watch_terms)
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
    sources = load_config("sources.json")["feeds"]
    page_configs = load_config("pages.json")["pages"]
    state = load_state(STATE_PATH)

    feed_items, feeds_ok = collect_feed_items(sources, state, rules)
    if args.skip_pages:
        page_changes, pages_ok = [], 0
        log.info("[page] skipped by --skip-pages")
    else:
        page_changes, pages_ok = collect_page_changes(page_configs, state, rules)

    log.info(
        "[summary] feeds_ok=%d/%d pages_ok=%d/%d new_items=%d page_changes=%d",
        feeds_ok,
        len(sources),
        pages_ok,
        0 if args.skip_pages else len(page_configs),
        len(feed_items),
        len(page_changes),
    )

    if feeds_ok == 0 and (args.skip_pages or pages_ok == 0):
        log.error("no source reachable; aborting without notification")
        return 2

    if not feed_items and not page_changes:
        save_state(STATE_PATH, state)
        log.info("no new relevant items; state saved")
        return 0

    subject, html_body, text_body = build_email(feed_items, page_changes)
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