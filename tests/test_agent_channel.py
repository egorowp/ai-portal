"""Tests for the public Telegram channel posts."""

import io
import json
import unittest
from contextlib import redirect_stdout
from unittest import mock
from urllib.error import HTTPError

from agent import channel

SITE = "https://example.com/portal/"


def digest(count=1, title="Viral"):
    return {"id": "2026-W52", "title": "Дайджест",
            "items": [{"slug": f"n{i}", "title": title} for i in range(count)],
            "library": [{"category": "terms", "slug": "token", "title": "Токен"}]}


class ChannelTests(unittest.TestCase):
    def test_announcement_escapes_html_and_links_the_page(self):
        text = channel.format_announcement(
            {"title": "A <b> & B", "summary": "x < y", "page": "news/a/"}, SITE)
        self.assertEqual(text, "<b>A &lt;b&gt; &amp; B</b>\n\nx &lt; y\n\n"
                               '<a href="https://example.com/portal/news/a/">Читать на сайте</a>')

    def test_long_summary_is_cut_at_a_word(self):
        self.assertEqual(channel.shorten("один два, три", 10), "один два…")

    def test_digest_links_every_item(self):
        text = channel.format_digest(digest(), SITE)
        self.assertIn('1. <a href="https://example.com/portal/news/n0/">Viral</a>', text)
        self.assertIn('<a href="https://example.com/portal/library/terms/token/">Токен</a>', text)
        self.assertIn("https://example.com/portal/digest/2026-W52/", text)

    def test_long_digest_drops_whole_items(self):
        text = channel.format_digest(digest(60, "Т" * 100), SITE)
        self.assertLessEqual(channel.visible_length(text), channel.MESSAGE_LIMIT)
        self.assertEqual(text.count("<a "), text.count("</a>"))
        self.assertIn("Весь выпуск на сайте", text)

    def test_failed_announcement_warns_without_the_token(self):
        error = HTTPError("https://api.telegram.org/botSECRET/sendMessage", 403, "Forbidden", {},
                          io.BytesIO(json.dumps({"description": "bot is not a member"}).encode()))
        output = io.StringIO()
        with mock.patch.object(channel, "urlopen", side_effect=error), \
                mock.patch.object(channel.time, "sleep"), redirect_stdout(output):
            code = channel.post_news([{"title": "A", "summary": "", "page": "news/a/"}], "SECRET", "@c")
        self.assertEqual(code, 0)
        self.assertIn("HTTP 403 bot is not a member", output.getvalue())
        self.assertNotIn("SECRET", output.getvalue())

    def post(self, outcomes, title="A"):
        """Announce one page; returns the API methods called and their bodies."""
        with mock.patch.object(channel, "urlopen", side_effect=outcomes) as opened, \
                mock.patch.object(channel.time, "sleep"), redirect_stdout(io.StringIO()), \
                mock.patch.dict(channel.os.environ, {"SITE_URL": SITE}):
            channel.post_news([{"title": title, "summary": "", "page": "news/a/"}], "t", "@c")
        requests = [call.args[0] for call in opened.call_args_list]
        return [(r.full_url.rsplit("/", 1)[1], json.loads(r.data)) for r in requests]

    def test_announcement_has_the_picture_of_its_page(self):
        [(method, body)] = self.post([mock.MagicMock()])
        self.assertEqual(method, "sendPhoto")
        self.assertEqual(body["photo"], "https://example.com/portal/og/news/a.png")
        self.assertIn("Читать на сайте", body["caption"])

    def test_text_is_sent_when_the_picture_is_refused(self):
        refused = HTTPError("u", 400, "Bad Request", {}, io.BytesIO(b'{"description": "wrong file"}'))
        calls = self.post([refused, mock.MagicMock()])
        self.assertEqual([method for method, _ in calls], ["sendPhoto", "sendMessage"])

    def test_nothing_is_repeated_when_the_answer_is_lost(self):
        self.assertEqual(len(self.post([TimeoutError()])), 1)

    def test_text_too_long_for_a_caption_goes_without_the_picture(self):
        [(method, _)] = self.post([mock.MagicMock()], title="Т" * 1100)
        self.assertEqual(method, "sendMessage")

    def test_digest_is_not_posted_before_its_page_opens(self):
        with mock.patch.object(channel, "wait_for_page", return_value=False), \
                mock.patch.object(channel, "send") as send, redirect_stdout(io.StringIO()):
            self.assertEqual(channel.post_digest(digest(), "t", "@c"), 1)
        send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
