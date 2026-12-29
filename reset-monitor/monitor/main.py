"""Monitor pipeline entrypoint for Codex / Antigravity quota resets."""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from pathlib import Path

from .classify import classify_reset
from .notify import build_email, send_email, smtp_config_from_env
from .sources import fetch_all
from .state import is_seen, load_state, mark_seen, save_state, text_hash
from .translate import translate_to_zh

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config" / "sources.json"
STATE_PATH = ROOT / "state" / "state.json"
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
CHANGED_MARKER = ".changed"

log = logging.getLogger("monitor")


def load_config(path: Path = CONFIG_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _save_state(state: dict) -> None:
    save_state(STATE_PATH, state)
    (STATE_PATH.parent / CHANGED_MARKER).write_text(str(time.time()), encoding="utf-8")


def dedupe_items(items: list[dict]) -> list[dict]:
    by_id: dict[tuple[str, str], dict] = {}
    seen_hashes: set[tuple[str, str]] = set()
    result: list[dict] = []
    for item in items:
        id_key = (item.get("platform", ""), str(item.get("id", "")))
        hash_key = (item.get("platform", ""), text_hash(item.get("text", "")))
        existing = by_id.get(id_key)
        if existing is not None:
            if not existing.get("hint_kind") and item.get("hint_kind"):
                existing["hint_kind"] = item["hint_kind"]
            continue
        if hash_key in seen_hashes:
            continue
        by_id[id_key] = item
        seen_hashes.add(hash_key)
        result.append(item)
    return result


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)

    parser = argparse.ArgumentParser(description="Alert on Codex / Antigravity quota resets.")
    parser.add_argument("--dry-run", action="store_true", help="print email instead of sending; state is not saved")
    args = parser.parse_args(argv)

    config = load_config()
    sources = config.get("sources", [])
    state_limit = int(config.get("state_limit", 500))
    grace_seconds = int(config.get("baseline_grace_seconds", 3600))
    state = load_state(STATE_PATH)
    marker = STATE_PATH.parent / CHANGED_MARKER
    if marker.exists():
        marker.unlink()

    raw_items, sources_ok, sources_total = fetch_all(sources)
    log.info("[summary] sources_ok=%d/%d raw_items=%d", sources_ok, sources_total, len(raw_items))
    if sources_ok == 0:
        log.error("no source reachable; aborting without notification")
        return 2

    matched: list[dict] = []
    for item in dedupe_items(raw_items):
        classification = classify_reset(item.get("text", ""), item.get("hint_kind", ""))
        if classification is None:
            continue
        matched.append({**item, "category": classification.category, "reason": classification.reason})

    now_ts = time.time()
    first_run = not state.get("initialized", False)
    baseline_count = 0
    if first_run:
        recent: list[dict] = []
        baseline: list[dict] = []
        for item in matched:
            published_ts = float(item.get("published_ts") or 0.0)
            if published_ts and now_ts - published_ts > grace_seconds:
                baseline.append(item)
            else:
                recent.append(item)
        baseline_count = len(baseline)
        mark_seen(state, baseline, now_ts, state_limit)
        new_items = [item for item in recent if not is_seen(state, item)]
    else:
        new_items = [item for item in matched if not is_seen(state, item)]

    new_items.sort(key=lambda item: float(item.get("published_ts") or 0.0), reverse=True)
    log.info(
        "[summary] matched=%d new_items=%d baseline=%d first_run=%s",
        len(matched),
        len(new_items),
        baseline_count,
        first_run,
    )
    for item in new_items:
        log.info(
            "[alert] %s %s id=%s url=%s",
            item.get("platform"),
            item.get("category"),
            item.get("id"),
            item.get("url"),
        )

    if not new_items:
        if first_run:
            state["initialized"] = True
            if not args.dry_run:
                _save_state(state)
        if args.dry_run:
            for item in matched:
                log.info(
                    "[matched] %s %s %s | %s",
                    item.get("platform"),
                    item.get("category"),
                    item.get("reason"),
                    (item.get("text") or "").replace("\n", " ")[:140],
                )
        log.info("no new reset alerts")
        return 0

    for item in new_items:
        item["translation"] = translate_to_zh(item.get("text", ""))

    subject, html_body, text_body = build_email(new_items)
    if args.dry_run:
        for item in matched:
            log.info(
                "[matched] %s %s %s | %s",
                item.get("platform"),
                item.get("category"),
                item.get("reason"),
                (item.get("text") or "").replace("\n", " ")[:140],
            )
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

    mark_seen(state, new_items, now_ts, state_limit)
    state["initialized"] = True
    _save_state(state)
    log.info("email sent: %s", subject)
    return 0


if __name__ == "__main__":
    sys.exit(main())
