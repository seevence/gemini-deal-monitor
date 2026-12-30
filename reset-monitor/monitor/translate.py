"""Best-effort machine translation of alert posts into Chinese.

Translation is optional: any failure returns an empty string so alerts are never blocked.
"""

from __future__ import annotations

import html
import logging

import requests

log = logging.getLogger("monitor.translate")

GOOGLE_ENDPOINT = "https://translate.googleapis.com/translate_a/single"
MYMEMORY_ENDPOINT = "https://api.mymemory.translated.net/get"
TIMEOUT_SECONDS = 8
MAX_CHARS = 1500
MYMEMORY_CHUNK = 450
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


def _google_translate(text: str) -> str:
    response = requests.get(
        GOOGLE_ENDPOINT,
        params={"client": "gtx", "sl": "auto", "tl": "zh-CN", "dt": "t", "q": text},
        headers={"User-Agent": USER_AGENT},
        timeout=TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    data = response.json()
    segments = data[0] if isinstance(data, list) and data else []
    return "".join(
        str(segment[0]) for segment in segments if isinstance(segment, list) and segment and segment[0]
    ).strip()


def _chunks(text: str, size: int = MYMEMORY_CHUNK) -> list[str]:
    chunks: list[str] = []
    remaining = text
    while remaining:
        if len(remaining) <= size:
            chunks.append(remaining)
            break
        cut = remaining.rfind(" ", 0, size)
        if cut <= 0:
            cut = size
        chunks.append(remaining[:cut].strip())
        remaining = remaining[cut:].strip()
    return chunks


def _mymemory_translate(text: str) -> str:
    parts: list[str] = []
    for chunk in _chunks(text):
        response = requests.get(
            MYMEMORY_ENDPOINT,
            params={"q": chunk, "langpair": "en|zh-CN"},
            headers={"User-Agent": USER_AGENT},
            timeout=TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        data = response.json()
        translated = (data.get("responseData") or {}).get("translatedText") or ""
        if not translated or str(data.get("responseStatus")) != "200":
            raise ValueError("mymemory returned no translation")
        parts.append(html.unescape(str(translated)).strip())
    return " ".join(part for part in parts if part)


def translate_to_zh(text: str) -> str:
    """Return a Chinese translation of ``text``; empty string when unavailable."""
    cleaned = (text or "").strip()
    if not cleaned or not _has_latin(cleaned):
        return ""
    masked, tokens = _mask(cleaned[:MAX_CHARS])
    for provider in (_google_translate, _mymemory_translate):
        try:
            translated = provider(masked)
            if not translated:
                continue
            translated = _unmask(translated, tokens)
            if translated == cleaned:
                continue
            return translated
        except Exception as exc:  # translation must never block an alert
            log.warning("translation provider %s failed: %s", provider.__name__, exc)
    return ""
