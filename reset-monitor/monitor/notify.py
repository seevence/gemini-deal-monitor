"""Email composition and SMTP delivery for reset alerts."""

from __future__ import annotations

import html
import os
import smtplib
import ssl
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

SMTP_TIMEOUT_SECONDS = 30
EMAIL_TZ = timezone(timedelta(hours=8))

PLATFORM_LABELS = {"codex": "Codex", "agy": "Antigravity (AGY)"}
CATEGORY_LABELS = {"confirmed": "已确认重置", "preview": "官方预告"}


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


def _format_time(ts: float) -> str:
    if not ts:
        return "时间未知"
    return datetime.fromtimestamp(ts, tz=EMAIL_TZ).strftime("%m-%d %H:%M CST")


def _safe_link(link: str) -> str:
    if link.lower().startswith(("http://", "https://")):
        return html.escape(link, quote=True)
    return ""


def _platform_label(item: dict) -> str:
    return PLATFORM_LABELS.get(item.get("platform", ""), item.get("platform", ""))


def _category_label(item: dict) -> str:
    return CATEGORY_LABELS.get(item.get("category", ""), item.get("category", ""))


def build_email(items: list[dict]) -> tuple[str, str, str]:
    stamp = datetime.now(EMAIL_TZ).strftime("%m-%d %H:%M CST")
    prefixes = []
    if any(item.get("category") == "confirmed" for item in items):
        prefixes.append("已确认重置")
    if any(item.get("category") == "preview" for item in items):
        prefixes.append("官方预告")
    platforms = []
    for item in items:
        label = _platform_label(item)
        if label not in platforms:
            platforms.append(label)
    subject = f"[额度重置] {' + '.join(prefixes)} · {' + '.join(platforms)} · {stamp}"

    html_parts = ["<h2>额度重置提醒</h2>"]
    text_lines = ["额度重置提醒", ""]
    for item in items:
        platform = _platform_label(item)
        category = _category_label(item)
        time_text = _format_time(item.get("published_ts", 0.0))
        link = _safe_link(item.get("url", ""))
        tweet_text = item.get("text", "")
        html_text = html.escape(tweet_text)
        title = f"{platform} · {category} · {time_text}"
        if link:
            html_parts.append(
                f"<h3>{html.escape(title)}</h3><blockquote>{html_text}</blockquote>"
                f'<p><a href="{link}">查看原推文</a></p>'
            )
        else:
            html_parts.append(f"<h3>{html.escape(title)}</h3><blockquote>{html_text}</blockquote>")
        text_lines.append(f"## {title}")
        text_lines.append(tweet_text)
        if link:
            text_lines.append(item.get("url", ""))
        text_lines.append("")
    return subject, "".join(html_parts), "\n".join(text_lines).rstrip()
