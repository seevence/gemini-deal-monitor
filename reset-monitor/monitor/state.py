"""Persistent seen-state for alert deduplication."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

URL_RE = re.compile(r"https?://\S+")
SPACE_RE = re.compile(r"\s+")


def empty_state() -> dict:
    return {"version": 1, "initialized": False, "seen": {}}


def load_state(path: Path) -> dict:
    if not path.exists():
        return empty_state()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return empty_state()
    if not isinstance(data, dict) or not isinstance(data.get("seen"), dict):
        return empty_state()
    return {
        "version": 1,
        "initialized": bool(data.get("initialized", False)),
        "seen": {str(key): float(value) for key, value in data["seen"].items()},
    }


def save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")


def text_hash(text: str) -> str:
    normalized = SPACE_RE.sub(" ", URL_RE.sub(" ", (text or "").lower())).strip()
    return hashlib.sha1(normalized.encode("utf-8")).hexdigest()[:16]


def item_keys(item: dict) -> list[str]:
    return [f"{item.get('platform', '')}:{item.get('id', '')}"]


def is_seen(state: dict, item: dict) -> bool:
    seen = state["seen"]
    return any(key in seen for key in item_keys(item))


def mark_seen(state: dict, items: list[dict], now_ts: float, limit: int) -> None:
    seen = state["seen"]
    for item in items:
        for key in item_keys(item):
            seen.pop(key, None)
            seen[key] = now_ts
    overflow = len(seen) - limit
    if overflow > 0:
        for key in list(seen.keys())[:overflow]:
            del seen[key]
