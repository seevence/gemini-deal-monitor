"""Near-duplicate grouping for feed items (event-level dedupe)."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

TOKEN_RE = re.compile(r"[a-z0-9]+")
CJK_RE = re.compile(r"[\u4e00-\u9fff]+")
STOPWORDS = frozenset(
    {
        "a", "an", "the", "of", "for", "to", "in", "on", "at", "by", "from",
        "with", "and", "or", "is", "are", "was", "were", "will", "be", "been",
        "has", "have", "had", "its", "it", "this", "that", "these", "those",
        "as", "per", "via", "after", "before", "amid", "over", "under", "up",
        "down", "out", "about", "into", "than", "then", "now", "new", "free",
    }
)


@dataclass
class ClusterRules:
    entity_terms: list[str]
    event_terms: dict[str, list[str]]
    similarity_threshold: float = 0.5
    token_aliases: dict[str, str] = field(default_factory=dict)
    similarity_ignore_tokens: list[str] = field(default_factory=list)


def _stem(word: str) -> str:
    if not word.isascii() or len(word) <= 4:
        return word
    if word.endswith("ies"):
        return word[:-3] + "y"
    if word.endswith(("ches", "shes", "sses", "xes", "zes")):
        return word[:-2]
    if word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def _normalize_term(term: str) -> str:
    return _stem(term.lower().replace("-", "").replace(" ", ""))


def load_cluster_rules(path: Path) -> ClusterRules:
    data = json.loads(path.read_text(encoding="utf-8"))
    event_terms = {
        label: [_normalize_term(term) for term in terms]
        for label, terms in data.get("event_terms", {}).items()
    }
    return ClusterRules(
        entity_terms=[_normalize_term(term) for term in data.get("entity_terms", [])],
        event_terms=event_terms,
        similarity_threshold=float(data.get("similarity_threshold", 0.5)),
        token_aliases={
            _normalize_term(source): _normalize_term(target)
            for source, target in data.get("token_aliases", {}).items()
        },
        similarity_ignore_tokens=[
            _normalize_term(term) for term in data.get("similarity_ignore_tokens", [])
        ],
    )


def _strip_media_suffix(title: str) -> str:
    head, sep, tail = title.rpartition(" - ")
    if sep and len(tail) <= 40:
        return head
    return title


def _title_tokens(title: str, aliases: dict[str, str] | None = None) -> set[str]:
    lowered = _strip_media_suffix(title).lower().replace("-", "")
    tokens = {_stem(word) for word in TOKEN_RE.findall(lowered) if not word.isdigit()}
    for chunk in CJK_RE.findall(lowered):
        tokens.update(chunk[i : i + 2] for i in range(max(len(chunk) - 1, 1)))
    if aliases:
        tokens = {aliases.get(token, token) for token in tokens}
    return {token for token in tokens if token and token not in STOPWORDS}


def _jaccard(first: set[str], second: set[str]) -> float:
    union = first | second
    if not union:
        return 0.0
    return len(first & second) / len(union)


def _entity_label(tokens: set[str], rules: ClusterRules) -> str | None:
    for term in rules.entity_terms:
        if term in tokens:
            return term
    return None


def _event_label(tokens: set[str], rules: ClusterRules) -> str | None:
    best_label = None
    best_hits = 0
    for label, terms in rules.event_terms.items():
        hits = sum(1 for term in terms if term in tokens)
        if hits > best_hits:
            best_label = label
            best_hits = hits
    return best_label


def cluster_items(items: list[dict], rules: ClusterRules) -> list[dict]:
    kept: list[dict] = []
    kept_sim_tokens: list[set[str]] = []
    kept_keys: list[tuple[str | None, str | None]] = []
    ignore = set(rules.similarity_ignore_tokens)
    for item in items:
        tokens = _title_tokens(item.get("title", ""), rules.token_aliases)
        sim_tokens = tokens - ignore
        duplicate = any(
            other and _jaccard(sim_tokens, other) >= rules.similarity_threshold
            for other in kept_sim_tokens
        )
        entity = _entity_label(tokens, rules) if tokens else None
        event = _event_label(tokens, rules) if tokens else None
        if not duplicate and entity and event:
            duplicate = (entity, event) in kept_keys
        if duplicate:
            continue
        kept.append(item)
        kept_sim_tokens.append(sim_tokens)
        kept_keys.append((entity, event))
    return kept