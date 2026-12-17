# -*- coding: utf-8 -*-
import unittest

from sources import fetch_telegram_channel


SAMPLE_TEXT = """🔴🔵⚫️👈 آگهی عرضه اولیه سهام شرکت #تولیدی_و_صنعتی_رسول_اصفهان
🔷👈 نماد: #سلیمان
🔷👈 تعداد سهام قابل عرضه: ۲۳۰،۴۰۰،۰۰۰ سهم معادل ۴٪
🔷👈 حداکثر میزان سهمیه هر فرد: ۵۰۰ سهم
🔷👈 قیمت مبنا: ۱۶،۵۶۱ ریال
🔷👈 دامنه قیمت: ۱۵،۵۶۷ الی ۱۷،۵۵۴ ریال
🔷👈 حداکثر مبلغ مورد نیاز: ۸۷۷،۷۰۰ تومان
🔷👈 تاریخ ثبت سفارش: یکشنبه ۱۴۰۵/۰۹/۲۹ با روش بوک بیلدینگ
🔷👈 ساعت ثبت سفارش: متعاقباً اعلام می‌گردد
🔷👈 مدیر عرضه: شرکت کارگزاری یزدان
🔷👈 متعهد خرید: شرکت تأمین سرمایه امید"""


class FakeResponse:
    def __init__(self, text):
        self.text = text

    def raise_for_status(self):
        return None


class FakeSession:
    def __init__(self, response):
        self.response = response
        self.requested = []

    def get(self, url, timeout):
        self.requested.append((url, timeout))
        return self.response


class TelegramSourceTests(unittest.TestCase):
    def test_public_preview_extracts_post_and_event(self):
        html = f"""
        <div class="tgme_widget_message_wrap">
          <div class="tgme_widget_message" data-post="Arzeh1avalieh/987">
            <div class="tgme_widget_message_text">{SAMPLE_TEXT}</div>
          </div>
        </div>
        """
        session = FakeSession(FakeResponse(html))
        events = fetch_telegram_channel(
            "Arzeh1avalieh",
            source_name="کانال عرضه اولیه",
            source_kind="arzeh1avalieh_telegram",
            source_priority=3,
            session=session,
        )
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["symbol"], "سلیمان")
        self.assertEqual(events[0]["market"], "نامشخص")
        self.assertEqual(events[0]["post_url"], "https://t.me/Arzeh1avalieh/987")
        self.assertEqual(events[0]["source_url"], "https://t.me/Arzeh1avalieh/987")
        self.assertEqual(session.requested[0][0], "https://t.me/s/Arzeh1avalieh")


if __name__ == "__main__":
    unittest.main()
