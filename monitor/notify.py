"""Email composition and SMTP delivery."""

from __future__ import annotations

import html
import logging
import os
import smtplib
import ssl
from dataclasses import dataclass
from datetime import datetime, timezone
from email.message import EmailMessage

log = logging.getLogger(__name__)

SMTP_TIMEOUT_SECONDS = 30


@dataclass
class SmtpConfig:
    host: str
    port: int
    user: str
    password: str
    mail_from: str
    mail_to: list[str]


def smtp_config_from_env() -> SmtpConfig | None:
    host = os.environ.get("SMTP_HOST", "").strip()
    port = os.environ.get("SMTP_PORT", "").strip()
    user = os.environ.get("SMTP_USER", "").strip()
    password = os.environ.get("SMTP_PASS", "")
    mail_to = [addr.strip() for addr in os.environ.get("MAIL_TO", "").split(",") if addr.strip()]
    mail_from = os.environ.get("MAIL_FROM", "").strip() or user
    if not all([host, port, user, password, mail_to]):
        return None
    return SmtpConfig(host=host, port=int(port), user=user, password=password, mail_from=mail_from, mail_to=mail_to)


def send_email(config: SmtpConfig, subject: str, html_body: str, text_body: str) -> None:
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = config.mail_from
    message["To"] = ", ".join(config.mail_to)
    message.set_content(text_body)
    message.add_alternative(html_body, subtype="html")

    if config.port == 465:
        with smtplib.SMTP_SSL(
            config.host, config.port, timeout=SMTP_TIMEOUT_SECONDS, context=ssl.create_default_context()
        ) as server:
            server.login(config.user, config.password)
            server.send_message(message)
        return
    with smtplib.SMTP(config.host, config.port, timeout=SMTP_TIMEOUT_SECONDS) as server:
        if config.port == 587:
            server.starttls(context=ssl.create_default_context())
        server.login(config.user, config.password)
        server.send_message(message)


def _safe_link(link: str) -> str:
    if link.lower().startswith(("http://", "https://")):
        return html.escape(link, quote=True)
    return ""


def build_email(feed_items: list[dict], page_changes: list[dict]) -> tuple[str, str, str]:
    parts = []
    if feed_items:
        parts.append(f"{len(feed_items)} 条新优惠信息")
    if page_changes:
        parts.append(f"{len(page_changes)} 个页面变化")
    stamp = datetime.now(timezone.utc).strftime("%m-%d %H:%M UTC")
    subject = "[Gemini Deals] " + "，".join(parts) + f" · {stamp}"

    grouped: dict[str, list[dict]] = {}
    for item in feed_items:
        grouped.setdefault(item["source_name"], []).append(item)
    feed_sections = []
    for source_name, items in grouped.items():
        rows = []
        for item in items:
            tag = "（启动快照）" if item.get("startup") else ""
            published = f" · {html.escape(item['published'])}" if item.get("published") else ""
            hits = ", ".join(html.escape(hit) for hit in item.get("hits", [])[:6])
            title = html.escape(item["title"])
            link = _safe_link(item["link"])
            title_html = f'<a href="{link}">{title}</a>' if link else title
            rows.append(f"<li>{title_html}{published} {tag}<br><small>命中：{html.escape(hits)}</small></li>")
        feed_sections.append(f"<h3>{html.escape(source_name)}</h3><ul>{''.join(rows)}</ul>")

    page_sections = []
    for change in page_changes:
        diff_text = html.escape("\n".join(change["diff"]))
        name = html.escape(change["name"])
        page_link = _safe_link(change["url"])
        name_html = f'<a href="{page_link}">{name}</a>' if page_link else name
        page_sections.append(f"<h3>{name_html}</h3><pre>{diff_text}</pre>")
    html_body = "<h2>Gemini 优惠监控</h2>" + "".join(feed_sections)
    if page_sections:
        html_body += "<h2>页面变化</h2>" + "".join(page_sections)

    text_lines = ["Gemini 优惠监控", ""]
    for item in feed_items:
        text_lines.append(f"- [{item['source_name']}] {item['title']}")
        text_lines.append(f"  {item['link']}")
    for change in page_changes:
        text_lines.extend(["", f"## {change['name']} ({change['url']})"])
        text_lines.extend(change["diff"])
    return subject, html_body, "\n".join(text_lines)