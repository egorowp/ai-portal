"""Weekly digest of the best published articles.

    python -m agent.digest            # digest of the last full week (Mon–Sun)
    python -m agent.digest --dry-run  # print it without writing or sending

Writes data/digests/<ISO year>-W<week>.json, which the site shows at
/digest/ and in /digest/rss.xml (usable by RSS-to-email services), and
posts the digest to the Telegram channel when TELEGRAM_BOT_TOKEN and
TELEGRAM_CHANNEL_ID are set. A week that already has a digest, or has
fewer than DIGEST_MIN_ITEMS articles, is skipped.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date, datetime, time as dt_time, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen

from agent.main import env_int, parse_timestamp, priority, save_json

ROOT = Path(__file__).resolve().parents[1]
NEWS = ROOT / "data/news"
LIBRARY = ROOT / "data/library"
DIGESTS = ROOT / "data/digests"
DEFAULT_SITE_URL = "https://egorowp.github.io/ai-portal/"
PUBLIC = {"approved", "published"}
MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля",
          "августа", "сентября", "октября", "ноября", "декабря"]


def last_full_week(today: date) -> tuple[date, date]:
    """Monday and Sunday of the most recent week that has ended."""
    this_monday = today - timedelta(days=today.weekday())
    return this_monday - timedelta(days=7), this_monday - timedelta(days=1)


def period_label(start: date, end: date) -> str:
    if start.month == end.month:
        return f"{start.day}–{end.day} {MONTHS[end.month - 1]} {end.year}"
    if start.year == end.year:
        return f"{start.day} {MONTHS[start.month - 1]} – {end.day} {MONTHS[end.month - 1]} {end.year}"
    return f"{start.day} {MONTHS[start.month - 1]} {start.year} – {end.day} {MONTHS[end.month - 1]} {end.year}"


def published_moment(record: dict) -> datetime | None:
    return (parse_timestamp(record.get("site_published_at"))
            or parse_timestamp(record.get("published_at"))
            or parse_timestamp(record.get("created_at")))


def load(folder: Path, pattern: str) -> list[tuple[Path, dict]]:
    records = []
    for path in sorted(folder.glob(pattern)):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(record, dict) and record.get("status") in PUBLIC:
            records.append((path, record))
    return records


def build_digest(start: date, end: date, news: list[dict], library: list[tuple[str, dict]], size: int) -> dict:
    """Pick the week's best news (freshness + popularity) and new library entries."""
    since = datetime.combine(start, dt_time.min, timezone.utc)
    until = datetime.combine(end + timedelta(days=1), dt_time.min, timezone.utc)

    def in_week(record: dict) -> bool:
        moment = published_moment(record)
        return moment is not None and since <= moment < until

    week_news = [record for record in news if in_week(record)]
    week_news.sort(key=lambda record: priority(record, until), reverse=True)
    week_library = [(category, record) for category, record in library if in_week(record)]
    year, week, _ = start.isocalendar()
    return {
        "id": f"{year}-W{week:02d}",
        "title": f"Дайджест AI Portal: {period_label(start, end)}",
        "period_start": start.isoformat(),
        "period_end": end.isoformat(),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "status": "published",
        "items": [
            {"slug": record["slug"], "title": record["title"], "summary": record.get("summary") or "",
             "source": record.get("source") or ""}
            for record in week_news[:size]
        ],
        "library": [
            {"category": category, "slug": record["slug"], "title": record["title"], "summary": record.get("summary") or ""}
            for category, record in week_library[:5]
        ],
    }


def format_telegram(digest: dict, site_url: str) -> str:
    site = site_url.rstrip("/") + "/"
    lines = [digest["title"], ""]
    for index, item in enumerate(digest["items"], 1):
        lines.append(f"{index}. {item['title']}")
        lines.append(f"{site}news/{item['slug']}/")
    if digest["library"]:
        lines += ["", "Новое в библиотеке:"]
        for item in digest["library"]:
            lines.append(f"• {item['title']} — {site}library/{item['category']}/{item['slug']}/")
    lines += ["", f"Весь дайджест: {site}digest/{digest['id']}/"]
    return "\n".join(lines)[:4000]


def send_telegram(token: str, chat_id: str, text: str) -> None:
    body = json.dumps({"chat_id": chat_id, "text": text, "disable_web_page_preview": True}).encode()
    request = Request(f"https://api.telegram.org/bot{token}/sendMessage", data=body, method="POST",
                      headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=20) as response:
        response.read()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    start, end = last_full_week(datetime.now(timezone.utc).date())
    news = [record for _, record in load(NEWS, "*.json")]
    library = [(path.parent.name, record) for path, record in load(LIBRARY, "*/*.json")]
    digest = build_digest(start, end, news, library, env_int("DIGEST_SIZE", 7, minimum=1))
    site_url = os.getenv("SITE_URL", "").strip() or DEFAULT_SITE_URL
    text = format_telegram(digest, site_url)
    print(text)
    if args.dry_run:
        return 0
    target = DIGESTS / f"{digest['id']}.json"
    if target.exists():
        print(f"[SKIP] digest {digest['id']} already exists")
        return 0
    minimum = env_int("DIGEST_MIN_ITEMS", 3, minimum=1)
    if len(digest["items"]) < minimum:
        print(f"[SKIP] only {len(digest['items'])} articles this week; at least {minimum} needed")
        return 0
    save_json(DIGESTS, digest["id"], digest)
    print(f"[OK] wrote {target.relative_to(ROOT)}")
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    channel = os.getenv("TELEGRAM_CHANNEL_ID", "").strip()
    if token and channel:
        try:
            send_telegram(token, channel, text)
            print("[OK] digest posted to the Telegram channel")
        except Exception as exc:  # The digest is saved; a failed post must not fail the run.
            print(f"[WARN] Telegram channel post failed: {type(exc).__name__}")
    else:
        print("[INFO] Telegram channel is not configured; digest saved only")
    return 0


if __name__ == "__main__":
    sys.exit(main())
