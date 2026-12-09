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


if __name__ == "__main__":
    unittest.main()
