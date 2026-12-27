"""Tests for reading source pages."""

import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from agent import source_text

ARTICLE = "<p>" + "Текст статьи о новой модели. " * 20 + "</p>"
PAGE = f"<html><nav><p>Меню сайта</p></nav><p>Подпишитесь</p><article><h1>Заголовок</h1>{ARTICLE}</article></html>"


class SourceTextTests(unittest.TestCase):
    def setUp(self):
        source_text._robots.clear()

    def fetch(self, url, pages):
        def download(address, accept="*/*"):
            answer = pages.get(address, HTTPError(address, 404, "Not Found", {}, None))
            if isinstance(answer, Exception):
                raise answer
            return answer
        with patch.object(source_text, "_download", side_effect=download) as mocked:
            return source_text.fetch_text(url), [call.args[0] for call in mocked.call_args_list]

    def test_article_is_taken_without_menus(self):
        text, _ = self.fetch("https://site.example/a", {"https://site.example/a": ("text/html", PAGE)})
        self.assertTrue(text.startswith("Заголовок\nТекст статьи"))
        self.assertNotIn("Меню", text)
        self.assertNotIn("Подпишитесь", text)

    def test_robots_rules_are_respected(self):
        rules = ("text/plain", "User-agent: *\nDisallow: /private/")
        pages = {"https://site.example/robots.txt": rules, "https://site.example/private/a": ("text/html", PAGE)}
        text, calls = self.fetch("https://site.example/private/a", pages)
        self.assertEqual((text, calls), ("", ["https://site.example/robots.txt"]))

    def test_unknown_robots_rules_close_the_site(self):
        pages = {"https://site.example/robots.txt": TimeoutError(), "https://site.example/a": ("text/html", PAGE)}
        self.assertEqual(self.fetch("https://site.example/a", pages)[0], "")

    def test_page_that_refuses_ai_is_skipped(self):
        page = PAGE.replace("<html>", '<html><meta name="robots" content="index, noai">')
        self.assertEqual(self.fetch("https://site.example/a", {"https://site.example/a": ("text/html", page)})[0], "")

    def test_local_addresses_and_stubs_are_not_read(self):
        for url in ("http://localhost/a", "http://169.254.169.254/latest", "file:///etc/passwd", ""):
            self.assertEqual(self.fetch(url, {}), ("", []))
        self.assertEqual(self.fetch("https://site.example/a", {
            "https://site.example/a": ("text/html", "<p>Включите JavaScript</p>")})[0], "")

    def test_apis_are_used_where_they_exist(self):
        for url, api in (("https://github.com/org/repo", "https://api.github.com/repos/org/repo/readme"),
                         ("http://arxiv.org/abs/2612.1v1", "https://export.arxiv.org/api/query?id_list=2612.1v1"),
                         ("https://en.wikipedia.org/wiki/BERT_(language_model)", "https://en.wikipedia.org/w/api.php")):
            self.assertTrue(self.fetch(url, {})[1][0].startswith(api), url)

    def test_readme_noise_is_removed(self):
        text = source_text.markdown_to_text(
            "---\nlicense: mit\n---\n# Имя\n[![CI](a.svg)](ci)\n```\npip install x\n```\nСм. [сайт](https://x.example).")
        self.assertEqual(text, "# Имя\nСм. сайт.")

    def test_text_is_cut_at_a_sentence(self):
        cut = source_text.fit("Первое предложение. " * 100, 100)
        self.assertTrue(cut.endswith("предложение. […]"))


if __name__ == "__main__":
    unittest.main()
