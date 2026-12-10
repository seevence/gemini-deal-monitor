"""Persistent monitor state: seen feed entries and page baselines."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger(__name__)

SEEN_LIMIT = 300


def load_state(path: Path) -> dict:
    if not path.exists():
        return {"version": 1, "feeds": {}, "pages": {}}
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        log.warning("failed to load state, starting fresh: %s", exc)
        return {"version": 1, "feeds": {}, "pages": {}}
    state.setdefault("version", 1)
    state.setdefault("feeds", {})
    state.setdefault("pages", {})
    return state


def seen_ids(state: dict, source_key: str) -> set[str]:
    return set(state["feeds"].get(source_key, {}).get("seen", []))


def mark_seen(state: dict, source_key: str, ids: list[str]) -> None:
    bucket = state["feeds"].setdefault(source_key, {"seen": [], "last_run_at": None})
    merged = list(dict.fromkeys(bucket.get("seen", []) + ids))
    bucket["seen"] = merged[-SEEN_LIMIT:]
    bucket["last_run_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")


def save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp_path.replace(path)