"""Tests for source quality filters, queue ranking and the content contract."""

import json
import unittest
from datetime import datetime, timedelta, timezone

from agent import main as agent_main


def github(title, description, stars=None):
    entry = {"source": "GitHub", "title": title, "description": description}
    if stars is not None:
        entry["signals"] = {"stars": stars}
    return entry


class JunkFilterTests(unittest.TestCase):
    def test_personal_and_coursework_repositories_are_junk(self):
        for entry in (
            github("abhishekbruno/portfolio", "Personal portfolio of a Computer Science student"),
            github("xzhc05s/Sudeep_AI_For_Business_Portfolio", "Applied AI projects"),
            github("ch-mfa/CS3703-AI-Assignment-04", "Exploratory data analysis"),
            github("gzurlo/human-behind-the-machine", "Interactive exploration. IST 343 — Syracuse University."),
            github("malihamehmood9999-afk/AI-Lab", "Lab tasks and assignments for Artificial Intelligence course"),
            github("praharsh005/praharsh005", "B.Tech CSE (AI & ML) student"),
            github("Charity042/Charity042.github.io", "My work in AI automation"),
            github("SignMediatorFlange/luminar-neo-free", "AI photo editing suite"),
            github("PolygonPulse7/evoto-ai-free-2026", "AI photo editing"),
            {"source": "Hugging Face", "title": "dsmarinina/llm-course-hw2-dpo", "description": "Задача: text-generation."},
        ):
            with self.subTest(title=entry["title"]):
                self.assertTrue(agent_main.is_junk(entry))

    def test_real_projects_are_kept(self):
        for entry in (
            github("HKUDS/Game-Anything", "Play Games. Learn Anything", 8583),
            github("taranis-ai/taranis-ai", "Open-source OSINT tool using AI", 900),
            github("acme/runner", "Runs a 70B model on one RTX 4090; ISO 9001 friendly"),
            github("acme/forecast", "Benchmarks for AI 2027 scenarios"),
            {"source": "arXiv", "title": "Homework for agents", "description": "student"},
        ):
            with self.subTest(title=entry["title"]):
                self.assertFalse(agent_main.is_junk(entry))

    def test_small_profile_repository_is_junk(self):
        self.assertTrue(agent_main.is_junk(github("someone/someone", "Data scientist", 3)))

    def test_hacker_news_story_must_be_about_ai(self):
        self.assertTrue(agent_main.is_off_topic(
            {"source": "Hacker News", "title": "Ask HN: How do you organize your monorepo?", "description": ""}))
        self.assertFalse(agent_main.is_off_topic(
            {"source": "Hacker News", "title": "Show HN: Resident – another local LLM app", "description": ""}))
        self.assertFalse(agent_main.is_off_topic({"source": "arXiv", "title": "Quantum attacks", "description": ""}))

    def test_cards_from_old_collectors_are_legacy(self):
        self.assertTrue(agent_main.is_legacy_card(github("a/b", "text")))
        self.assertFalse(agent_main.is_legacy_card(github("a/b", "text", 120)))
        self.assertFalse(agent_main.is_legacy_card({"source": "arXiv", "title": "Paper"}))


class RankingTests(unittest.TestCase):
    def test_popular_item_beats_slightly_fresher_one(self):
        now = datetime.now(timezone.utc)
        quiet = {"source": "Hacker News", "published_at": now.isoformat(), "signals": {"points": 20}}
        popular = {"source": "Hacker News", "published_at": (now - timedelta(hours=6)).isoformat(),
                   "signals": {"points": 800}}
        self.assertGreater(agent_main.priority(popular, now), agent_main.priority(quiet, now))

    def test_sources_take_turns(self):
        now = datetime.now(timezone.utc)
        entries = [{"source": "arXiv", "url": f"arxiv-{index}", "published_at": now.isoformat()}
                   for index in range(4)]
        entries.append({"source": "GitHub", "url": "github", "published_at": (now - timedelta(days=2)).isoformat(),
                        "signals": {"stars": 300}})
        ranked = [entry["url"] for entry in agent_main.rank_queue(entries, now)]
        self.assertEqual(ranked.index("github"), 1)
        self.assertEqual(len(ranked), 5)


class ContentContractTests(unittest.TestCase):
    BASE = {"title": "Новая модель для кода", "summary": "Кратко", "kids": "Просто",
            "general": "Для всех", "pro": "Подробно", "tags": ["AI"]}

    def test_optional_fields_get_defaults(self):
        generated = agent_main.validate_generated_content(json.dumps(self.BASE))
        self.assertEqual(generated["fact_check"], [])
        self.assertTrue(generated["worth_publishing"])
        self.assertEqual(generated["skip_reason"], "")

    def test_fact_check_and_skip_are_parsed(self):
        generated = agent_main.validate_generated_content(json.dumps(
            {**self.BASE, "fact_check": [" 8583 звезды "], "worth_publishing": False, "skip_reason": "портфолио"}))
        self.assertEqual(generated["fact_check"], ["8583 звезды"])
        self.assertFalse(generated["worth_publishing"])
        self.assertEqual(generated["skip_reason"], "портфолио")

    def test_invalid_fact_check_is_rejected(self):
        with self.assertRaises(ValueError):
            agent_main.validate_generated_content(json.dumps({**self.BASE, "fact_check": "одна строка"}))
        with self.assertRaises(ValueError):
            agent_main.validate_generated_content(json.dumps({**self.BASE, "worth_publishing": "yes"}))

    def test_title_must_be_a_russian_headline(self):
        generated = agent_main.validate_generated_content(json.dumps(
            {**self.BASE, "title": " OmniAct: одна политика\n для робота "}))
        self.assertEqual(generated["title"], "OmniAct: одна политика для робота")
        for title in (None, "", "acme/runner", "OmniAct: One Policy", "Новая модель " * 20):
            with self.subTest(title=title), self.assertRaises(ValueError):
                agent_main.validate_generated_content(json.dumps({**self.BASE, "title": title}))

    def test_rejected_source_needs_no_title(self):
        generated = agent_main.validate_generated_content(json.dumps(
            {**self.BASE, "title": "", "worth_publishing": False}))
        self.assertFalse(generated["worth_publishing"])

    def test_texts_must_be_russian(self):
        english = "The paper introduces a camera encoder for spatial reasoning."
        for key in ("summary", "kids", "general", "pro"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                agent_main.validate_generated_content(json.dumps({**self.BASE, key: english}))
        agent_main.validate_generated_content(json.dumps(
            {**self.BASE, "pro": english, "title": "", "worth_publishing": False}))

    def test_names_links_and_code_do_not_make_a_text_english(self):
        self.assertTrue(agent_main.is_russian_text(
            "Модель Nemotron уже можно запустить через библиотеку transformers: https://example.com/a/very/long/english/link/to/the/source\n"
            "```python\nfrom transformers import AutoModelForCausalLM, AutoTokenizer\n```"))

    def test_prompt_gets_only_source_material(self):
        source = agent_main.source_for_prompt({"title": "T", "description": "D", "generation_error": "x",
                                               "retry_after": "y", "signals": {"stars": 5}})
        self.assertEqual(set(source), {"title", "description", "signals"})


if __name__ == "__main__":
    unittest.main()
