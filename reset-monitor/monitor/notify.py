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
CATEGORY_STYLES = {
    "confirmed": ("#ecfdf5", "#047857"),
    "preview": ("#fff7ed", "#c2410c"),
}

FONT_STACK = (
    "-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Helvetica Neue',Arial,"
    "'PingFang SC','Hiragino Sans GB','Microsoft YaHei',sans-serif"
)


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
    """Return the post time in Beijing time (with weekday) and the author's Pacific time."""
    if not ts:
        return None
    utc = datetime.fromtimestamp(ts, tz=timezone.utc)
    pacific = utc.astimezone(PACIFIC_TZ)
    beijing = utc.astimezone(BEIJING_TZ)
    return {
        "beijing_time": beijing.strftime("%m-%d %H:%M"),
        "beijing_weekday": WEEKDAYS[beijing.weekday()],
        "pacific": pacific.strftime("%m-%d %H:%M %Z"),
    }


def _safe_link(link: str) -> str:
    if link.lower().startswith(("http://", "https://")):
        return html.escape(link, quote=True)
    return ""


def _platform_label(item: dict) -> str:
    return PLATFORM_LABELS.get(item.get("platform", ""), item.get("platform", ""))


def _category_label(item: dict) -> str:
    return CATEGORY_LABELS.get(item.get("category", ""), item.get("category", ""))


def _category_style(item: dict) -> tuple[str, str]:
    return CATEGORY_STYLES.get(item.get("category", ""), ("#f3f4f6", "#4b5563"))


def _translation(item: dict) -> str:
    text = (item.get("text") or "").strip()
    translated = (item.get("translation") or "").strip()
    return translated if translated and translated != text else ""


def _html_time(item: dict) -> str:
    moment = _moment(item.get("published_ts", 0.0))
    if moment is None:
        return '<div style="font-size:15px;color:#6b7280">发布时间：未知</div>'
    return (
        '<div style="font-size:13px;color:#9ca3af;letter-spacing:.5px">北京时间</div>'
        f'<div style="font-size:26px;font-weight:700;color:#111827;line-height:1.3">'
        f'{moment["beijing_time"]}'
        f'<span style="font-size:14px;font-weight:400;color:#6b7280;margin-left:8px">'
        f'{moment["beijing_weekday"]}</span></div>'
        f'<div style="font-size:13px;color:#6b7280;margin-top:2px">'
        f'太平洋时间 {moment["pacific"]}</div>'
    )


def _html_translation(item: dict) -> str:
    translated = _translation(item)
    if not translated:
        return ""
    return (
        '<tr><td style="padding:12px 18px 0">'
        '<div style="font-size:12px;color:#9ca3af;letter-spacing:.5px;margin-bottom:4px">译文</div>'
        '<div style="border-left:3px solid #e5e7eb;padding-left:12px;font-size:15px;'
        'line-height:1.7;color:#4b5563;white-space:pre-wrap">'
        f"{html.escape(translated)}</div></td></tr>"
    )


def _html_item(item: dict) -> str:
    platform = _platform_label(item)
    category = _category_label(item)
    background, foreground = _category_style(item)
    link = _safe_link(item.get("url", ""))
    tweet_text = html.escape(item.get("text", ""))
    link_html = (
        f'<a href="{link}" style="font-size:14px;font-weight:600;color:#2563eb;'
        f'text-decoration:none">查看原推文 →</a>'
        if link
        else ""
    )
    return (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        'style="background:#ffffff;border:1px solid #e5e7eb;border-radius:12px;'
        'border-collapse:separate;margin:0 0 14px">'
        '<tr><td style="padding:16px 18px 0">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
        f'<td style="font-size:13px;font-weight:700;letter-spacing:1px;color:#6b7280">'
        f"{html.escape(platform)}</td>"
        f'<td align="right"><span style="display:inline-block;padding:4px 12px;'
        f'border-radius:999px;background:{background};color:{foreground};'
        f'font-size:13px;font-weight:700">{html.escape(category)}</span></td>'
        "</tr></table></td></tr>"
        f'<tr><td style="padding:12px 18px 0">{_html_time(item)}</td></tr>'
        '<tr><td style="padding:14px 18px 0">'
        '<div style="background:#f6f7f9;border-radius:10px;padding:14px 16px;'
        'font-size:17px;line-height:1.7;color:#1f2937;white-space:pre-wrap">'
        f"{tweet_text}</div></td></tr>"
        f"{_html_translation(item)}"
        f'<tr><td style="padding:14px 18px 18px">{link_html}</td></tr>'
        "</table>"
    )


def _text_item(index: int, item: dict) -> list[str]:
    platform = _platform_label(item)
    category = _category_label(item)
    moment = _moment(item.get("published_ts", 0.0))
    lines = [f"[{index}] 【{category}】{platform}"]
    if moment is None:
        lines.append("    发布时间：未知")
    else:
        lines.append(
            f'    北京时间 {moment["beijing_time"]}（{moment["beijing_weekday"]}）'
            f' / 太平洋时间 {moment["pacific"]}'
        )
    for text_line in (item.get("text", "") or "").splitlines() or [""]:
        lines.append(f"    > {text_line}")
    translated = _translation(item)
    if translated:
        for line in translated.splitlines():
            lines.append(f"    译 {line}")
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
        f'<div style="font-family:{FONT_STACK};background:#f3f4f6;padding:20px 12px;margin:0">',
        '<div style="max-width:560px;margin:0 auto">',
        '<div style="font-size:13px;color:#6b7280;letter-spacing:1px;margin:0 0 4px">额度重置提醒</div>',
        f'<div style="font-size:20px;font-weight:700;color:#111827;margin:0 0 14px">'
        f"共 {len(items)} 条新动态</div>",
    ]
    for item in items:
        html_parts.append(_html_item(item))
    html_parts.append(
        f'<div style="font-size:12px;color:#9ca3af;text-align:center;margin-top:6px">'
        f"Codex / AGY 额度重置监测 · {stamp}（北京时间）</div></div></div>"
    )

    text_lines = ["额度重置提醒", ""]
    for index, item in enumerate(items, start=1):
        text_lines.extend(_text_item(index, item))
    text_lines.append(f"-- Codex / AGY 额度重置监测 · {stamp}（北京时间）")
    return subject, "".join(html_parts), "\n".join(text_lines)
