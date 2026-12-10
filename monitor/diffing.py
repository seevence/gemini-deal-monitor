"""Page text normalization and change-signal heuristics."""

from __future__ import annotations

import difflib
import hashlib

from .filtering import term_in_text

PRICE_MARKERS = ("$", "₹", "€", "£", "¥", "usd", "inr", "eur", "gbp")
MIN_LINE_LENGTH = 4
STRUCTURAL_CHANGE_THRESHOLD = 3
MAX_DIFF_LINES = 80


def normalize_lines(text: str) -> list[str]:
    lines: list[str] = []
    for raw_line in text.splitlines():
        line = " ".join(raw_line.split())
        if len(line) >= MIN_LINE_LENGTH:
            lines.append(line)
    return lines


def page_hash(lines: list[str]) -> str:
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def change_signal(
    old_lines: list[str],
    new_lines: list[str],
    watch_terms: list[str],
    interest_terms: list[str] | None = None,
) -> tuple[bool, list[str]]:
    diff_lines = list(
        difflib.unified_diff(old_lines, new_lines, fromfile="previous", tofile="current", lineterm="", n=0)
    )
    changed = [
        line for line in diff_lines if line[:1] in ("+", "-") and not line.startswith(("+++", "---"))
    ]
    if not changed:
        return False, []
    changed_text = " ".join(changed).lower()
    if interest_terms:
        should_notify = any(term_in_text(term, changed_text) for term in interest_terms)
    else:
        price_hit = any(marker in changed_text for marker in PRICE_MARKERS)
        keyword_hit = any(term_in_text(term, changed_text) for term in watch_terms)
        should_notify = len(changed) >= STRUCTURAL_CHANGE_THRESHOLD or price_hit or keyword_hit
    return should_notify, diff_lines[:MAX_DIFF_LINES]