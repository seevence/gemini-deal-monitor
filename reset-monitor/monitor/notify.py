"""Email composition and SMTP delivery for reset alerts."""

from __future__ import annotations

import html
import os
import smtplib
import ssl
from dataclasses import dataclass
from datetime import datetime, timezone
from email.message import EmailMessage
from zoneinfo import ZoneInfo

SMTP_TIMEOUT_SECONDS = 30

BEIJING_TZ = ZoneInfo("Asia/Shanghai")
PACIFIC_TZ = ZoneInfo("America/Los_Angeles")
WEEKDAYS = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")

PLATFORM_LABELS = {"codex": "Codex", "agy": "Antigravity (AGY)"}
CATEGORY_LABELS = {"confirmed": "已确认重置", "preview": "官方预告"}
CATEGORY_COLORS = {"confirmed": "#059669", "preview": "#d97706"}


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


def _moment(ts: float) -> dict[str, str] | None:
    """Return the post time in the author's local zone (PT), Beijing time and UTC."""
    if not ts:
        return None
    utc = datetime.fromtimestamp(ts, tz=timezone.utc)
    pacific = utc.astimezone(PACIFIC_TZ)
    beijing = utc.astimezone(BEIJING_TZ)
    return {
        "pacific": pacific.strftime("%m-%d %H:%M %Z"),
        "beijing": f"{beijing.strftime('%m-%d %H:%M')}（{WEEKDAYS[beijing.weekday()]}）",
        "utc": utc.strftime("%m-%d %H:%M"),
    }


def _safe_link(link: str) -> str:
    if link.lower().startswith(("http://", "https://")):
        return html.escape(link, quote=True)
    return ""


def _platform_label(item: dict) -> str:
    return PLATFORM_LABELS.get(item.get("platform", ""), item.get("platform", ""))


def _category_label(item: dict) -> str:
    return CATEGORY_LABELS.get(item.get("category", ""), item.get("category", ""))


def _category_color(item: dict) -> str:
    return CATEGORY_COLORS.get(item.get("category", ""), "#6b7280")


def _time_html(item: dict) -> str:
    moment = _moment(item.get("published_ts", 0.0))
    if moment is None:
        return '<div style="font-size:14px;color:#6b7280;margin:0 0 10px">发布时间未知</div>'
    return (
        '<div style="margin:0 0 10px;line-height:1.5">'
        f'<span style="font-size:16px;font-weight:700;color:#111827">北京时间 {moment["beijing"]}</span>'
        f'<br><span style="font-size:13px;color:#6b7280">太平洋时间 {moment["pacific"]}</span>'
        "</div>"
    )


def _html_item(index: int, item: dict) -> str:
    platform = _platform_label(item)
    category = _category_label(item)
    color = _category_color(item)
    link = _safe_link(item.get("url", ""))
    tweet_text = html.escape(item.get("text", ""))
    link_html = (
        f'<div style="margin-top:14px"><a href="{link}" style="display:inline-block;'
        f'padding:9px 16px;background:#eff6ff;color:#1d4ed8;border-radius:6px;'
        f'font-size:14px;font-weight:600;text-decoration:none">查看原推文 →</a></div>'
        if link
        else ""
    )
    return (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        'style="border-collapse:collapse;margin:0 0 14px;border:1px solid #e5e7eb;'
        'border-radius:8px;background:#ffffff;overflow:hidden">'
        f'<tr><td style="background:{color};padding:9px 14px">'
        f'<span style="font-size:15px;font-weight:700;color:#ffffff;letter-spacing:.3px">'
        f"{html.escape(category)}</span>"
        f'<span style="font-size:14px;color:#ffffff;opacity:.9;margin-left:8px">'
        f"{html.escape(platform)}</span>"
        "</td></tr>"
        '<tr><td style="padding:14px 16px 16px">'
        f"{_time_html(item)}"
        f'<div style="font-size:17px;line-height:1.65;color:#111827;white-space:pre-wrap">'
        f"{tweet_text}</div>"
        f"{link_html}"
        "</td></tr></table>"
    )


def _text_item(index: int, item: dict) -> list[str]:
    platform = _platform_label(item)
    category = _category_label(item)
    moment = _moment(item.get("published_ts", 0.0))
    lines = [f"[{index}] 【{category}】{platform}"]
    if moment is None:
        lines.append("    发布时间：未知")
    else:
        lines.append(f'    北京时间 {moment["beijing"]} / 太平洋时间 {moment["pacific"]}')
    for text_line in (item.get("text", "") or "").splitlines() or [""]:
        lines.append(f"    > {text_line}")
    link = _safe_link(item.get("url", ""))
    if link:
        lines.append(f"    {item.get('url', '')}")
    lines.append("")
    return lines


def build_email(items: list[dict]) -> tuple[str, str, str]:
    generated = datetime.now(BEIJING_TZ)
    stamp = generated.strftime("%m-%d %H:%M CST")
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

    html_parts = [
        '<div style="font-family:-apple-system,BlinkMacSystemFont,\'Segoe UI\',Roboto,'
        '\'Helvetica Neue\',Arial,\'PingFang SC\',\'Microsoft YaHei\',sans-serif;'
        'max-width:600px;margin:0 auto;padding:12px;color:#111827">',
        '<div style="font-size:22px;font-weight:700;margin:0 0 4px">额度重置提醒</div>',
        f'<div style="font-size:13px;color:#6b7280;margin:0 0 14px">共 {len(items)} 条 · '
        "时间为发帖时间</div>",
    ]
    for index, item in enumerate(items, start=1):
        html_parts.append(_html_item(index, item))
    html_parts.append(
        f'<div style="font-size:12px;color:#9ca3af;border-top:1px solid #e5e7eb;'
        f'margin-top:2px;padding-top:10px">Codex / AGY 额度重置监测 · {stamp}（北京时间）</div></div>'
    )

    text_lines = ["额度重置提醒", ""]
    for index, item in enumerate(items, start=1):
        text_lines.extend(_text_item(index, item))
    text_lines.append(f"-- Codex / AGY 额度重置监测 · {stamp}（北京时间）")
    return subject, "".join(html_parts), "\n".join(text_lines)
