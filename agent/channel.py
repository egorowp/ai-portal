"""Posts for the public Telegram channel.

    python -m agent.channel news published.json   # announce newly published pages
    python -m agent.channel digest 2026-W52       # post a saved digest once its page is live
    python -m agent.channel digest latest

Add --dry-run to print the posts without sending them. Nothing is sent unless
TELEGRAM_BOT_TOKEN and TELEGRAM_CHANNEL_ID are set. The bot must be an
administrator of the channel. Uses only the standard library: the Pages
workflow runs it without installing requirements.txt.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from html import escape
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DIGESTS = ROOT / "data/digests"
DEFAULT_SITE_URL = "https://aiponyatno.ru/"
SUMMARY_LIMIT = 600
# Telegram allows 4096 characters, not counting the tags and link addresses.
MESSAGE_LIMIT = 4000
# ...and 1024 under a picture.
CAPTION_LIMIT = 1000


def site_address() -> str:
    url = os.getenv("SITE_URL", "").strip() or DEFAULT_SITE_URL
    return re.sub(r"^http:", "https:", url).rstrip("/") + "/"


def link(url: str, text: str) -> str:
    return f'<a href="{escape(url)}">{escape(text, quote=False)}</a>'


def shorten(text: str, limit: int) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(" .,;:—-") + "…"


def visible_length(message: str) -> int:
    return len(re.sub(r"<[^>]+>", "", message))


def format_announcement(item: dict, site: str) -> str:
    """One news article or library entry: {title, summary, page}."""
    in_library = item["page"].startswith("library/")
    parts = [f"<b>{escape(item['title'], quote=False)}</b>"]
    if item.get("summary"):
        parts.append(escape(shorten(item["summary"], SUMMARY_LIMIT), quote=False))
    parts.append(link(site + item["page"], "Читать в библиотеке" if in_library else "Читать на сайте"))
    return "\n\n".join(parts)


def format_digest(digest: dict, site: str) -> str:
    items, library = list(digest["items"]), list(digest.get("library") or [])
    while True:
        lines = [f"<b>{escape(digest['title'], quote=False)}</b>", ""]
        for index, item in enumerate(items, 1):
            url = f"{site}news/{item['slug']}/"
            lines.append(f"{index}. {link(url, item['title'])}")
        if library:
            lines += ["", "<b>Новое в библиотеке</b>"]
            for item in library:
                url = f"{site}library/{item['category']}/{item['slug']}/"
                lines.append(f"• {link(url, item['title'])}")
        lines += ["", link(f"{site}digest/{digest['id']}/", "Весь выпуск на сайте")]
        message = "\n".join(lines)
        # Drop whole lines: cutting the text could break a tag.
        if visible_length(message) <= MESSAGE_LIMIT or len(items) <= 1:
            return message
        items.pop()


def picture(item: dict, site: str) -> str:
    """The picture that the site build draws for a page (site/src/pages/og/)."""
    return f"{site}og/{item['page'].rstrip('/')}.png"


def send(token: str, channel: str, message: str, silent: bool = False, photo: str = "") -> None:
    if photo and visible_length(message) <= CAPTION_LIMIT:
        try:
            call(token, "sendPhoto", {"chat_id": channel, "photo": photo, "caption": message,
                                      "parse_mode": "HTML", "disable_notification": silent})
            return
        except RuntimeError as exc:  # Telegram refused, so nothing was posted: send the text alone.
            print(f"::warning::Telegram did not take {photo}: {exc}")
    call(token, "sendMessage", {
        "chat_id": channel, "text": message, "parse_mode": "HTML",
        # The post already has the title and summary.
        "link_preview_options": {"is_disabled": True},
        "disable_notification": silent,
    })


def call(token: str, method: str, body: dict) -> None:
    request = Request(f"https://api.telegram.org/bot{token}/{method}", data=json.dumps(body).encode(),
                      method="POST", headers={"Content-Type": "application/json"})
    try:
        with urlopen(request, timeout=20) as response:
            response.read()
    except HTTPError as error:
        try:
            reason = json.loads(error.read()).get("description", "")
        except ValueError:
            reason = ""
        raise RuntimeError(f"HTTP {error.code} {reason}".strip()) from None


def wait_for_page(url: str, timeout: float = 900, interval: float = 15) -> bool:
    """Wait until a page that is being deployed opens."""
    deadline = time.monotonic() + timeout
    while True:
        try:
            with urlopen(Request(url, method="HEAD"), timeout=20):
                return True
        except OSError:  # Includes HTTP errors such as 404.
            if time.monotonic() + interval > deadline:
                return False
        time.sleep(interval)


def post_news(items: list[dict], token: str, channel: str) -> int:
    """Announce pages without sound: editors often approve many at once."""
    site, sent = site_address(), 0
    for item in items:
        try:
            send(token, channel, format_announcement(item, site), silent=True, photo=picture(item, site))
            sent += 1
        except Exception as exc:  # The site is already deployed: warn and go on.
            print(f"::warning::Telegram announcement failed for {item['page']}: {describe(exc)}")
        time.sleep(1.5)
    print(f"Announced {sent} of {len(items)} pages in Telegram")
    return 0


def post_digest(digest: dict, token: str, channel: str) -> int:
    site = site_address()
    page = f"{site}digest/{digest['id']}/"
    if not wait_for_page(page):
        print(f"::error::{page} did not open; the digest was not posted to Telegram")
        return 1
    try:
        send(token, channel, format_digest(digest, site))
    except Exception as exc:
        print(f"::error::Telegram digest failed: {describe(exc)}")
        return 1
    print(f"[OK] digest {digest['id']} posted to the Telegram channel")
    return 0


def describe(exc: Exception) -> str:
    """Only our own messages are printed in full: others could contain the token."""
    return str(exc) if type(exc) is RuntimeError else type(exc).__name__


def load_digest(name: str) -> dict | None:
    if name == "latest":
        paths = sorted(DIGESTS.glob("*.json"))
        path = paths[-1] if paths else None
    else:
        path = DIGESTS / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path and path.exists() else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("kind", choices=["news", "digest"])
    parser.add_argument("source", help="JSON file with the pages, or a digest id")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    if args.kind == "news":
        items = json.loads(Path(args.source).read_text(encoding="utf-8"))
        messages = [format_announcement(item, site_address()) for item in items]
    else:
        digest = load_digest(args.source)
        if digest is None:
            print(f"::error::Digest {args.source} not found")
            return 1
        messages = [format_digest(digest, site_address())]
    if args.dry_run:
        print("\n\n---\n\n".join(messages))
        return 0
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    channel = os.getenv("TELEGRAM_CHANNEL_ID", "").strip()
    if not token or not channel:
        print("[INFO] Telegram channel is not configured; nothing sent")
        return 0
    return post_news(items, token, channel) if args.kind == "news" else post_digest(digest, token, channel)


if __name__ == "__main__":
    sys.exit(main())
