# -*- coding: utf-8 -*-
import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

from parser import parse_ipo_announcement


class ParserTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 9, 10, 0, tzinfo=ZoneInfo("Asia/Tehran"))

    def test_parse_farabourse_notice(self):
        text = """📣 اطلاعیه عرضه اولیه سهام شرکت توسعه صنعتی تراکتورسازی ایران به روش ترکیبی
نماد معاملاتی: #ختوسعه۱
چهارشنبه ۱۴۰۵/۰۹/۱۸ تعداد ۸۵۱,۵۳۵,۰۰۰ سهم عرضه می‌شود.
حداکثر سهمیه هر کد: ۸۵۰ سهم
قیمت ارزش‌گذاری: اعلام خواهد شد"""
        item = parse_ipo_announcement(
            text,
            market="فرابورس",
            source_name="test",
            source_url="https://example.com/notice",
            source_kind="test",
            now=self.now,
        )
        self.assertIsNotNone(item)
        self.assertEqual(item["symbol"], "ختوسعه")
        self.assertEqual(item["date_jalali"], "1405/09/18")
        self.assertEqual(item["total_shares"], "851,535,000 سهم")
        self.assertEqual(item["method"], "ترکیبی")

    def test_parse_tsetmc_title_without_hashtag(self):
        text = """عرضه اولیه سهام به روش ترکیبی در نماد معاملاتی (ختوسعه1)
روز چهارشنبه مورخ 1405/09/18 تعداد 851,535,000 سهم عرضه می‌شود.
قیمت ارزش‌گذاری: 25,000 ریال"""
        item = parse_ipo_announcement(
            text,
            market="فرابورس",
            source_name="TSETMC test",
            source_url="https://www.tsetmc.com/MsgTop",
            source_kind="test",
            now=self.now,
        )
        self.assertIsNotNone(item)
        self.assertEqual(item["symbol"], "ختوسعه")
        self.assertEqual(item["date_iso"], "2026-12-09")
        self.assertEqual(item["price"], "25,000 ریال")


    def test_parse_arzeh1avalieh_structured_suleiman_notice(self):
        text = """🔴🔵⚫️👈 آگهی عرضه اولیه سهام شرکت #تولیدی_و_صنعتی_رسول_اصفهان
🔷👈 نماد: #سلیمان
🔷👈 تعداد سهام قابل عرضه: ۲۳۰،۴۰۰،۰۰۰ سهم معادل ۴٪
🔷👈 حداکثر میزان سهمیه هر فرد: ۵۰۰ سهم
🔷👈 قیمت مبنا: ۱۶،۵۶۱ ریال
🔷👈 دامنه قیمت: ۱۵،۵۶۷ الی ۱۷،۵۵۴ ریال
🔷👈 حداکثر مبلغ مورد نیاز: ۸۷۷،۷۰۰ تومان
🔷👈 تاریخ ثبت سفارش: یکشنبه ۱۴۰۵/۰۹/۲۹ با روش بوک بیلدینگ
🔷👈 ساعت ثبت سفارش: متعاقباً اعلام می‌گردد
🔷👈 مدیر عرضه: شرکت کارگزاری یزدان
🔷👈 متعهد خرید: شرکت تأمین سرمایه امید
@Arzeh1avalieh 👈 کانال عرضه اولیه"""
        item = parse_ipo_announcement(
            text,
            market="نامشخص",
            source_name="Arzeh1avalieh test",
            source_url="https://t.me/Arzeh1avalieh/123",
            source_kind="arzeh1avalieh_telegram",
            now=self.now,
        )
        self.assertIsNotNone(item)
        self.assertEqual(item["symbol"], "سلیمان")
        self.assertEqual(item["company"], "تولیدی و صنعتی رسول اصفهان")
        self.assertEqual(item["date_jalali"], "1405/09/29")
        self.assertEqual(item["date_iso"], "2026-12-20")
        self.assertEqual(item["date_confidence"], "3")
        self.assertEqual(item["total_shares"], "230،400،000 سهم معادل 4٪")
        self.assertEqual(item["quota_per_code"], "500 سهم")
        self.assertEqual(item["price"], "16،561 ریال")
        self.assertEqual(item["price_range"], "15،567 الی 17،554 ریال")
        self.assertEqual(item["max_amount"], "877،700 تومان")
        self.assertEqual(item["method"], "ثبت سفارش (بوک‌بیلدینگ)")
        self.assertEqual(item["offer_manager"], "شرکت کارگزاری یزدان")
        self.assertEqual(item["underwriter"], "شرکت تأمین سرمایه امید")


    def test_parse_agah_broker_notice_format(self):
        text = """#اطلاعیه
📌 عرضه اولیه شرکت تولیدی و صنعتی رسول اصفهان در بورس تهران (#سلیمان)
تاریخ عرضه: روز یکشنبه مورخ ۱۴۰۵/۰۹/۲۹
حداکثر سهمیه هر کد حقیقی و حقوقی: ۵۰۰ سهم
قیمت مبنا: ۱۶،۵۶۱ ریال"""
        item = parse_ipo_announcement(
            text,
            market="بورس تهران",
            source_name="آوای آگاه test",
            source_url="https://t.me/AgahMoshaver/123",
            source_kind="agah_moshaver_telegram",
            now=self.now,
        )
        self.assertIsNotNone(item)
        self.assertEqual(item["symbol"], "سلیمان")
        self.assertEqual(item["company"], "تولیدی و صنعتی رسول اصفهان")
        self.assertEqual(item["quota_per_code"], "500 سهم")
        self.assertEqual(item["date_jalali"], "1405/09/29")

    def test_parse_sdbroker_time_of_offer_phrase(self):
        text = """✅ #عرضه_اولیه سهام شرکت تولیدی و صنعتی رسول اصفهان
✔️ نماد: #سلیمان
🗓 زمان عرضه: یک‌شنبه ۲۹ آذر ۱۴۰۵
قیمت مبنا: ۱۶،۵۶۱ ریال
دامنه قیمت: ۱۵،۵۶۷ الی ۱۷،۵۵۴
📈 حداکثر سهمیه هر کد: ۵۰۰ سهم"""
        item = parse_ipo_announcement(
            text,
            market="بورس تهران",
            source_name="SDBroker test",
            source_url="https://t.me/sdbroker/123",
            source_kind="sdbroker_telegram",
            now=self.now,
        )
        self.assertIsNotNone(item)
        self.assertEqual(item["date_jalali"], "1405/09/29")
        self.assertEqual(item["symbol"], "سلیمان")

    def test_reject_debt_subscription(self):
        text = "اطلاعیه عرضه اولیه اوراق مرابحه؛ پذیره‌نویسی نماد #اکتوور۰۸ از ۱۵ آذر"
        item = parse_ipo_announcement(
            text,
            market="فرابورس",
            source_name="test",
            source_url="https://example.com",
            source_kind="test",
            now=self.now,
        )
        self.assertIsNone(item)

    def test_reject_conference_date_not_offer_date(self):
        text = """اطلاعات حاصل از برگزاری کنفرانس اطلاع رسانی شرکت توسعه صنعتی تراکتورسازی ایران
این کنفرانس در تاریخ ۱۴۰۵/۰۹/۱۴ برگزار شد.
این اطلاعیه پیش از عرضه اولیه سهام شرکت منتشر شده است."""
        item = parse_ipo_announcement(
            text,
            market="فرابورس",
            source_name="Codal test",
            source_url="https://example.com/conference",
            source_kind="test",
            now=self.now,
        )
        self.assertIsNone(item)

    def test_parse_only_explicit_sale_date_when_notice_has_other_date(self):
        text = """اطلاعیه عرضه اولیه سهام شرکت نمونه
تاریخ انتشار اطلاعیه: ۱۴۰۵/۰۹/۱۴
روز عرضه: چهارشنبه ۱۴۰۵/۰۹/۱۸ تعداد ۱۰۰,۰۰۰ سهم عرضه می‌شود.
نماد معاملاتی: #نمونه۱"""
        item = parse_ipo_announcement(
            text,
            market="فرابورس",
            source_name="test",
            source_url="https://example.com/notice",
            source_kind="test",
            now=self.now,
        )
        self.assertIsNotNone(item)
        self.assertEqual(item["date_jalali"], "1405/09/18")

    def test_reject_ipo_text_without_explicit_offer_date(self):
        text = "اطلاعیه عرضه اولیه سهام شرکت نمونه؛ اطلاعیه در تاریخ ۱۴۰۵/۰۹/۱۴ منتشر شد. نماد #نمونه"
        item = parse_ipo_announcement(
            text,
            market="فرابورس",
            source_name="test",
            source_url="https://example.com/notice",
            source_kind="test",
            now=self.now,
        )
        self.assertIsNone(item)


if __name__ == "__main__":
    unittest.main()
