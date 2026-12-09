# -*- coding: utf-8 -*-
"""Minimal Telegram Bot API client (no third-party Telegram framework)."""
from __future__ import annotations

import requests


class TelegramError(RuntimeError):
    pass


def send_message(token: str, chat_id: str, text: str) -> None:
    if not token or not chat_id:
        raise TelegramError("TELEGRAM_BOT_TOKEN یا TELEGRAM_CHAT_ID تنظیم نشده است.")

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    response = requests.post(
        url,
        data={
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        },
        timeout=25,
    )
    try:
        payload = response.json()
    except ValueError as exc:
        raise TelegramError(f"پاسخ نامعتبر از Telegram API: HTTP {response.status_code}") from exc

    if response.status_code >= 400 or not payload.get("ok"):
        description = payload.get("description", f"HTTP {response.status_code}")
        raise TelegramError(f"Telegram API error: {description}")
