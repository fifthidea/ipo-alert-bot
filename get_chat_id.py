# -*- coding: utf-8 -*-
"""Read the Telegram chat_id after the user has sent /start to the bot."""
from __future__ import annotations

import getpass
import requests


def main() -> None:
    token = getpass.getpass("توکن ربات را وارد کن (هنگام تایپ نمایش داده نمی‌شود): ").strip()
    if not token:
        print("توکن خالی است.")
        return

    response = requests.get(
        f"https://api.telegram.org/bot{token}/getUpdates",
        params={"limit": 100, "allowed_updates": '["message"]'},
        timeout=20,
    )
    data = response.json()
    if not data.get("ok"):
        print("Telegram API error:", data.get("description", "Unknown error"))
        return

    found = {}
    for update in data.get("result", []):
        message = update.get("message", {})
        chat = message.get("chat", {})
        chat_id = chat.get("id")
        if chat_id is not None:
            found[chat_id] = {
                "type": chat.get("type"),
                "first_name": chat.get("first_name", ""),
                "title": chat.get("title", ""),
            }

    if not found:
        print("هنوز پیامی دریافت نشده است. در تلگرام وارد ربات شو، /start را بزن و دوباره این فایل را اجرا کن.")
        return

    print("Chat IDهای پیدا شده:")
    for chat_id, info in found.items():
        description = info["title"] or info["first_name"] or info["type"]
        print(f"{chat_id}  ({description})")
    print("برای چت خصوصی، معمولاً همان عدد مربوط به حساب خودت را در TELEGRAM_CHAT_ID بگذار.")


if __name__ == "__main__":
    main()
