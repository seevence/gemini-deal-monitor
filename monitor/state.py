"""Persistent monitor state: first-seen feed entries and page baselines."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger(__name__)

SEEN_LIMIT = 300


def _empty_state() -> dict:
    return {"version": 1, "feeds": {}, "pages": {}}


def _migrate_seen(bucket: dict) -> None:
    seen = bucket.get("seen", {})
    if isinstance(seen, list):
        bucket["seen"] = {entry: 0.0 for entry in seen}


def load_state(path: Path) -> dict:
    if not path.exists():
        return _empty_state()
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        log.warning("failed to load state, starting fresh: %s", exc)
        return _empty_state()
    state.setdefault("version", 1)
    state.setdefault("feeds", {})
    state.setdefault("pages", {})
    for bucket in state["feeds"].values():
        _migrate_seen(bucket)
    return state


def seen_first_seen(state: dict, source_key: str) -> dict[str, float]:
    return dict(state["feeds"].get(source_key, {}).get("seen", {}))


def seen_ids(state: dict, source_key: str) -> set[str]:
    return set(seen_first_seen(state, source_key))


def mark_seen(state: dict, source_key: str, ids: list[str], now_ts: float) -> None:
    bucket = state["feeds"].setdefault(source_key, {"seen": {}, "last_run_at": None})
    _migrate_seen(bucket)
    seen = bucket["seen"]
    for item_id in ids:
        seen.setdefault(item_id, now_ts)
    if len(seen) > SEEN_LIMIT:
        ordered = sorted(seen.items(), key=lambda pair: pair[1])
        bucket["seen"] = dict(ordered[-SEEN_LIMIT:])
    bucket["last_run_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")


def save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp_path.replace(path)