# -*- coding: utf-8 -*-
import unittest
from datetime import datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

from main import aggregate_events, _merge_event, process_events


class AggregationTests(unittest.TestCase):
    def event(self, source_kind, date_jalali, date_iso, **extra):
        return {
            "market": "فرابورس",
            "symbol": "ختوسعه",
            "company": "توسعه صنعتی تراکتورسازی ایران",
            "date_jalali": date_jalali,
            "date_iso": date_iso,
            "date_confidence": "3",
            "total_shares": None,
            "quota_per_code": None,
            "price": None,
            "method": "ترکیبی",
            "source_kind": source_kind,
            "source_name": source_kind,
            "source_url": "https://example.com/notice",
            **extra,
        }

    def test_same_symbol_is_aggregated_once_and_higher_rank_wins(self):
        events = [
            self.event("farabourse_telegram", "1405/09/14", "2026-12-05"),
            self.event("tsetmc_supervisor_message", "1405/09/18", "2026-12-09"),
        ]
        result = aggregate_events(events)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["date_jalali"], "1405/09/18")


    def test_unknown_market_notice_merges_with_known_market_notice(self):
        unknown = self.event(
            "arzeh1avalieh_telegram", "1405/09/29", "2026-12-20",
            market="نامشخص", symbol="سلیمان", source_priority=3,
        )
        known = self.event(
            "agah_moshaver_telegram", "1405/09/29", "2026-12-20",
            market="بورس تهران", symbol="سلیمان", source_priority=4,
        )
        result = aggregate_events([unknown, known])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["market"], "بورس تهران")
        self.assertEqual(result[0]["symbol"], "سلیمان")
        self.assertEqual(result[0]["date_jalali"], "1405/09/29")

    def test_equal_rank_date_conflict_is_not_guessed(self):
        events = [
            self.event("tsetmc_supervisor_message", "1405/09/14", "2026-12-05"),
            self.event("tsetmc_supervisor_message", "1405/09/18", "2026-12-09"),
        ]
        result = aggregate_events(events)
        self.assertEqual(len(result), 1)
        self.assertIsNone(result[0]["date_jalali"])
        self.assertIsNone(result[0]["date_iso"])
        self.assertTrue(result[0]["date_conflict"])


    def test_known_market_discovery_migrates_existing_unknown_market_state(self):
        old = self.event(
            "arzeh1avalieh_telegram", "1405/09/29", "2026-12-20",
            market="نامشخص", symbol="سلیمان", source_priority=3,
        )
        state = {"version": 1, "events": {"نامشخص::سلیمان": dict(old)}}
        new = dict(old)
        new.update({
            "market": "بورس تهران",
            "source_kind": "agah_moshaver_telegram",
            "source_name": "آوای آگاه",
            "source_priority": 4,
            "source_url": "https://t.me/AgahMoshaver/123",
        })
        now = datetime(2026, 12, 17, 10, 0, tzinfo=ZoneInfo("Asia/Tehran"))
        with patch("main.send_message") as send:
            changed = process_events([new], state, "token", "chat", now)
        self.assertTrue(changed)
        self.assertEqual(list(state["events"]), ["بورس تهران::سلیمان"])
        self.assertEqual(state["events"]["بورس تهران::سلیمان"]["market"], "بورس تهران")
        send.assert_not_called()

    def test_lower_rank_source_cannot_overwrite_saved_offer_date(self):
        old = self.event("tsetmc_supervisor_message", "1405/09/18", "2026-12-09")
        old["source_priority"] = 4
        new = self.event("farabourse_telegram", "1405/09/14", "2026-12-05")
        new["source_priority"] = 3
        merged, changed = _merge_event(old, new)
        self.assertEqual(merged["date_jalali"], "1405/09/18")
        self.assertEqual(merged["date_iso"], "2026-12-09")
        self.assertNotIn("date_jalali", changed)


if __name__ == "__main__":
    unittest.main()
