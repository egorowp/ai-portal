"""Fetch the text of a source so that the model writes from it, not from memory.

Only public pages are read: robots.txt is respected, a page that asks not to be
used by AI ("noai") is skipped, and sites that offer an API (Wikipedia, arXiv,
GitHub) are read through it. The text goes into the prompt only. It is never
saved in the repository, because it belongs to its authors.

Every function returns "" instead of raising when a page cannot be read.
"""

from __future__ import annotations

import html
import ipaddress
import json
import re
from html.parser import HTMLParser
from urllib.parse import quote, unquote, urlsplit
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser

from agent.ai_provider_manager import estimate_tokens

ROBOTS_NAME = "AI-Portal-Agent"
USER_AGENT = f"{ROBOTS_NAME}/0.1 (+https://github.com/)"
TIMEOUT_SECONDS = 25
MAX_BYTES = 3_000_000
# A shorter page is a stub, a login wall or an app that needs JavaScript.
MIN_PAGE_CHARS = 400

_robots: dict[str, RobotFileParser | None] = {}


def _download(url: str, accept: str = "*/*") -> tuple[str, str]:
    """Return (content type, body) of an http(s) page."""
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept})
    with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        kind = response.headers.get_content_type()
        if "noai" in (response.headers.get("X-Robots-Tag") or "").lower():
            raise PermissionError("the page asks not to be used by AI")
        charset = response.headers.get_content_charset() or "utf-8"
        return kind, response.read(MAX_BYTES).decode(charset, errors="replace")


def _is_public_address(url: str) -> bool:
    parts = urlsplit(url)
    host = parts.hostname or ""
    if parts.scheme not in {"http", "https"} or "." not in host:
        return False
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return True
    return False


def allowed_by_robots(url: str) -> bool:
    parts = urlsplit(url)
    origin = f"{parts.scheme}://{parts.netloc}"
    if origin not in _robots:
        parser: RobotFileParser | None = RobotFileParser()
        try:
            parser.parse(_download(f"{origin}/robots.txt")[1].splitlines())
        except Exception as exc:
            # No file (404, 410) means no rules. Any other failure means that
            # the rules are unknown, so the page is left alone.
            if getattr(exc, "code", None) in (404, 410):
                parser.parse([])
            else:
                parser = None
        _robots[origin] = parser
    rules = _robots[origin]
    return rules is not None and rules.can_fetch(ROBOTS_NAME, url)


