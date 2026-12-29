"""Best-effort machine translation of alert posts into Chinese.

Translation is optional: any failure returns an empty string so alerts are never blocked.
"""

from __future__ import annotations

import logging

import requests

log = logging.getLogger("monitor.translate")

ENDPOINT = "https://translate.googleapis.com/translate_a/single"
TIMEOUT_SECONDS = 8
MAX_CHARS = 1500
USER_AGENT = "Mozilla/5.0"

# Product names are masked before translation so they survive machine translation.
GLOSSARY = ("Antigravity", "Gemini", "ChatGPT", "Codex", "Argon", "Astra", "AGY")


def _has_latin(text: str) -> bool:
    return any("a" <= ch.lower() <= "z" for ch in text)


def _mask(text: str) -> tuple[str, dict[str, str]]:
    tokens: dict[str, str] = {}
    for index, term in enumerate(GLOSSARY):
        token = f"ZXQ{index}ZXQ"
        if term in text:
            text = text.replace(term, token)
            tokens[token] = term
    return text, tokens


def _unmask(text: str, tokens: dict[str, str]) -> str:
    for token, term in tokens.items():
        for variant in (token, token.lower(), token.upper()):
            text = text.replace(variant, term)
    return text


def translate_to_zh(text: str) -> str:
    """Return a Chinese translation of ``text``; empty string when unavailable."""
    cleaned = (text or "").strip()
    if not cleaned or not _has_latin(cleaned):
        return ""
    masked, tokens = _mask(cleaned[:MAX_CHARS])
    try:
        response = requests.get(
            ENDPOINT,
            params={
                "client": "gtx",
                "sl": "auto",
                "tl": "zh-CN",
                "dt": "t",
                "q": masked,
            },
            headers={"User-Agent": USER_AGENT},
            timeout=TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        data = response.json()
        segments = data[0] if isinstance(data, list) and data else []
        translated = "".join(
            str(segment[0]) for segment in segments if isinstance(segment, list) and segment and segment[0]
        ).strip()
        if not translated:
            return ""
        translated = _unmask(translated, tokens)
        if translated == cleaned:
            return ""
        return translated
    except Exception as exc:  # translation must never block an alert
        log.warning("translation failed: %s", exc)
        return ""
