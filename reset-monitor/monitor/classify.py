"""Classify reset-related posts as confirmed resets or official previews."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass

URL_RE = re.compile(r"https?://\S+")
SPACE_RE = re.compile(r"\s+")

NEGATION_PATTERNS = [
    re.compile(pattern)
    for pattern in (
        r"\bnot\s+resetting\b",
        r"\bnot\s+going\s+to\s+reset\b",
        r"\bnot\s+planning\s+to\s+reset\b",
        r"\bno\s+plans?\s+to\s+reset\b",
        r"\bno\s+reset\b",
        r"\b(?:won't|wont|will\s+not)\s+(?:be\s+)?reset(?:ting)?\b",
        r"\b(?:is|are|was|were|do|does|did|will|would)\s+not\s+(?:be\s+)?reset(?:ting)?\b",
        r"\b(?:isn't|isnt|aren't|arent|wasn't|wasnt|weren't|werent|didn't|didnt|don't|dont|doesn't|doesnt)\s+(?:be\s+)?reset(?:ting)?\b",
        r"\bnot\s+a\s+reset\b",
        r"\bnever\s+reset\b",
        r"\bthought\s+i\s+was\s+going\s+to\s+reset\b",
        r"不是重置|不会重置|没有重置|还没重置|不重置|没打算重置|不是要重置|并非重置|拒绝重置",
    )
]

CONFIRMED_PATTERNS = [
    re.compile(pattern)
    for pattern in (
        r"\breset(?:ting)?\s+(?:the\s+|everyone'?s\s+|all\s+)?(?:gemini\s+|codex\s+|all\s+)?(?:quotas?|limits?|usage|rate\s*limits?)\b",
        r"\b(?:quotas?|limits?|usage|rate\s*limits?)\s+(?:is|are|was|were|have|has)?\s*(?:now\s+|just\s+|already\s+)?(?:been\s+)?\s*(?:fully\s+|completely\s+|all\s+)?reset\b",
        r"\breset(?:ting)?\s+(?:its|their|our|your)\s+(?:own\s+)?(?:rate\s*limits?|limits?|usage)\b",
        r"\bfull\s+reset\b",
        r"\banother\s+reset\b",
        r"\breset(?:ting)?\s+(?:for\s+)?(?:everyone|all(?:\s+users)?|everybody)\b",
        r"\breset\s+(?:has\s+)?landed\b",
        r"\bresets?\s+(?:all\s+)?(?:has\s+|have\s+|is\s+|been\s+)*(?:propagated|processed|applied)\b",
        r"\b(?:completed|finished)\s+(?:the\s+|that\s+|this\s+)?reset\b",
        r"\breset\s+in\s+the\s+bag\b",
        r"\breset\s+(?:is\s+)?(?:live|done|complete|completed|propagated)\b",
        r"\bback\s+to\s+(?:100\s*%|full)(?=\W|$)",
        r"\b100\s*%\s+again\b",
        r"\b(?:quota|quotas|limits?)\s+(?:restored|refilled|topped\s+up)\b",
        r"已重置|额度已重置|额度重置|刷新了?额度|额度刷新|恢复满额|重置额度|重置了",
    )
]

PREVIEW_PATTERNS = [
    re.compile(pattern)
    for pattern in (
        r"\breset\s+(?:is\s+|will\s+|would\s+|might\s+|may\s+|could\s+)?(?:landing|land|lands|coming)\b",
        r"\b(?:landing|land|lands)\s+(?:within|in|over|by|before|shortly)\b",
        r"\b(?:should|will|would|could|might|may)\s+(?:be\s+)?land(?:ing|s)?\b",
        r"\breset\s+button\s+(?:pressed|hit|clicked)\b",
        r"\bsomething\s+was\s+pressed\b",
        r"\breset\s+(?:within|in)\s+the\s+(?:next\s+)?(?:hour|\d+\s*(?:minutes?|hours?))\b",
        r"\breset(?:s|ting)?\s+(?:every|each)\s+(?:single\s+)?(?:day|week)\b",
        r"\b(?:will|would|might|may|could|going\s+to|gonna|plan\s+to|planning\s+to|hope\s+to|intend\s+to|about\s+to)\s+(?:be\s+)?reset(?:t?ing)?\b",
        r"\breset\s+(?:tomorrow|soon|later|today|tonight|this\s+weekend|next\s+week|in\s+\d+)\b",
        r"\breset\s+(?:by|before)\s+(?:\d|eod|end\s+of)\b",
        r"\bship(?:ping)?\s+(?:a\s+|the\s+)?reset\b",
        r"\breset\s+(?:is\s+)?(?:imminent|incoming|on\s+the\s+way|scheduled|planned)\b",
        r"\b(?:will|should|going\s+to)\s+be\s+propagated\b",
        r"\bpropagated\s+by\s+(?:\d|eod|end\s+of|today|tomorrow)\b",
        r"\b(?:press|pressing|hit|hitting)\s+(?:the\s+)?reset\s+button\b",
        r"\b(?:preview|teaser|hint|plan(?:ning)?)\s+(?:a\s+|of\s+)?reset\b",
        r"即将重置|即将.{0,4}重置|明天.{0,4}重置|稍后.{0,4}重置|准备重置|打算重置|考虑重置|重置预告|预告.{0,10}重置|会重置|将要重置|将重置",
    )
]

TRACKER_CONFIRMED_KINDS = frozenset(
    {"reported_completed", "reset", "reset_completed", "confirmed", "completed"}
)
TRACKER_PREVIEW_KINDS = frozenset({"planned", "hint", "preview"})


@dataclass(frozen=True)
class Classification:
    category: str  # "confirmed" | "preview"
    reason: str


def normalize_text(text: str) -> str:
    lowered = html.unescape(text or "").lower().replace("\u2019", "'")
    lowered = URL_RE.sub(" ", lowered)
    return SPACE_RE.sub(" ", lowered).strip()


def classify_reset(text: str, hint_kind: str = "") -> Classification | None:
    normalized = normalize_text(text)
    if not normalized:
        return None
    if any(pattern.search(normalized) for pattern in NEGATION_PATTERNS):
        return None
    if any(pattern.search(normalized) for pattern in PREVIEW_PATTERNS):
        return Classification("preview", "text:preview")
    if any(pattern.search(normalized) for pattern in CONFIRMED_PATTERNS):
        return Classification("confirmed", "text:confirmed")
    kind = (hint_kind or "").strip().lower()
    if kind in TRACKER_CONFIRMED_KINDS:
        return Classification("confirmed", f"tracker:{kind}")
    if kind in TRACKER_PREVIEW_KINDS:
        return Classification("preview", f"tracker:{kind}")
    return None
