"""Editorial summary after an agent run, optionally sent to Telegram.

    python -m agent.report            # print the summary, notify if configured
    python -m agent.report --failed   # notify that the agent run failed

Telegram is used only when TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
NEWS = ROOT / "data/news"
LIBRARY = ROOT / "data/library"
COMPARISONS = ROOT / "data/comparisons"
# Editors hear about ageing facts this long before readers see a warning.
RECHECK_NOTICE_DAYS = 14
DEFAULT_SITE_URL = "https://aiponyatno.ru/"

# Keys must match REJECT_REASONS in editorial-api/src/review.ts.
REJECT_REASONS = {
    "personal": "личный или учебный проект",
    "empty": "нет содержания",
    "off_topic": "не про ИИ",
    "not_interesting": "неинтересно читателям",
    "duplicate": "дубль",
    "factual": "фактические ошибки",
    "spam": "реклама или пиратство",
    "other": "другое",
}


def parse_time(value) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def load_articles(folder: Path = NEWS, pattern: str = "*.json") -> list[dict]:
    articles = []
    for path in sorted(folder.glob(pattern)):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(record, dict):
            articles.append(record)
    return articles


def build_report(articles: list[dict], now: datetime, window_hours: int = 26) -> dict:
    """Count statuses, articles generated in the window and rejection reasons."""
    since = now - timedelta(hours=window_hours)
    statuses = Counter(article.get("status") or "unknown" for article in articles)
    fresh = [
        article for article in articles
        if article.get("status") == "review" and (parse_time(article.get("generated_at")) or since) > since
    ]
    reasons: dict[str, Counter] = defaultdict(Counter)
    for article in articles:
        if article.get("status") != "rejected":
            continue
        reason = (article.get("review") or {}).get("reject_reason") or "unspecified"
        reasons[article.get("source") or "unknown"][reason] += 1
    return {
        "statuses": dict(statuses),
        "fresh": [{"title": article.get("title") or "", "source": article.get("source") or ""} for article in fresh],
        "reject_reasons": {source: dict(counter) for source, counter in reasons.items()},
    }


def sources_to_recheck(comparisons: list[dict], now: datetime) -> list[dict]:
    """Official pages behind the service comparisons that are due for another look, oldest first."""
    due: dict[str, dict] = {}
    for comparison in comparisons:
        if comparison.get("status") not in {"approved", "published"}:
            continue
        limit = comparison.get("stale_after_days", 60) - RECHECK_NOTICE_DAYS
        for source in (comparison.get("sources") or {}).values():
            checked = parse_time(source.get("checked"))
            if checked and (now - checked).days >= limit:
                due[source["url"]] = source
    return sorted(due.values(), key=lambda source: source["checked"])


def format_recheck(sources: list[dict]) -> str:
    lines = [f"Сравнения ИИ-сервисов: пора перепроверить страницы ({len(sources)})."]
    lines += [f"• {source['title']}, проверено {source['checked']}: {source['url']}" for source in sources[:10]]
    if len(sources) > 10:
        lines.append(f"…и ещё {len(sources) - 10}")
    lines.append("Новые цены и дату проверки впишите в data/comparisons/.")
    return "\n".join(lines)


def format_report(report: dict, editorial_url: str, library_fresh: int = 0) -> str:
    statuses = report["statuses"]
    lines = []
    fresh = report["fresh"]
    if fresh:
        lines.append(f"AI Portal: {len(fresh)} новых материалов на проверке.")
        lines.extend(f"• {item['title'][:120]} ({item['source']})" for item in fresh[:10])
        if len(fresh) > 10:
            lines.append(f"…и ещё {len(fresh) - 10}")
    else:
        lines.append("AI Portal: новых материалов на проверке нет.")
    lines.append(
        f"Всего на проверке: {statuses.get('review', 0)}, на доработке: {statuses.get('revision', 0)}, "
        f"опубликовано: {statuses.get('published', 0)}, отклонено: {statuses.get('rejected', 0)}."
    )
    reasons = report["reject_reasons"]
    labelled = {source: counter for source, counter in reasons.items()
                if any(key != "unspecified" for key in counter)}
    if labelled:
        lines.append("Причины отклонений по источникам:")
        for source, counter in sorted(labelled.items()):
            parts = [f"{REJECT_REASONS.get(key, key)} — {count}"
                     for key, count in sorted(counter.items(), key=lambda pair: -pair[1]) if key != "unspecified"]
            lines.append(f"• {source}: " + ", ".join(parts))
    if library_fresh:
        lines.append(f"Библиотека: {library_fresh} новых статей на проверке (раздел «Библиотека» в панели).")
    lines.append(f"Редакторская панель: {editorial_url}")
    return "\n".join(lines)


def send_telegram(token: str, chat_id: str, text: str) -> None:
    data = urlencode({"chat_id": chat_id, "text": text[:4000], "disable_web_page_preview": "true"}).encode()
    request = Request(f"https://api.telegram.org/bot{token}/sendMessage", data=data, method="POST")
    with urlopen(request, timeout=20) as response:
        response.read()


def notify(text: str) -> bool:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        print("[INFO] Telegram is not configured; summary printed only")
        return False
    try:
        send_telegram(token, chat_id, text)
    except Exception as exc:  # A failed notification must not fail the run.
        print(f"[WARN] Telegram notification failed: {type(exc).__name__}")
        return False
    print("[OK] Telegram notification sent")
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--failed", action="store_true", help="report that the agent run failed")
    args = parser.parse_args(argv)
    site_url = os.getenv("SITE_URL", "").strip() or DEFAULT_SITE_URL
    editorial_url = os.getenv("EDITORIAL_URL", "").strip() or f"{site_url.rstrip('/')}/editorial/"
    if args.failed:
        run_url = os.getenv("RUN_URL", "").strip()
        text = "AI Portal: запуск агента завершился ошибкой." + (f"\nЛог: {run_url}" if run_url else "")
        print(text)
        notify(text)
        return 0
    now = datetime.now(timezone.utc)
    report = build_report(load_articles(), now)
    library_fresh = len(build_report(load_articles(LIBRARY, "*/*.json"), now)["fresh"])
    text = format_report(report, editorial_url, library_fresh)
    print(text)
    if report["fresh"] or library_fresh or os.getenv("TELEGRAM_NOTIFY_ALWAYS", "").strip().lower() in {"1", "true", "yes"}:
        notify(text)
    # Its own message once a week, so that the daily summary stays short.
    recheck = sources_to_recheck(load_articles(COMPARISONS), now)
    if recheck:
        text = format_recheck(recheck)
        print(text)
        if now.weekday() == 0:
            notify(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
