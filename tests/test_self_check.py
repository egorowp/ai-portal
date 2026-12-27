"""Tests for the second pass: edits, language checks and page addresses."""

import json
import unittest
from unittest.mock import patch

from agent import library, self_check
from agent import main as agent_main
from agent.ai_provider_manager import GenerationResult, estimate_tokens

TEXTS = {
    "title": "Два партнёра строят спутники",
    "summary": "Компании соединят две вычислительные созвездия.",
    "kids": "Спутники помогают друг другу.",
    "general": "Проект открывает новые возможности. Компании построят 11 спутников.",
    "pro": "Компании построят 40 спутников.",
}


class FakeManager:
    """Returns prepared answers and remembers the requests."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []

    def generate(self, messages, validator=None, counts_toward_limit=True, **_):
        self.calls.append((messages[-1]["content"], counts_toward_limit))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        text = json.dumps(answer, ensure_ascii=False)
        if validator:
            validator(text)
        return GenerationResult(text, "groq", "test-model")


class SelfCheckTests(unittest.TestCase):
    def test_edits_are_applied_and_the_rest_goes_to_the_editor(self):
        manager = FakeManager({"edits": [
            {"field": "summary", "find": "Компании соединят две вычислительные созвездия.",
             "replace": "Компании соединят две спутниковые группировки."},
            {"field": "general", "find": "Проект открывает новые возможности.", "replace": ""},
            {"field": "kids", "find": "Такого предложения нет.", "replace": "Другое.", "reason": "ошибка"},
        ], "fact_check": ["11 спутников", "Запуск в 2031 году"]})
        fixed, claims, comment = self_check.self_check(manager, TEXTS, "They build 11 satellites", ["старое"])
        self.assertEqual(fixed["summary"], "Компании соединят две спутниковые группировки.")
        self.assertEqual(fixed["general"], "Компании построят 11 спутников.")
        self.assertEqual(claims, ["Числа «40» нет в источнике",
                                  "Просто: проверьте фразу «Такого предложения нет.» (ошибка)", "11 спутников"])
        self.assertIn("исправлено мест — 2", comment)
        prompt, counted = manager.calls[0]
        self.assertFalse(counted)
        self.assertIn("Числа «40» нет в источнике", prompt)
        self.assertIn("спутниковая группировка", prompt)

    def test_failed_check_keeps_the_draft_and_warns(self):
        fixed, claims, comment = self_check.self_check(FakeManager(RuntimeError("limit")), TEXTS, "11", ["дата"])
        self.assertEqual(fixed, TEXTS)
        self.assertTrue(claims[0].startswith("Вторая проверка не прошла"))
        self.assertIn("дата", claims)
        self.assertEqual(comment, "Вторая проверка не прошла")

    def test_an_edit_cannot_empty_a_text_or_make_it_english(self):
        for replace in ("", "Satellites help each other in orbit."):
            fixed, applied, failed = self_check.apply_edits(
                TEXTS, [{"field": "kids", "find": TEXTS["kids"], "replace": replace}])
            self.assertEqual((fixed, applied, len(failed)), (TEXTS, 0, 1))

    def test_real_language_mistakes_are_found(self):
        for text in ("текст-картинка диффузионная модель", "имеет открытый вес", "например, , <pad>",
                     "космические AI-созвездия", "Детали в источнике не указаны.", "мoдель"):
            self.assertEqual(len(self_check.style_warnings({"pro": text})), 1, text)
        for text in ("У модели открытые веса.", "Созвездие Ориона видно зимой.", "LLM-модель, UNet и 3D-сцена",
                     "Работает на `a , b`, а не иначе."):
            self.assertEqual(self_check.style_warnings({"pro": text}), [], text)

    def test_special_hyphens_and_spaces_become_ordinary(self):
        self.assertEqual(self_check.tidy(" AI\u2011модель\u202f7  млрд\u200b "), "AI-модель 7 млрд")


class SlugTests(unittest.TestCase):
    def test_russian_headline_gets_a_readable_address(self):
        slug = agent_main.news_slug("ИИ помог найти на снимках «Аполлона-8» вспышку от испытания 1968 года", "id1")
        self.assertEqual(slug, "ii-pomog-najti-na-snimkah-apollona-8-vspyshku-ot-ispytaniya-1968-goda")

    def test_long_headline_is_cut_between_words(self):
        slug = agent_main.news_slug("Hongxin Electronics Unit, Zhejiang Lab and Partner Plan Linked Space AI Constellations", "id1")
        self.assertEqual(slug, "hongxin-electronics-unit-zhejiang-lab-and-partner-plan-linked-space-ai")

    def test_digits_alone_are_not_an_address(self):
        self.assertEqual(agent_main.news_slug("1968", "id1"), "id1")


class ReadSourceTests(unittest.TestCase):
    ITEM = {"url": "https://example.com/a", "description": "Короткий анонс новости. " * 4}

    def test_full_page_is_preferred_and_cut_to_the_budget(self):
        with patch.object(agent_main, "fetch_text", return_value="Предложение о модели. " * 2000):
            text, full = agent_main.read_source(self.ITEM)
        self.assertTrue(full)
        self.assertLessEqual(estimate_tokens(text), agent_main.SOURCE_TOKENS + 5)

    def test_teaser_is_used_when_the_page_is_closed(self):
        with patch.object(agent_main, "fetch_text", return_value=""):
            text, full = agent_main.read_source(self.ITEM)
            self.assertFalse(full)
            self.assertTrue(text.startswith("Короткий анонс"))
            with self.assertRaises(ValueError):
                agent_main.read_source({"url": "https://example.com/a", "description": ""})


class LibrarySourcesTests(unittest.TestCase):
    SOURCES = [{"title": "Первый", "url": "https://a.example/", "text": "a"},
               {"title": "Второй", "url": "https://b.example/", "text": "b"}]

    def test_only_used_sources_are_saved_without_their_text(self):
        self.assertEqual(library.used_sources({"used_sources": [2]}, self.SOURCES),
                         [{"title": "Второй", "url": "https://b.example/"}])
        self.assertEqual(len(library.used_sources({}, self.SOURCES)), 2)

    def test_refusal_needs_no_texts(self):
        self.assertFalse(library.validate_entry('{"enough_data": false}')["enough_data"])

    def test_sources_file_matches_the_topics(self):
        topics = json.loads(library.TOPICS_FILE.read_text(encoding="utf-8"))
        known = {title for titles in topics.values() for title in titles}
        for title, sources in json.loads(library.SOURCES_FILE.read_text(encoding="utf-8")).items():
            self.assertIn(title, known)
            for source in sources:
                self.assertTrue(source["title"].strip() and source["url"].startswith("https://"))

    def test_both_passes_fit_the_free_groq_limit(self):
        """Prompt plus the answer limit must stay below 8000 tokens a minute."""
        topics = json.loads(library.TOPICS_FILE.read_text(encoding="utf-8"))
        titles = [title for group in topics.values() for title in group]
        sources = [{"title": "Источник", "url": "https://a.example/", "text": "Текст. " * 820}]
        estimate = estimate_tokens
        self.assertLess(estimate(sources[0]["text"]), library.SOURCE_TOKENS + 100)
        self.assertLess(estimate(library.build_prompt("terms", "Токен", titles, sources)) + 3500, 8000)
        draft = {**TEXTS, "kids": "Слово. " * 60, "general": "Слово. " * 130, "pro": "Слово. " * 150}
        prompt = self_check.build_check_prompt(draft, library.format_sources(sources), ["Утверждение"] * 6, [])
        self.assertLess(estimate(prompt) + self_check.CHECK_MAX_TOKENS, 8000)


if __name__ == "__main__":
    unittest.main()
