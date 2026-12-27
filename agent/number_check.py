"""Find numbers in a generated article that its source does not contain.

The model sees only the title, description and signals of a source, so any
other number in the text was invented or derived by the model. The check does
not reject an article: rounding and simple arithmetic are legitimate, so the
editor decides. Numbers written as words are read in the source only.
"""

from __future__ import annotations

import re

_SPACES = "\u00a0\u202f\u2009"
_SCALES = {
    "k": 1e3, "тыс": 1e3, "тысяч": 1e3, "thousand": 1e3,
    "m": 1e6, "млн": 1e6, "миллион": 1e6, "million": 1e6,
    "b": 1e9, "bn": 1e9, "млрд": 1e9, "миллиард": 1e9, "billion": 1e9,
    "трлн": 1e12, "триллион": 1e12, "trillion": 1e12,
}
# Digits grouped by thousands, or a plain number with an optional fraction. A
# number glued to a preceding letter or digit (H100, GPT-4, v2.1) is a name.
_NUMBER = re.compile(
    r"(?<![A-Za-zА-Яа-яЁё0-9_])(?<![A-Za-zА-Яа-яЁё0-9][-.,])"
    r"(?P<number>[1-9]\d{0,2}(?:[ ,]\d{3})+(?!\d)(?:\.\d+)?|\d+(?:[.,]\d+)?)"
    r"(?:[ -]?(?P<scale>тысяч|тыс|миллион|млн|миллиард|млрд|триллион|трлн"
    r"|thousand|million|billion|trillion|bn|[KkMB](?![A-Za-zА-Яа-яЁё])))?"
)
_LIST_MARKER = re.compile(r"(?m)^\s*\d+[.)]\s|\(\d\)|(?<=[\s:;])\d\)\s")
# 2D and 3D describe a kind of thing, not a quantity.
_DIMENSIONS = re.compile(r"(?<!\d)[23][- ]?(?:D|Д|d)(?![A-Za-zА-Яа-яЁё])")
_LINKS_AND_CODE = re.compile(r"```.*?```|https?://\S+", re.DOTALL)

_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "twenty": 20, "thirty": 30, "fifty": 50,
    "hundred": 100, "thousand": 1e3, "million": 1e6, "billion": 1e9,
    "один": 1, "одна": 1, "одном": 1, "два": 2, "две": 2, "двух": 2, "три": 3, "трёх": 3, "трех": 3,
    "четыре": 4, "четырёх": 4, "пять": 5, "пяти": 5, "шесть": 6, "шести": 6, "семь": 7, "семи": 7,
    "восемь": 8, "девять": 9, "десять": 10, "десяти": 10, "сто": 100, "тысяча": 1e3, "миллион": 1e6,
}

_MONTHS = ("января", "февраля", "марта", "апреля", "мая", "июня",
           "июля", "августа", "сентября", "октября", "ноября", "декабря")


def _clean(text: str) -> str:
    for space in _SPACES:
        text = text.replace(space, " ")
    text = text.replace("\u2011", "-")
    for pattern in (_LINKS_AND_CODE, _LIST_MARKER, _DIMENSIONS):
        text = pattern.sub(" ", text)
    return text


def _readings(number: str, scale: str | None) -> list[tuple[float, float]]:
    """Every plausible (value, rounding step) of a written number.

    "1,450" is 1450 in English and 1.45 in Russian, so both are kept.
    """
    plain = number.replace(" ", "")
    variants = {plain.replace(",", ".")} if plain.count(",") <= 1 and not ("," in plain and "." in plain) else set()
    if re.fullmatch(r"[1-9]\d{0,2}(?:,\d{3})+(?:\.\d+)?", plain):
        variants.add(plain.replace(",", ""))
    factor = _SCALES[scale.lower()] if scale else 1.0
    result = []
    for variant in variants:
        decimals = len(variant.partition(".")[2])
        result.append((float(variant) * factor, factor * 10 ** -decimals))
    return result


def _source_values(source: str) -> set[float]:
    text = _clean(source)
    values: set[float] = set()
    for match in _NUMBER.finditer(text):
        values.update(value for value, _ in _readings(match["number"], match["scale"]))
        # "2 million" also supports a bare "2"
        values.update(value for value, _ in _readings(match["number"], None))
    # Numbers inside names (GPT-4, Muse-1.5-30B) are in the source as well.
    for digits, scale in re.findall(r"(\d+(?:\.\d+)?)([KkMB](?![A-Za-z]))?", text):
        values.add(float(digits))
        if scale:
            values.add(float(digits) * _SCALES[scale.lower()])
    words = re.findall(r"[a-zа-яё]+", text.lower())
    for index, word in enumerate(words):
        if word in _WORDS:
            values.add(float(_WORDS[word]))
            following = words[index + 1] if index + 1 < len(words) else ""
            if following in _SCALES and len(following) > 2:
                values.add(_WORDS[word] * _SCALES[following])
    return values


def unsupported_numbers(texts: list[str], source: str) -> list[str]:
    """Return numbers from texts, as written, that the source does not support.

    A rounded value is supported: "2,8 млн" matches 2794246 in the source.
    """
    known = _source_values(source)
    found: list[str] = []
    for text in texts:
        for match in _NUMBER.finditer(_clean(text)):
            readings = _readings(match["number"], match["scale"])
            if any(abs(value - other) <= (step / 2 if match["scale"] or step < 1 else 0) * (1 + 1e-9) + 1e-9
                   for value, step in readings for other in known):
                continue
            written = match.group(0).strip()
            if written not in found:
                found.append(written)
    return found


def number_warnings(generated: dict, source_item: dict) -> list[str]:
    """One line per unsupported number for the editor's "check facts" list."""
    published = str(source_item.get("published_at") or "")
    # Only the year: a day or an hour would excuse unrelated small numbers.
    source = " ".join([source_item.get("title") or "", source_item.get("description") or "", published[:4]])
    source += " " + " ".join(str(value) for value in (source_item.get("signals") or {}).values())
    texts = [generated.get(key) or "" for key in ("title", "summary", "kids", "general", "pro")]
    date = re.match(r"\d{4}-(\d\d)-(\d\d)", published)
    if date:
        own_date = re.compile(rf"(?<!\d)0?{int(date[2])} {_MONTHS[int(date[1]) - 1]}")
        texts = [own_date.sub(" ", _clean(text)) for text in texts]
    return [f"Числа «{number}» нет в источнике" for number in unsupported_numbers(texts, source)]
