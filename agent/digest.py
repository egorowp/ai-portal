"""Weekly digest of the best published articles.

    python -m agent.digest            # digest of the last full week (Mon–Sun)
    python -m agent.digest --dry-run  # print it without writing or sending

Writes data/digests/<ISO year>-W<week>.json, which the site shows at
/digest/ and in /digest/rss.xml (usable by RSS-to-email services). A week
that already has a digest, or has fewer than DIGEST_MIN_ITEMS articles, is
skipped. agent.channel posts the digest to Telegram after the site is deployed.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, time as dt_time, timedelta, timezone
from pathlib import Path

from agent.channel import format_digest, site_address
from agent.main import env_int, parse_timestamp, priority, save_json

ROOT = Path(__file__).resolve().parents[1]
NEWS = ROOT / "data/news"
LIBRARY = ROOT / "data/library"
DIGESTS = ROOT / "data/digests"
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    start, end = last_full_week(datetime.now(timezone.utc).date())
    news = [record for _, record in load(NEWS, "*.json")]
    library = [(path.parent.name, record) for path, record in load(LIBRARY, "*/*.json")]
    digest = build_digest(start, end, news, library, env_int("DIGEST_SIZE", 7, minimum=1))
    print(format_digest(digest, site_address()))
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
    return 0


if __name__ == "__main__":
    sys.exit(main())
