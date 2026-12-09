# -*- coding: utf-8 -*-
"""IPO Alert Bot: check sources, track changes, send Telegram alerts."""
from __future__ import annotations

import html
import json
import logging
import os
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from sources import fetch_all_sources
from telegram_bot import send_message

ROOT = Path(__file__).resolve().parent
STATE_PATH = ROOT / "data" / "state.json"
TEHRAN = ZoneInfo("Asia/Tehran")
TRACKED_FIELDS = (
    "company", "date_jalali", "total_shares", "quota_per_code", "price", "method"
)

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s | %(levelname)s | %(message)s",
)
LOGGER = logging.getLogger("ipo-alert-bot")


def now_tehran() -> datetime:
    return datetime.now(TEHRAN)


def load_state() -> dict:
    if not STATE_PATH.exists():
        return {"version": 1, "events": {}}
    try:
        data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        if not isinstance(data.get("events"), dict):
            raise ValueError("state.events is not an object")
        return data
    except (json.JSONDecodeError, ValueError) as exc:
        raise RuntimeError(f"فایل state.json خراب یا نامعتبر است: {exc}") from exc


def save_state(state: dict) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    temp_path = STATE_PATH.with_suffix(".tmp")
    temp_path.write_text(
        json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    temp_path.replace(STATE_PATH)


def event_key(event: dict) -> str:
    return f"{event.get('market', 'نامشخص')}::{event.get('symbol', 'بدون‌نماد')}"


def _safe(value: object) -> str:
    return html.escape(str(value)) if value not in (None, "", "-", "نامشخص") else "اعلام نشده"


def build_message(event: dict, title: str, note: str | None = None) -> str:
    lines = [f"<b>{html.escape(title)}</b>"]
    if note:
        lines.append(html.escape(note))
    lines.extend([
        "",
        f"🏷 <b>نماد:</b> {_safe(event.get('symbol'))}",
        f"🏢 <b>شرکت:</b> {_safe(event.get('company'))}",
        f"🏛 <b>بازار:</b> {_safe(event.get('market'))}",
        f"📅 <b>تاریخ عرضه:</b> {_safe(event.get('date_jalali'))}",
        f"📦 <b>حجم کل عرضه:</b> {_safe(event.get('total_shares'))}",
        f"👤 <b>سهمیه هر کد:</b> {_safe(event.get('quota_per_code'))}",
        f"💰 <b>قیمت/دامنه قیمت:</b> {_safe(event.get('price'))}",
        f"⚙️ <b>روش عرضه:</b> {_safe(event.get('method'))}",
    ])
    source_url = event.get("source_url") or event.get("post_url")
    if source_url:
        lines.extend(["", f'🔗 <a href="{html.escape(source_url, quote=True)}">مشاهده منبع اطلاعیه</a>'])
    lines.extend(["", "ℹ️ اطلاعاتی که در منبع پیدا نشده، حدس زده نشده است."])
    return "\n".join(lines)


def _merge_event(old: dict, new: dict) -> tuple[dict, list[str]]:
    merged = dict(old)
    changed: list[str] = []
    for field in TRACKED_FIELDS:
        new_value = new.get(field)
        if new_value not in (None, "") and new_value != old.get(field):
            # A field becoming available for the first time is also a useful update.
            changed.append(field)
            merged[field] = new_value
    for field in ("date_iso", "source_name", "source_kind", "source_url", "post_url"):
        if new.get(field):
            merged[field] = new[field]
    return merged, changed


def _is_upcoming(event: dict, today: date) -> bool:
    iso_date = event.get("date_iso")
    if not iso_date:
        return False
    try:
        event_date = date.fromisoformat(iso_date)
    except ValueError:
        return False
    return event_date >= today


def process_events(events: list[dict], state: dict, token: str, chat_id: str, now: datetime) -> bool:
    changed_state = False
    today = now.date()
    store = state.setdefault("events", {})

    for found in events:
        key = event_key(found)
        old = store.get(key)
        # Ignore old historical posts on first discovery, but continue tracking
        # an existing event if an exchange later changes/cancels its date.
        if old is None and not _is_upcoming(found, today):
            continue

        if old is None:
            current = dict(found)
            current.update({
                "first_seen": now.isoformat(),
                "last_notified": now.isoformat(),
                "reminder_sent_for": None,
            })
            message = build_message(
                current,
                "📣 عرضه اولیه جدید شناسایی شد",
                "اطلاعیه جدید در یکی از منابع پایش‌شده پیدا شد.",
            )
            send_message(token, chat_id, message)
            store[key] = current
            changed_state = True
            LOGGER.info("New IPO alert sent: %s", key)
            continue

        merged, changed_fields = _merge_event(old, found)
        if changed_fields:
            # If the date changes, the reminder for the previous date is no longer valid.
            if merged.get("date_iso") != old.get("date_iso"):
                merged["reminder_sent_for"] = None
            labels = {
                "company": "نام شرکت", "date_jalali": "تاریخ عرضه",
                "total_shares": "حجم عرضه", "quota_per_code": "سهمیه هر کد",
                "price": "قیمت", "method": "روش عرضه",
            }
            changed_text = "، ".join(labels.get(field, field) for field in changed_fields)
            message = build_message(
                merged,
                "📝 اصلاحیه / تکمیل اطلاعات عرضه اولیه",
                f"موارد تغییرکرده: {changed_text}",
            )
            send_message(token, chat_id, message)
            merged["last_notified"] = now.isoformat()
            LOGGER.info("IPO update alert sent: %s (%s)", key, changed_text)
            changed_state = True

        # A reminder is sent once when the offer date is tomorrow in Tehran.
        try:
            event_date = date.fromisoformat(merged.get("date_iso", ""))
        except ValueError:
            event_date = None
        date_key = merged.get("date_iso")
        if event_date == today + timedelta(days=1) and merged.get("reminder_sent_for") != date_key:
            message = build_message(
                merged,
                "⏰ یادآوری عرضه اولیه فردا",
                "طبق آخرین اطلاعات ذخیره‌شده، تاریخ عرضه فرداست. پیش از ثبت سفارش، اطلاعیه و پیام ناظر را دوباره بررسی کنید.",
            )
            send_message(token, chat_id, message)
            merged["reminder_sent_for"] = date_key
            LOGGER.info("Reminder sent: %s", key)
            changed_state = True

        # Keep refreshed source metadata even if no financial field changed.
        if merged != old:
            store[key] = merged
            changed_state = True

    return changed_state

def aggregate_events(events: list[dict]) -> list[dict]:
    """
    Group notices by market and symbol before processing.
    Prefer the candidate with more complete information.
    Fill missing fields from other candidates without overwriting
    conflicting values from the preferred candidate.
    """
    grouped: dict[str, dict] = {}

    def has_value(value: object) -> bool:
        return value not in (None, "", "-", "نامشخص")

    def completeness(event: dict) -> int:
        return sum(
            1 for field in TRACKED_FIELDS
            if has_value(event.get(field))
        )

    for found in events:
        key = event_key(found)

        if key not in grouped:
            grouped[key] = dict(found)
            continue

        current = grouped[key]

        # Prefer the notice with more complete information.
        if completeness(found) > completeness(current):
            preferred = dict(found)
            fallback = current
        else:
            preferred = dict(current)
            fallback = found

        # Fill missing fields without overwriting conflicting values.
        for field in TRACKED_FIELDS:
            if not has_value(preferred.get(field)) and has_value(fallback.get(field)):
                preferred[field] = fallback[field]

        # Preserve metadata when the preferred candidate lacks it.
        for field in ("date_iso", "source_name", "source_kind", "source_url", "post_url"):
            if not preferred.get(field) and fallback.get(field):
                preferred[field] = fallback[field]

        grouped[key] = preferred

    return list(grouped.values())

def main() -> int:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        LOGGER.error("Please set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID as environment variables.")
        return 2

    state = load_state()
    events, successful_sources, errors = fetch_all_sources()
    for error in errors:
        LOGGER.error("Source warning: %s", error)

    if successful_sources == 0:
        LOGGER.error("All data sources failed. State was not modified.")
        return 1

    LOGGER.info("Fetched %d dated IPO candidate(s) from %d source(s).", len(events), successful_sources)
    did_change = process_events(aggregate_events(events), state, token, chat_id, now_tehran())
    if did_change:
        save_state(state)
        LOGGER.info("State saved.")
    else:
        LOGGER.info("No new events, field changes, or reminders.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
