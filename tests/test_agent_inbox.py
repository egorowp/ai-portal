"""Tests for inbox scheduling and duplicate suppression."""

import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from agent import main as agent_main

DESCRIPTION = "A detailed description of the source material that is long enough to write about."


class InboxTests(unittest.TestCase):
    def test_future_retry_item_is_queued_but_not_ready(self):
        with tempfile.TemporaryDirectory() as directory:
            inbox = Path(directory)
            future = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
            (inbox / "item.json").write_text(
                json.dumps({"description": DESCRIPTION, "url": "https://example.com/a", "retry_after": future}),
                encoding="utf-8",
            )
            with patch.object(agent_main, "INBOX", inbox), patch.dict(
                os.environ, {"INBOX_MAX_ATTEMPTS": "8"}, clear=False
            ):
                ready, queued = agent_main.load_inbox_items(set())
            self.assertEqual(ready, [])
            self.assertEqual(queued, {"https://example.com/a"})

    def test_due_item_is_ready_and_existing_news_is_not(self):
        with tempfile.TemporaryDirectory() as directory:
            inbox = Path(directory)
            old = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
            (inbox / "retry.json").write_text(
                json.dumps({"description": DESCRIPTION, "url": "https://example.com/retry", "retry_after": old}),
                encoding="utf-8",
            )
            (inbox / "published.json").write_text(
                json.dumps({"description": DESCRIPTION, "url": "https://example.com/published"}),
                encoding="utf-8",
            )
            with patch.object(agent_main, "INBOX", inbox):
                ready, queued = agent_main.load_inbox_items({"https://example.com/published"})
            self.assertEqual([item["url"] for item in ready], ["https://example.com/retry"])
            self.assertEqual(queued, {"https://example.com/retry"})
            self.assertFalse((inbox / "published.json").exists())

    def test_exhausted_item_remains_deduplicated(self):
        with tempfile.TemporaryDirectory() as directory:
            inbox = Path(directory)
            (inbox / "exhausted.json").write_text(
                json.dumps({"description": DESCRIPTION, "url": "https://example.com/exhausted", "generation_attempts": 8}),
                encoding="utf-8",
            )
            with patch.object(agent_main, "INBOX", inbox), patch.dict(
                os.environ, {"INBOX_MAX_ATTEMPTS": "8"}, clear=False
            ):
                ready, queued = agent_main.load_inbox_items(set())
            self.assertEqual(ready, [])
            self.assertEqual(queued, {"https://example.com/exhausted"})

    def write(self, inbox: Path, name: str, **fields):
        (inbox / f"{name}.json").write_text(json.dumps(fields), encoding="utf-8")

    def test_stale_and_low_information_items_are_removed(self):
        now = datetime.now(timezone.utc)
        with tempfile.TemporaryDirectory() as directory:
            inbox = Path(directory)
            self.write(inbox, "stale", url="https://example.com/stale", description=DESCRIPTION,
                       published_at=(now - timedelta(days=30)).isoformat())
            self.write(inbox, "placeholder", url="https://example.com/hf", source="Hugging Face",
                       description="Модель из каталога Hugging Face.", published_at=now.isoformat())
            self.write(inbox, "empty", url="https://example.com/empty", source="GitHub",
                       description="", published_at=now.isoformat())
            self.write(inbox, "hn", url="https://example.com/hn", source="Hacker News",
                       title="Show HN: an open-source AI agent", description="", published_at=now.isoformat())
            with patch.object(agent_main, "INBOX", inbox), patch.dict(
                os.environ, {"INBOX_MAX_AGE_DAYS": "14"}, clear=False
            ):
                ready, queued = agent_main.load_inbox_items(set())
            self.assertEqual([item["url"] for item in ready], ["https://example.com/hn"])
            self.assertEqual(queued, {"https://example.com/hn"})
            self.assertEqual(sorted(path.name for path in inbox.iterdir()), ["hn.json"])

    def test_ready_items_are_sorted_newest_first(self):
        now = datetime.now(timezone.utc)
        with tempfile.TemporaryDirectory() as directory:
            inbox = Path(directory)
            for name, hours in (("a", 30), ("b", 1), ("c", 10)):
                self.write(inbox, name, url=f"https://example.com/{name}", description=DESCRIPTION,
                           published_at=(now - timedelta(hours=hours)).isoformat())
            self.write(inbox, "undated", url="https://example.com/undated", description=DESCRIPTION)
            with patch.object(agent_main, "INBOX", inbox):
                ready, _ = agent_main.load_inbox_items(set())
            self.assertEqual(
                [item["url"].rsplit("/", 1)[1] for item in ready],
                ["b", "c", "a", "undated"],
            )

    def test_huggingface_description_uses_catalogue_metadata(self):
        text = agent_main.describe_hf_model({
            "pipeline_tag": "text-generation", "library_name": "transformers",
            "downloads": 1200, "likes": 40, "tags": ["llm", "license:mit", "qwen"],
        })
        self.assertIn("text-generation", text)
        self.assertIn("лайков: 40", text)
        self.assertNotIn("license:mit", text)
        self.assertFalse(agent_main.is_low_information({"source": "Hugging Face", "description": text}))


if __name__ == "__main__":
    unittest.main()
