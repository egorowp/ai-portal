"""Generate evergreen library entries from config/library_topics.json.

    python -m agent.library

Each run writes up to LIBRARY_MAX_PER_RUN (default 2) new entries to
data/library/<category>/<slug>.json with status "review". Topics that already
have a file in any status, including rejected ones, are skipped, so editors
decide once per topic.
"""

from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path

from agent.ai_provider_manager import AIProviderManager
from agent.main import DELAY_BETWEEN, env_int, is_russian_text, save_json, strip_fences

ROOT = Path(__file__).resolve().parents[1]
LIBRARY = ROOT / "data/library"
TOPICS_FILE = ROOT / "config/library_topics.json"

CATEGORY_BRIEFS = {
    "terms": "словарная статья о понятии искусственного интеллекта",
    "models": "справка о модели или семействе моделей: кто разработал, для чего, чем известна",
    "tools": "справка об инструменте: для чего нужен, кто им пользуется, как начать",
    "guides": "практическое руководство с понятными шагами",
    "cases": "рассказ о применении ИИ в реальной области: задача, подход, ограничения",
}

TRANSLIT = dict(zip(
    "абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
    ["a", "b", "v", "g", "d", "e", "e", "zh", "z", "i", "j", "k", "l", "m", "n", "o", "p", "r", "s", "t",
     "u", "f", "h", "c", "ch", "sh", "shch", "", "y", "", "e", "yu", "ya"],
))


def slugify(title: str) -> str:
    """Latin slug in the style of the existing entries (bolshaya-yazykovaya-model)."""
    text = "".join(TRANSLIT.get(char, char) for char in title.lower())
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:80] or "entry"


def existing_titles() -> dict[str, str]:
    """Lower-cased title -> title of every library file, in any status."""
    titles: dict[str, str] = {}
    for path in LIBRARY.glob("*/*.json"):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(record, dict) and isinstance(record.get("title"), str):
            titles[record["title"].strip().lower()] = record["title"].strip()
    return titles


def pending_topics(topics: dict[str, list[str]]) -> list[tuple[str, str]]:
    """Topics without a library file, alternating categories."""
    known = existing_titles()
    queues = {
        category: [title for title in titles
                   if title.strip().lower() not in known
                   and not (LIBRARY / category / f"{slugify(title)}.json").exists()]
        for category, titles in topics.items() if category in CATEGORY_BRIEFS
    }
    ordered = []
    for index in range(max((len(queue) for queue in queues.values()), default=0)):
        for category, queue in queues.items():
            if index < len(queue):
                ordered.append((category, queue[index]))
    return ordered


def validate_entry(raw: str) -> dict:
    try:
        data = json.loads(strip_fences(raw))
    except json.JSONDecodeError as exc:
        raise ValueError(f"AI response contains invalid JSON ({exc.msg})") from exc
    if not isinstance(data, dict):
        raise ValueError("AI response must be a JSON object")
    for key in ("summary", "kids", "general", "pro"):
        if not isinstance(data.get(key), str) or not data[key].strip():
            raise ValueError(f"AI response field '{key}' must be a non-empty string")
        if not is_russian_text(data[key]):
            raise ValueError(f"AI response field '{key}' must be written in Russian")
    for key in ("related", "fact_check"):
        value = data.get(key, [])
        if not isinstance(value, list) or not all(isinstance(item, str) and item.strip() for item in value):
            raise ValueError(f"AI response field '{key}' must be a list of non-empty strings")
        data[key] = [item.strip() for item in value]
    return data


def build_prompt(category: str, title: str, known_titles: list[str]) -> str:
    return f"""
Ты — редактор русскоязычного образовательного портала об искусственном интеллекте.
Напиши материал для раздела «Библиотека»: {CATEGORY_BRIEFS[category]}.

Тема: «{title}».

Материал состоит из трёх самостоятельных версий:
- kids — для школьника 8–14 лет: простые слова, понятная аналогия, 3–5 предложений;
- general — для широкой аудитории: суть, зачем это нужно, примеры, 1–2 абзаца;
- pro — для разработчиков: технические детали, термины, ограничения, 1–3 абзаца.
summary — одно-два предложения: что это такое.
Все тексты, включая pro, пиши на русском языке; в оригинале оставляй только
названия, код и термины без устоявшегося перевода.

ДОСТОВЕРНОСТЬ:
- Пиши только то, в чём уверен. Это справочный материал, он должен оставаться верным долго.
- Не называй номера версий, цены, даты выхода, размеры моделей и результаты
  бенчмарков, если не уверен в них полностью; лучше описать без цифр.
- Не выдумывай ссылки, цитаты и исследования.
- fact_check — массив утверждений из твоего текста, которые редактор должен проверить:
  даты, цифры, названия организаций и авторов, сравнения. Если нечего проверять — пустой массив.
- related — до 5 названий связанных материалов библиотеки. Выбирай из этого списка
  точные названия: {json.dumps(known_titles, ensure_ascii=False)}.

Верни ровно один JSON-объект без Markdown и пояснений:
{{"summary": "...", "kids": "...", "general": "...", "pro": "...", "related": ["..."], "fact_check": ["..."]}}
"""


def main() -> int:
    topics = json.loads(TOPICS_FILE.read_text(encoding="utf-8"))
    pending = pending_topics(topics)
    limit = env_int("LIBRARY_MAX_PER_RUN", 2)
    print(f"Library: {len(pending)} topics without an entry; limit {limit} per run")
    if not pending or limit == 0:
        return 0
    manager = AIProviderManager()
    manager.max_generations = limit
    if not manager.providers:
        print("[INFO] no AI providers configured; library generation skipped")
        return 0
    all_titles = sorted({title for titles in topics.values() for title in titles}
                        | set(existing_titles().values()))
    written = 0
    try:
        for category, title in pending:
            if written >= limit:
                break
            try:
                result = manager.generate(
                    messages=[
                        {"role": "system", "content": "You are a careful Russian-language AI editor. Return exactly one valid JSON object."},
                        {"role": "user", "content": build_prompt(category, title, [t for t in all_titles if t != title])},
                    ],
                    temperature=0.2,
                    max_tokens=env_int("AI_MAX_TOKENS", 3500, minimum=1),
                    validator=validate_entry,
                )
                data = validate_entry(result.text)
            except Exception as exc:
                print(f"[WARN] library {category}/{title}: {type(exc).__name__}: {exc}"[:300])
                continue
            now = datetime.now(timezone.utc).isoformat()
            slug = slugify(title)
            entry = {
                "slug": slug,
                "title": title,
                "summary": data["summary"].strip(),
                "content": {key: data[key].strip() for key in ("kids", "general", "pro")},
                "related": data["related"][:5],
                "fact_check": data["fact_check"],
                "tags": [],
                "status": "review",
                "source": "ai-agent",
                "created_at": now,
                "generated_at": now,
                "ai_provider": result.provider,
                "ai_model": result.model,
                "review": {
                    "assigned_to": None, "reviewed_by": None, "reviewed_at": None,
                    "decision": None, "comment": None, "revision": 0,
                    "history": [{
                        "action": "generated", "status": "review", "actor": "ai-agent",
                        "timestamp": now, "comment": f"Generated by {result.provider} ({result.model})",
                    }],
                },
            }
            save_json(LIBRARY / category, slug, entry)
            written += 1
            print(f"[OK] library {category}/{slug}: provider={result.provider} model={result.model}")
            time.sleep(DELAY_BETWEEN)
    finally:
        manager.close()
    print(f"Library run complete. Wrote {written} entries for editorial review.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
