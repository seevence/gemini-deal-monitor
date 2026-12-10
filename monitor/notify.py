"""Email composition and SMTP delivery."""

from __future__ import annotations

import html
import logging
import os
import smtplib
import ssl
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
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


def _overview(stats: dict, item_count: int, page_count: int) -> str:
    window_days = stats.get("window_days", 30)
    parts = [
        f"抓取 {stats.get('feeds_ok', 0)}/{stats.get('feeds_total', 0)} 源",
        f"近 {window_days} 天 {item_count} 个活动",
    ]
    new_count = stats.get("new_count", 0)
    if new_count:
        parts.append(f"新增 {new_count}")
    if stats.get("raw_count", 0) != item_count:
        parts.append(f"原始 {stats['raw_count']} 条")
    if page_count:
        parts.append(f"页面变化 {page_count} 个")
    return " · ".join(parts)


def _item_meta(item: dict) -> str:
    parts = [item.get("published_display", ""), item.get("media", "")]
    if item.get("duration"):
        parts.append(f"活动期：{item['duration']}")
    if item.get("is_new"):
        parts.append("新增")
    elif item.get("age_days") is not None:
        parts.append(f"已持续 {int(item.get('age_days', 0)) + 1} 天")
    return " · ".join(part for part in parts if part)


def build_email(feed_items: list[dict], page_changes: list[dict], stats: dict) -> tuple[str, str, str]:
    stamp = datetime.now(timezone(timedelta(hours=8))).strftime("%m-%d %H:%M CST")
    subjects = []
    if feed_items:
        subjects.append(f"当前 {len(feed_items)} 个活动，新增 {stats.get('new_count', 0)} 个")
    if page_changes:
        subjects.append(f"{len(page_changes)} 个页面变化")
    subject = "[Gemini Deals] " + "，".join(subjects) + f" · {stamp}"

    overview = _overview(stats, len(feed_items), len(page_changes))

    html_rows = []
    for item in feed_items:
        title = html.escape(item["title"])
        link = _safe_link(item["link"])
        title_html = f'<a href="{link}">{title}</a>' if link else title
        meta = html.escape(_item_meta(item))
        html_rows.append(f"<li>{title_html}<br><small>{meta}</small></li>")
    html_body = f"<h2>Gemini 优惠情报</h2><p>{html.escape(overview)}</p><ul>{''.join(html_rows)}</ul>"

    if page_changes:
        page_sections = []
        for change in page_changes:
            diff_text = html.escape("\n".join(change["diff"]))
            name = html.escape(change["name"])
            page_link = _safe_link(change["url"])
            name_html = f'<a href="{page_link}">{name}</a>' if page_link else name
            page_sections.append(f"<h3>{name_html}</h3><pre>{diff_text}</pre>")
        html_body += "<h2>页面变化</h2>" + "".join(page_sections)

    text_lines = ["Gemini 优惠情报", overview, ""]
    for item in feed_items:
        meta = _item_meta(item)
        text_lines.append(f"- {meta} · {item['title']}" if meta else f"- {item['title']}")
        text_lines.append(f"  {item['link']}")
    for change in page_changes:
        text_lines.extend(["", f"## {change['name']} ({change['url']})"])
        text_lines.extend(change["diff"])
    return subject, html_body, "\n".join(text_lines)