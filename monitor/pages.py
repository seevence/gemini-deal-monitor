"""Headless-browser page capture for change detection."""

from __future__ import annotations

import logging

from .feeds import USER_AGENT

log = logging.getLogger(__name__)

PAGE_TIMEOUT_MS = 45000
MIN_TEXT_LENGTH = 100


def capture_pages(page_configs: list[dict]) -> dict[str, str | None]:
    from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
    from playwright.sync_api import sync_playwright

    results: dict[str, str | None] = {}
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent=USER_AGENT,
            locale="en-US",
            viewport={"width": 1366, "height": 900},
        )
        try:
            for config in page_configs:
                page_key = config["page_key"]
                page = context.new_page()
                try:
                    page.goto(config["url"], wait_until="domcontentloaded", timeout=PAGE_TIMEOUT_MS)
                    try:
                        page.wait_for_load_state("networkidle", timeout=15000)
                    except PlaywrightTimeoutError:
                        log.info("[page] %s networkidle timed out, falling back to fixed wait", page_key)
                    page.wait_for_timeout(int(config.get("wait_ms", 4000)))
                    text = page.inner_text("body", timeout=15000)
                    results[page_key] = text if len(text.strip()) >= MIN_TEXT_LENGTH else None
                    if results[page_key] is None:
                        log.warning("[page] %s rendered too little text", page_key)
                except Exception as exc:  # one page must not stop the others
                    log.warning("[page] %s capture failed: %s", page_key, exc)
                    results[page_key] = None
                finally:
                    page.close()
        finally:
            browser.close()
    return results