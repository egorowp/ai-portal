"""Tests for the check that marks numbers missing from the source."""

import unittest

from agent.number_check import unsupported_numbers


class UnsupportedNumbersTests(unittest.TestCase):
    def check(self, text, source, expected):
        self.assertEqual(unsupported_numbers([text], source), expected)

    def test_invented_number_is_found(self):
        self.check("Успех 85 % на новых роботах.", "OmniAct trains on one million robot embodiments", ["85"])
        self.check("За 24 дверями прячутся задачи.", "One OWASP LLM Top 10 risk per door, from 1 December", ["24"])

    def test_same_number_in_another_notation_is_supported(self):
        source = "1,450 edges, 63.0% success, one million robots, a 7B model, 25,000 pairs, F1 0,155"
        self.check("1 450 связей, 63,0 %, 1 000 000 роботов, 7 млрд параметров, 25 тыс. пар, 0,155", source, [])
        self.check("1\u202f450 связей и 7\u2011млрд модель", source, [])

    def test_rounding_is_supported_but_a_different_value_is_not(self):
        source = "загрузок: 2794246"
        self.check("Почти 2,8 млн загрузок, около 3 млн", source, [])
        self.check("Уже 2,9 млн загрузок", source, ["2,9 млн"])

    def test_names_dimensions_lists_and_code_are_not_quantities(self):
        self.check("1) 3D-сцена на H100 и GPT-4\n2. запуск\n```python\nmax_length=100\n```", "scene", [])

    def test_numbers_inside_source_names_are_known(self):
        self.check("Модель с 30 млрд параметров", "unsloth/Muse-Glimmer-1.5-30B-GGUF", [])

    def test_words_in_the_source_support_digits(self):
        self.check("6 агентов, 2 режима", "the six agents in two modes", [])


class EveryTextTests(unittest.TestCase):
    def test_every_text_is_checked_and_a_number_is_listed_once(self):
        self.assertEqual(unsupported_numbers(["Ускорение в 40 раз", "В 40 раз", "Python 3.10"], "Runs 13 checks"),
                         ["40", "3.10"])


if __name__ == "__main__":
    unittest.main()
