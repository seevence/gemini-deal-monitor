"""Keyword relevance filtering and feed entry identity helpers."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

WORD_BOUNDARY_TEMPLATE = r"\b{}\b"


@dataclass
class KeywordRules:
    product_terms: list[str]
    gemini_term: str
    subscription_hints: list[str]
    offer_terms: list[str]
    exclude_terms: list[str] = field(default_factory=list)
    explainer_terms: list[str] = field(default_factory=list)
    activation_terms: list[str] = field(default_factory=list)

    @property
    def watch_terms(self) -> list[str]:
        terms = self.product_terms + self.subscription_hints + [self.gemini_term] + self.offer_terms
        return list(dict.fromkeys(terms))


def load_keyword_rules(path: Path) -> KeywordRules:
    data = json.loads(path.read_text(encoding="utf-8"))
    return KeywordRules(
        product_terms=[term.lower() for term in data["product_terms"]],
        gemini_term=data["gemini_term"].lower(),
        subscription_hints=[term.lower() for term in data["subscription_hints"]],
        offer_terms=[term.lower() for term in data["offer_terms"]],
        exclude_terms=[term.lower() for term in data.get("exclude_terms", [])],
        explainer_terms=[term.lower() for term in data.get("explainer_terms", [])],
        activation_terms=[term.lower() for term in data.get("activation_terms", [])],
    )


def term_in_text(term: str, text: str) -> bool:
    if term.isascii():
        return re.search(WORD_BOUNDARY_TEMPLATE.format(re.escape(term)), text) is not None
    return term in text


def is_relevant(text: str, rules: KeywordRules) -> tuple[bool, list[str]]:
    lowered = text.lower()
    if any(term_in_text(term, lowered) for term in rules.exclude_terms):
        return False, []
    offer_hits = [term for term in rules.offer_terms if term_in_text(term, lowered)]
    strong_hits = [term for term in rules.product_terms if term_in_text(term, lowered)]
    hint_hits = [term for term in rules.subscription_hints if term_in_text(term, lowered)]
    gemini_hit = term_in_text(rules.gemini_term, lowered) and bool(hint_hits)
    if not offer_hits or not (strong_hits or gemini_hit):
        return False, []
    has_activation = any(term_in_text(term, lowered) for term in rules.activation_terms)
    if not has_activation and any(term_in_text(term, lowered) for term in rules.explainer_terms):
        return False, []
    hits = strong_hits + ([rules.gemini_term] if gemini_hit else []) + offer_hits
    return True, list(dict.fromkeys(hits))


def entry_id(entry: dict) -> str:
    raw = entry.get("id") or entry.get("link") or f"{entry.get('title', '')}|{entry.get('published', '')}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]