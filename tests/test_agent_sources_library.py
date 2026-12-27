"""Tests for feed sources and library generation helpers."""

import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from agent import library
from agent import main as agent_main

RSS = """<?xml version="1.0"?><rss version="2.0"><channel><title>Хабр</title>
<item><title>Few-shot для ИИ-агента</title><link>https://habr.com/ru/articles/1/</link>
<description><![CDATA[<p>Проверяем, помогают ли примеры агенту.</p><a href="x">Читать далее</a>]]></description>
<pubDate>Tue, 27 Oct 2026 04:30:38 GMT</pubDate></item></channel></rss>"""

ATOM = """<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"><title>Lab</title>
<entry><title>New model</title><link rel="alternate" href="https://lab.example/post"/>
<summary>We release a model.</summary><published>2026-12-22T14:02:46Z</published></entry></feed>"""


class FeedTests(unittest.TestCase):
    def test_rss_is_parsed_and_read_more_removed(self):
        [entry] = agent_main.parse_feed(RSS)
        self.assertEqual(entry["url"], "https://habr.com/ru/articles/1/")
        self.assertEqual(entry["description"], "Проверяем, помогают ли примеры агенту.")
        self.assertEqual(entry["published_at"], "2026-10-27T04:30:38+00:00")

    def test_atom_is_parsed(self):
        [entry] = agent_main.parse_feed(ATOM)
        self.assertEqual(entry["title"], "New model")
        self.assertEqual(entry["url"], "https://lab.example/post")
        self.assertEqual(entry["published_at"], "2026-12-22T14:02:46Z")

    def test_feed_with_html_entities_and_bom_is_parsed(self):
        broken = "\ufeff\n" + ATOM.replace("New model", "New&nbsp;model&mdash;v2 &amp; more\x0b")
        [entry] = agent_main.parse_feed(broken)
        self.assertEqual(entry["title"], "New\u00a0model\u2014v2 & more")
        self.assertEqual(entry["url"], "https://lab.example/post")

    def test_collect_feeds_tags_source_and_priority(self):
        config = {"feeds": [
            {"name": "Хабр: ИИ", "url": "https://habr.example/rss", "priority": 60, "language": "ru"},
            {"name": "Broken", "url": "https://broken.example/rss"},
        ]}

        def fake_get(url):
            if "broken" in url:
                raise OSError("down")
            return RSS

        with patch.object(agent_main, "get_text", side_effect=fake_get):
            [entry] = agent_main.collect_feeds(10, config)
        self.assertEqual(entry["source"], "Хабр: ИИ")
        self.assertEqual(entry["signals"], {"priority": 60})
        self.assertEqual(entry["language"], "ru")
        self.assertAlmostEqual(agent_main.popularity(entry), 0.6)

    def test_ai_only_feed_is_filtered_before_the_limit(self):
        titles = ["Lexar Launches SD Cards", "Zhipu Releases GLM-5.4", "Gas Plant Opens",
                  "Homegrown tech uses AI to assist vessels", "Tencent Ships AI Gateway"]
        rss = "<rss><channel>" + "".join(
            f"<item><title>{title}</title><link>https://news.example/{index}</link>"
            "<description>Short text.</description><pubDate>2026-12-24 00:00:00.0</pubDate></item>"
            for index, title in enumerate(titles)) + "</channel></rss>"
        feed = {"name": "News", "url": "https://news.example/rss", "max_items": 2}
        with patch.object(agent_main, "get_text", return_value=rss):
            filtered = agent_main.collect_feeds(10, {"feeds": [{**feed, "ai_only": True}]})
            plain = agent_main.collect_feeds(10, {"feeds": [feed]})
        self.assertEqual([entry["title"] for entry in filtered], [titles[1], titles[3]])
        self.assertEqual([entry["title"] for entry in plain], titles[:2])
        # Korea.net dates are not RFC 822; the age filter still needs them.
        self.assertIsNotNone(agent_main.parse_timestamp(filtered[0]["published_at"]))

    def test_feed_cards_are_not_legacy_or_junk(self):
        entry = {"source": "OpenAI", "title": "Student project", "signals": {"priority": 85}}
        self.assertFalse(agent_main.is_legacy_card(entry))
        self.assertFalse(agent_main.is_junk(entry))


class LibraryTests(unittest.TestCase):
    def test_slug_matches_existing_style(self):
        self.assertEqual(library.slugify("Большая языковая модель"), "bolshaya-yazykovaya-model")
        self.assertEqual(library.slugify("RAG — генерация с поиском"), "rag-generaciya-s-poiskom")

    def test_pending_topics_skip_existing_and_alternate_categories(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "terms").mkdir()
            (root / "terms" / "prompt.json").write_text(json.dumps({"title": "Промпт", "status": "rejected"}), encoding="utf-8")
            with patch.object(library, "LIBRARY", root):
                pending = library.pending_topics({
                    "terms": ["Промпт", "Токен", "Эмбеддинг"], "models": ["GPT"], "unknown": ["X"],
                })
        self.assertEqual(pending, [("terms", "Токен"), ("models", "GPT"), ("terms", "Эмбеддинг")])

    def test_entry_validation(self):
        data = library.validate_entry(json.dumps({"summary": "Кратко", "kids": "Просто", "general": "Для всех", "pro": "Подробно"}))
        self.assertEqual(data["related"], [])
        self.assertEqual(data["fact_check"], [])
        with self.assertRaises(ValueError):
            library.validate_entry(json.dumps({"summary": "Кратко", "kids": "", "general": "Для всех", "pro": "Подробно"}))
        with self.assertRaises(ValueError):
            library.validate_entry(json.dumps({"summary": "Кратко", "kids": "Просто", "general": "Для всех", "pro": "Подробно", "related": "GPT"}))

    def test_topics_file_is_valid(self):
        topics = json.loads(library.TOPICS_FILE.read_text(encoding="utf-8"))
        self.assertTrue(set(topics) <= set(library.CATEGORY_BRIEFS))
        slugs = [library.slugify(title) for titles in topics.values() for title in titles]
        self.assertEqual(len(slugs), len(set(slugs)))


if __name__ == "__main__":
    unittest.main()
