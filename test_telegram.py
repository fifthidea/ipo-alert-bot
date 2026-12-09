# -*- coding: utf-8 -*-
"""Send one test message without saving the bot token locally."""
from getpass import getpass

from telegram_bot import send_message


def main() -> None:
    token = getpass("توکن ربات را وارد کن (نمایش داده نمی‌شود): ").strip()
    chat_id = input("Chat ID را وارد کن: ").strip()
    send_message(
        token,
        chat_id,
        "✅ اتصال ربات عرضه اولیه به تلگرام با موفقیت برقرار شد.\nاین فقط پیام آزمایشی است.",
    )
    print("پیام آزمایشی ارسال شد. تلگرام را بررسی کن.")


if __name__ == "__main__":
    main()
