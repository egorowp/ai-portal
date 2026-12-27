"""The content contract for data/: real files and synthetic broken ones."""

import json
import tempfile
import unittest
from pathlib import Path

from agent import validate_data

GOOD_NEWS = {
    "id": "abc", "slug": "good", "title": "Title", "url": "https://example.com", "status": "published",
    "summary": "S", "content": {"kids": "k", "general": "g", "pro": "p"}, "tags": ["AI"],
    "review": {"history": [], "reject_reason": None},
}


class DataFilesTests(unittest.TestCase):
    def test_repository_data_is_valid(self):
        problems = validate_data.validate()
        self.assertEqual(problems, [], "\n".join(problems))

    def write(self, root: Path, relative: str, record) -> None:
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(record if isinstance(record, str) else json.dumps(record), encoding="utf-8")

    def test_broken_files_are_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory) / "data"
            self.write(data, "news/good.json", GOOD_NEWS)
            self.write(data, "news/twin.json", {**GOOD_NEWS, "id": "twin"})
            self.write(data, "news/broken.json", "{not json")
            self.write(data, "news/empty.json", {**GOOD_NEWS, "slug": "empty", "status": "review",
                                                 "content": {"kids": "", "general": "g", "pro": "p"}})
            self.write(data, "news/status.json", {**GOOD_NEWS, "slug": "status", "status": "draft"})
            self.write(data, "news/reason.json", {**GOOD_NEWS, "slug": "reason", "status": "rejected",
                                                  "review": {"reject_reason": "boring"}})
            self.write(data, "library/terms/token.json", {"slug": "tokens", "title": "Токен", "status": "rejected"})
            self.write(data, "library/tools/links.json", {"slug": "links", "title": "L", "status": "rejected",
                                                          "sources": [{"title": "Bad", "url": "javascript:alert(1)"}]})
            self.write(data, "library/misc/x.json", {"slug": "x", "title": "X", "status": "rejected"})
            self.write(data, "comparisons/bots.json", {
                "slug": "bots", "title": "T", "summary": "S", "status": "published", "stale_after_days": 60,
                "not_checked": [], "related": [], "payment": {"text": "P", "sources": ["a"]},
                "sources": {"a": {"title": "A", "url": "https://e.com", "checked": "вчера"}},
                "services": [{"name": "Bot", "russia": "yes", "table": {"free": "f", "paid": "p", "russia": "r"},
                              "facts": [{"label": "Цена", "text": "1 $", "sources": ["b"]},
                                        {"label": "Права", "text": "Ваши"}]}]})
            self.write(data, "inbox/123.json", {"id": "456", "title": "T", "url": "https://e.com", "source": "arXiv"})
            problems = "\n".join(validate_data.validate(data))
        for expected in (
            "news/broken.json: invalid JSON",
            "news/empty.json: content.kids must be a non-empty string",
            "news/status.json: status 'draft'",
            "news/reason.json: review.reject_reason 'boring' is unknown",
            "share the slug 'good'",
            "library/terms/token.json: slug 'tokens' must match the file name 'token'",
            "library/tools/links.json: sources must be a list",
            "library/misc/x.json: category folder 'misc'",
            "comparisons/bots.json: sources.a.checked must be a date",
            "comparisons/bots.json: Bot: Цена uses the unknown source 'b'",
            "comparisons/bots.json: Bot: Права must name its sources",
            "inbox/123.json: id '456' must match the file name '123'",
        ):
            self.assertIn(expected, problems)

    def test_comparisons_agree_on_check_dates(self):
        def page(slug, checked):
            fact = {"label": "Цена", "text": "1 $", "sources": ["a"]}
            return {"slug": slug, "title": "T", "summary": "S", "status": "published", "stale_after_days": 60,
                    "not_checked": [], "related": [], "payment": fact,
                    "sources": {"a": {"title": "A", "url": "https://e.com", "checked": checked}},
                    "services": [{"name": "Bot", "russia": "yes", "facts": [fact],
                                  "table": {"free": "f", "paid": "p", "russia": "r"}}]}
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory) / "data"
            self.write(data, "comparisons/a.json", page("a", "2026-12-01"))
            self.write(data, "comparisons/b.json", page("b", "2026-12-01"))
            self.assertEqual(validate_data.validate(data), [])
            self.write(data, "comparisons/b.json", page("b", "2026-12-27"))
            self.assertIn("different check dates: 2026-12-01, 2026-12-27", "\n".join(validate_data.validate(data)))

    def test_rejected_articles_need_no_content(self):
        record = {**GOOD_NEWS, "status": "rejected"}
        record.pop("content")
        self.assertEqual(validate_data.check_news(record), [])


if __name__ == "__main__":
    unittest.main()
