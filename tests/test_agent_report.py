"""Tests for the editorial summary and Telegram notification."""

import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from agent import report


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 20, 6, 0, tzinfo=timezone.utc)
        recent = (self.now - timedelta(hours=2)).isoformat()
        old = (self.now - timedelta(days=3)).isoformat()
        self.articles = [
            {"title": "New paper", "source": "arXiv", "status": "review", "generated_at": recent},
            {"title": "Old one", "source": "arXiv", "status": "review", "generated_at": old},
            {"title": "No date", "source": "GitHub", "status": "review"},
            {"title": "Portfolio", "source": "GitHub", "status": "rejected", "review": {"reject_reason": "personal"}},
            {"title": "Empty", "source": "GitHub", "status": "rejected", "review": {"reject_reason": "empty"}},
            {"title": "Legacy", "source": "GitHub", "status": "rejected", "review": {}},
            {"title": "Live", "source": "Hacker News", "status": "published"},
        ]

    def test_report_counts_fresh_items_and_reasons(self):
        result = report.build_report(self.articles, self.now)
        self.assertEqual([item["title"] for item in result["fresh"]], ["New paper"])
        self.assertEqual(result["statuses"]["review"], 3)
        self.assertEqual(result["reject_reasons"]["GitHub"], {"personal": 1, "empty": 1, "unspecified": 1})

    def test_format_mentions_reasons_and_panel(self):
        text = report.format_report(report.build_report(self.articles, self.now), "https://example.com/editorial/")
        self.assertIn("1 новых материалов", text)
        self.assertIn("GitHub: личный или учебный проект — 1, нет содержания — 1", text)
        self.assertNotIn("unspecified", text)
        self.assertIn("https://example.com/editorial/", text)

    def test_notify_is_skipped_without_credentials(self):
        with patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "", "TELEGRAM_CHAT_ID": ""}), \
                patch.object(report, "send_telegram") as send:
            self.assertFalse(report.notify("text"))
        send.assert_not_called()

    def test_notify_failure_does_not_raise(self):
        with patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_CHAT_ID": "c"}), \
                patch.object(report, "send_telegram", side_effect=OSError("down")):
            self.assertFalse(report.notify("text"))


if __name__ == "__main__":
    unittest.main()
