"""Tests for the weekly digest."""

import unittest
from datetime import date

from agent import digest


def news(slug, published, points=None, status="published", source="Hacker News"):
    record = {"slug": slug, "title": slug.title(), "summary": f"About {slug}", "source": source,
              "status": status, "site_published_at": published}
    if points is not None:
        record["signals"] = {"points": points}
    return record


class DigestTests(unittest.TestCase):
    def test_last_full_week_is_monday_to_sunday(self):
        self.assertEqual(digest.last_full_week(date(2026, 12, 28)), (date(2026, 12, 21), date(2026, 12, 27)))
        self.assertEqual(digest.last_full_week(date(2026, 12, 25)), (date(2026, 12, 14), date(2026, 12, 20)))

    def test_period_label_in_russian(self):
        self.assertEqual(digest.period_label(date(2026, 12, 21), date(2026, 12, 27)), "21–27 декабря 2026")
        self.assertEqual(digest.period_label(date(2026, 11, 30), date(2026, 12, 6)), "30 ноября – 6 декабря 2026")
        self.assertEqual(digest.period_label(date(2026, 12, 28), date(2027, 1, 3)), "28 декабря 2026 – 3 января 2027")

    def test_digest_keeps_the_week_and_ranks_by_popularity(self):
        records = [
            news("quiet", "2026-12-26T10:00:00Z", points=20),
            news("viral", "2026-12-22T10:00:00Z", points=900),
            news("too-early", "2026-12-20T23:59:00Z", points=900),
            news("next-week", "2026-12-28T00:00:00Z", points=900),
        ]
        library = [("terms", {"slug": "token", "title": "Токен", "summary": "s", "site_published_at": "2026-12-23T09:00:00Z"})]
        result = digest.build_digest(date(2026, 12, 21), date(2026, 12, 27), records, library, size=7)
        self.assertEqual(result["id"], "2026-W52")
        self.assertEqual([item["slug"] for item in result["items"]], ["viral", "quiet"])
        self.assertEqual(result["library"][0]["slug"], "token")
        self.assertEqual(result["title"], "Дайджест AI Portal: 21–27 декабря 2026")

    def test_telegram_text_links_every_item(self):
        result = digest.build_digest(date(2026, 12, 21), date(2026, 12, 27),
                                     [news("viral", "2026-12-22T10:00:00Z", points=900)], [], size=7)
        text = digest.format_telegram(result, "https://example.com/portal")
        self.assertIn("1. Viral\nhttps://example.com/portal/news/viral/", text)
        self.assertIn("https://example.com/portal/digest/2026-W52/", text)


if __name__ == "__main__":
    unittest.main()