class _PageText(HTMLParser):
    """Collect headings, paragraphs and list items outside page furniture."""

    SKIPPED = {"script", "style", "nav", "footer", "aside", "form", "noscript", "svg", "button",
               "template", "iframe", "figure", "select"}
    BLOCKS = {"p", "li", "h1", "h2", "h3", "h4", "blockquote", "pre", "td", "dd", "dt"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.skipped = 0
        self.article = 0
        self.noai = False
        self.blocks: list[tuple[bool, str]] = []
        self._text: list[str] = []
        self._in_block = 0

    def _flush(self) -> None:
        text = re.sub(r"\s+", " ", "".join(self._text)).strip()
        if text:
            self.blocks.append((self.article > 0, text))
        self._text = []

    def handle_starttag(self, tag, attrs):
        if tag == "meta":
            values = dict(attrs)
            if (values.get("name") or "").lower() == "robots" and "noai" in (values.get("content") or "").lower():
                self.noai = True
        elif tag in self.SKIPPED:
            self.skipped += 1
        elif tag in {"article", "main"}:
            self.article += 1
        elif tag in self.BLOCKS:
            self._flush()
            self._in_block += 1
        elif tag == "br":
            self._text.append(" ")

    def handle_endtag(self, tag):
        if tag in self.SKIPPED:
            self.skipped = max(0, self.skipped - 1)
        elif tag in self.BLOCKS:
            self._flush()
            self._in_block = max(0, self._in_block - 1)
        elif tag in {"article", "main"}:
            self._flush()
            self.article = max(0, self.article - 1)

    def handle_data(self, data):
        if not self.skipped and (self._in_block or self.article):
            self._text.append(data)


def html_to_text(page: str) -> str:
    parser = _PageText()
    parser.feed(page)
    parser.close()
    parser._flush()
    if parser.noai:
        return ""
    inside = "\n".join(text for in_article, text in parser.blocks if in_article)
    return inside if len(inside) >= MIN_PAGE_CHARS else "\n".join(text for _, text in parser.blocks)


def markdown_to_text(text: str) -> str:
    """README without front matter, badges, images, code and link targets."""
    text = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.DOTALL)
    text = re.sub(r"```.*?```|<!--.*?-->", " ", text, flags=re.DOTALL)
    text = re.sub(r"\[?!\[[^\]]*\]\([^)]*\)(?:\]\([^)]*\))?", " ", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    lines = (re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines())
    return "\n".join(line for line in lines if re.search(r"\w", line))


def _wikipedia(host: str, title: str) -> str:
    data = json.loads(_download(
        f"https://{host}/w/api.php?action=query&prop=extracts&explaintext=1&redirects=1"
        f"&format=json&titles={quote(title)}", "application/json")[1])
    pages = (data.get("query") or {}).get("pages") or {}
    return "\n".join(page.get("extract") or "" for page in pages.values()).strip()


def _arxiv(paper: str) -> str:
    import xml.etree.ElementTree as ET
    ns = {"a": "http://www.w3.org/2005/Atom"}
    root = ET.fromstring(_download(f"https://export.arxiv.org/api/query?id_list={quote(paper)}")[1])
    entry = root.find("a:entry", ns)
    if entry is None:
        return ""
    parts = [entry.findtext(f"a:{name}", default="", namespaces=ns) for name in ("title", "summary")]
    return "\n".join(re.sub(r"\s+", " ", part).strip() for part in parts)


def _read(url: str) -> str:
    parts = urlsplit(url)
    host, path = (parts.hostname or "").lower(), parts.path.strip("/")
    if host.endswith("wikipedia.org") and path.startswith("wiki/"):
        return _wikipedia(host, unquote(path[len("wiki/"):]))
    if host.removeprefix("www.") == "arxiv.org" and (match := re.match(r"(?:abs|pdf)/(.+?)(?:\.pdf)?$", path)):
        return _arxiv(match[1])
    if host == "github.com" and re.fullmatch(r"[^/]+/[^/]+", path):
        return markdown_to_text(_download(f"https://api.github.com/repos/{path}/readme",
                                          "application/vnd.github.raw+json")[1])
    if host == "huggingface.co" and re.fullmatch(r"[^/]+/[^/]+", path) and not path.startswith(
            ("blog/", "docs/", "papers/", "spaces/", "datasets/", "collections/", "learn/", "tasks/")):
        url = f"https://huggingface.co/{path}/raw/main/README.md"
    if not allowed_by_robots(url):
        raise PermissionError("robots.txt does not allow this page")
    kind, body = _download(url, "text/html, text/plain, text/markdown;q=0.9")
    if kind in {"text/html", "application/xhtml+xml"}:
        return html_to_text(body)
    return markdown_to_text(body) if kind.startswith("text/") else ""


def fetch_text(url: str) -> str:
    """Readable text of a page, or "" when it is closed, broken or too short."""
    if not _is_public_address(url or ""):
        return ""
    try:
        text = _read(url)
    except Exception as exc:
        print(f"[INFO] source text unavailable: {url}: {type(exc).__name__}: {str(exc)[:120]}")
        return ""
    if len(text) < MIN_PAGE_CHARS:
        print(f"[INFO] source text too short: {url}: {len(text)} chars")
        return ""
    return text


def fit(text: str, tokens: int) -> str:
    """Cut a text to a token budget at the end of a line or a sentence."""
    if estimate_tokens(text) <= tokens:
        return text
    low, high = 0, len(text)
    while low < high:
        middle = (low + high + 1) // 2
        low, high = (middle, high) if estimate_tokens(text[:middle]) <= tokens else (low, middle - 1)
    cut = text[:low]
    end = max(cut.rfind("\n"), cut.rfind(". ") + 1)
    return cut[:end if end > low * 0.7 else low].rstrip() + " […]"


def search_wikipedia(topic: str) -> list[dict]:
    """The best matching article in the Russian and the English Wikipedia."""
    found = []
    for language in ("ru", "en"):
        try:
            data = json.loads(_download(
                f"https://{language}.wikipedia.org/w/api.php?action=query&list=search&srlimit=1&format=json"
                f"&srsearch={quote(topic)}", "application/json")[1])
            title = data["query"]["search"][0]["title"]
        except Exception as exc:
            print(f"[INFO] Wikipedia search ({language}) found nothing for {topic!r}: {type(exc).__name__}")
            continue
        found.append({"title": f"Википедия: {title}",
                      "url": f"https://{language}.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}"})
    return found
