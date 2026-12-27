from __future__ import annotations

import json
import math
import os
import re
import hashlib
import time
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

from agent.ai_provider_manager import AIProviderManager, AIProviderError
from agent.number_check import number_warnings

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / "config/sources.json").read_text(encoding="utf-8"))
INBOX = ROOT / "data/inbox"
NEWS = ROOT / "data/news"
USER_AGENT = "AI-Portal-Agent/0.1 (+https://github.com/)"

def env_int(name: str, default: int, minimum: int = 0) -> int:
    try:
        return max(minimum, int(os.getenv(name, "").strip() or default))
    except (TypeError, ValueError):
        print(f"[WARN] invalid {name}; using default {default}")
        return default


def env_float(name: str, default: float, minimum: float = 0.0) -> float:
    try:
        return max(minimum, float(os.getenv(name, "").strip() or default))
    except (TypeError, ValueError):
        print(f"[WARN] invalid {name}; using default {default}")
        return default


DELAY_BETWEEN = env_float("GENERATION_DELAY", 4.0)


def get_json(url: str):
    req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urlopen(req, timeout=25) as response:
        return json.loads(response.read().decode("utf-8"))


def get_text(url: str):
    req = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(req, timeout=25) as response:
        return response.read().decode("utf-8", errors="replace")


def clean_text(value: str, limit: int = 1200) -> str:
    value = re.sub(r"<[^>]+>", " ", value or "")
    value = re.sub(r"\s+", " ", value).strip()
    return value[:limit]


def stable_id(url: str) -> str:
    return hashlib.sha256(url.strip().lower().encode()).hexdigest()[:16]


def item(title, url, source, description="", published_at=None, tags=None, signals=None):
    url = (url or "").strip()
    if not url:
        return None
    entry = {
        "id": stable_id(url),
        "slug": re.sub(r"[^a-z0-9-]+", "-", (title or "item").lower()).strip("-")[:70] or stable_id(url),
        "title": clean_text(title, 240) or "Без названия",
        "url": url,
        "source": source,
        "published_at": published_at,
        "description": clean_text(description),
        "tags": tags or ["искусственный интеллект"],
        "status": "review",
        "created_at": datetime.now(timezone.utc).isoformat()
    }
    clean_signals = {key: value for key, value in (signals or {}).items()
                     if isinstance(value, int) and not isinstance(value, bool)}
    if clean_signals:
        entry["signals"] = clean_signals
    return entry


# Placeholder descriptions written by older collector versions carry no
# information for the model and produce empty articles.
LOW_INFORMATION_DESCRIPTIONS = {"модель из каталога hugging face."}
# Hacker News link posts usually have no text; their quality signal is the
# points threshold applied at collection time instead.
DESCRIPTION_OPTIONAL_SOURCES = {"Hacker News"}


def is_low_information(entry: dict) -> bool:
    """Return True when a card has too little source text to write about."""
    if entry.get("source") in DESCRIPTION_OPTIONAL_SOURCES:
        return False
    description = clean_text(entry.get("description") or "")
    if description.lower() in LOW_INFORMATION_DESCRIPTIONS:
        return True
    return len(description) < env_int("INBOX_MIN_DESCRIPTION_CHARS", 60)


# Signs of personal, coursework or pirated repositories and models. Editors
# rejected these as "personal, not interesting"; they never make good news.
# Word boundaries treat "_" as a separator, so "AI_For_Business_Portfolio" matches.
_B, _E = r"(?<![a-z0-9])", r"(?![a-z0-9])"
JUNK_PATTERNS = [re.compile(pattern.replace("<", _B).replace(">", _E), re.IGNORECASE) for pattern in (
    r"<portfolio>",
    r"<home ?works?>", r"<hw\d*>", r"<assignments?>", r"<coursework>",
    r"<lab (?:tasks?|works?|assignments?)>", r"<practicum>", r"<final project>",
    r"<(?:for|of|in) (?:our|the|my|a)? ?[\w&'’ ]{0,60}(?:course|class)>", r"<class [xvi]+>",
    r"<mata kuliah>", r"<unidade curricular>",
    r"<my (?:bs |learning |ai |ml |programming )?journey>", r"<learning journey>",
    r"<about me>", r"<hi,? i'?m>", r"<profile readme>", r"<github profile>", r"<intro readme>",
    r"<personal (?:website|projects?)>",
    r"<(?:undergraduate|graduate|cse|cs|it)? ?student>", r"<b\.?tech>", r"<semester>",
    r"<class for the>", r"<taught by>", r"<thesis>",
    r"<crack(?:ed)?>", r"<keygen>", r"<activator>", r"<license key>", r"<free download>",
)]
# University course codes such as CSA1702, CS3703, IST 343. Case-sensitive;
# years and hardware or standard names (RTX 4090, ISO 9001) are not codes.
COURSE_CODE = re.compile(
    r"(?<![A-Za-z0-9])(?!(?:RTX|GTX|ISO|RFC|CVE|IEEE|GPT|MI|RX)[- ]?\d)[A-Z]{2,4}[- ]?"
    r"(?!(?:19|20)\d\d(?!\d))\d{3,4}(?![A-Za-z0-9])"
)
JUNK_CHECKED_SOURCES = {"GitHub", "Hugging Face"}
# Profile README repositories are named after their owner; popular projects
# such as org/org are kept.
PROFILE_REPO_MAX_STARS = 200


def is_junk(entry: dict) -> bool:
    """Return True for personal, coursework or pirated repositories and models."""
    if entry.get("source") not in JUNK_CHECKED_SOURCES:
        return False
    title = entry.get("title") or ""
    owner, _, name = title.partition("/")
    if entry.get("source") == "GitHub":
        lowered = name.lower()
        stars = (entry.get("signals") or {}).get("stars") or 0
        if lowered and lowered == owner.lower() and stars < PROFILE_REPO_MAX_STARS:
            return True
        if lowered.endswith(".github.io") or re.search(r"(?:^|[-_])free(?:[-_]20\d\d)?$", lowered):
            return True
    text = f"{name or title} {entry.get('description') or ''}"
    return bool(COURSE_CODE.search(text)) or any(pattern.search(text) for pattern in JUNK_PATTERNS)


# The Hacker News search also returns stories that are not about AI, so their
# title or text must mention it. arXiv is collected by AI categories instead.
AI_KEYWORDS = re.compile(
    r"(?<![a-z0-9])(?:ai|a\.i\.|agi|llms?|gpts?|chatgpt|claude|gemini|openai|anthropic|deepmind|mistral|"
    r"llama|qwen|deepseek|copilot|agents?|agentic|mcp|rag|neural|nnue|machine learning|deep learning|"
    r"reinforcement learning|transformers?|diffusion|inference|embeddings?|fine-?tun\w*|"
    r"prompts?|pytorch|tensorflow|language models?|vision models?|foundation models?|"
    r"multimodal|computer vision|nlp|generative|artificial intelligence|tokens?|"
    r"world models?|open-?weights?|embodied|hunyuan|ernie|kimi|glm|exaone)(?![a-z0-9])",
    re.IGNORECASE,
)
RELEVANCE_CHECKED_SOURCES = {"Hacker News"}


def mentions_ai(entry: dict) -> bool:
    return bool(AI_KEYWORDS.search(f"{entry.get('title') or ''} {entry.get('description') or ''}"))


def is_off_topic(entry: dict) -> bool:
    """Return True when a Hacker News story is not about AI."""
    return entry.get("source") in RELEVANCE_CHECKED_SOURCES and not mentions_ai(entry)


# Sources whose collectors record a popularity signal. Cards from these sources
# without "signals" were collected by the old collectors (any repository with
# 5 stars, Hugging Face name search) and are almost all personal projects.
SIGNAL_REQUIRED_SOURCES = {"GitHub", "Hugging Face"}


def is_legacy_card(entry: dict) -> bool:
    return entry.get("source") in SIGNAL_REQUIRED_SOURCES and not entry.get("signals")


def parse_timestamp(value) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def freshness(entry: dict) -> datetime | None:
    """Best known date of the source material itself."""
    return parse_timestamp(entry.get("published_at")) or parse_timestamp(entry.get("created_at"))


def is_stale(entry: dict, now: datetime) -> bool:
    max_age_days = env_int("INBOX_MAX_AGE_DAYS", 14, minimum=1)
    moment = freshness(entry)
    return moment is not None and (now - moment).total_seconds() > max_age_days * 86400


def newest_first(entries: list[dict]) -> list[dict]:
    oldest = datetime.min.replace(tzinfo=timezone.utc)
    return sorted(entries, key=lambda entry: freshness(entry) or oldest, reverse=True)


# Popularity signal per source and the value that counts as "very popular".
POPULARITY_SIGNALS = {
    "Hacker News": ("points", 500),
    "GitHub": ("stars", 5000),
    "Hugging Face": ("likes", 500),
}
# Used when a source has no popularity signal (arXiv) or an old card lacks it.
DEFAULT_POPULARITY = 0.3


def popularity(entry: dict) -> float:
    """Return 0..1 on a log scale from the source's own popularity signal."""
    signals = entry.get("signals") or {}
    # Feeds have no audience metric; config gives each one a priority 0..100.
    if isinstance(signals.get("priority"), int):
        return max(0.0, min(1.0, signals["priority"] / 100))
    key, very_popular = POPULARITY_SIGNALS.get(entry.get("source"), (None, 0))
    value = signals.get(key) if key else None
    if not isinstance(value, int) or value < 0:
        return DEFAULT_POPULARITY
    return min(1.0, math.log10(value + 1) / math.log10(very_popular + 1))


def priority(entry: dict, now: datetime) -> float:
    """Score a queued item: half freshness, half popularity."""
    half_life_hours = env_float("INBOX_FRESHNESS_HALF_LIFE_HOURS", 48.0, minimum=1.0)
    moment = freshness(entry)
    if moment is None:
        fresh = 0.0
    else:
        age_hours = max(0.0, (now - moment).total_seconds() / 3600)
        fresh = 0.5 ** (age_hours / half_life_hours)
    return 0.5 * fresh + 0.5 * popularity(entry)


def rank_queue(entries: list[dict], now: datetime | None = None) -> list[dict]:
    """Order the queue by priority while alternating sources.

    Each source is sorted by priority, then sources take turns, the source
    with the best item going first. The daily generation budget is small, so
    without the turns a single busy source (arXiv, GitHub) would take it all.
    """
    now = now or datetime.now(timezone.utc)
    by_source: dict[str, list[dict]] = {}
    for entry in entries:
        by_source.setdefault(entry.get("source") or "", []).append(entry)
    groups = [sorted(group, key=lambda entry: priority(entry, now), reverse=True)
              for group in by_source.values()]
    groups.sort(key=lambda group: priority(group[0], now), reverse=True)
    ranked = []
    for index in range(max((len(group) for group in groups), default=0)):
        ranked.extend(group[index] for group in groups if index < len(group))
    return ranked


def collect_hn(limit, source_cfg):
    query = quote(source_cfg.get("query") or "AI OR LLM")
    min_points = env_int("HN_MIN_POINTS", int(source_cfg.get("min_points", 20)))
    data = get_json(
        "https://hn.algolia.com/api/v1/search_by_date"
        f"?query={query}&tags=story&numericFilters=points%3E%3D{min_points}&hitsPerPage={limit}"
    )
    out = []
    for hit in data.get("hits", []):
        url = hit.get("url") or f"https://news.ycombinator.com/item?id={hit.get('objectID')}"
        obj = item(hit.get("title"), url, "Hacker News", hit.get("story_text") or "",
                   hit.get("created_at"), ["AI", "Hacker News"],
                   {"points": hit.get("points"), "comments": hit.get("num_comments")})
        if obj: out.append(obj)
    return out


DEFAULT_ARXIV_CATEGORIES = ["cs.AI", "cs.CL", "cs.LG", "cs.CV"]


def collect_arxiv(limit, source_cfg):
    # A free-text "all:" search matched any paper mentioning machine learning,
    # astronomy included; arXiv categories are precise.
    categories = source_cfg.get("categories") or DEFAULT_ARXIV_CATEGORIES
    query = quote(" OR ".join(f"cat:{category}" for category in categories))
    xml = get_text(f"https://export.arxiv.org/api/query?search_query={query}&start=0&max_results={limit}&sortBy=submittedDate&sortOrder=descending")
    import xml.etree.ElementTree as ET
    ns = {"a": "http://www.w3.org/2005/Atom"}
    root = ET.fromstring(xml)
    out = []
    for entry in root.findall("a:entry", ns):
        title = entry.findtext("a:title", default="", namespaces=ns)
        summary = entry.findtext("a:summary", default="", namespaces=ns)
        link = entry.find("a:id", ns)
        published = entry.findtext("a:published", default=None, namespaces=ns)
        obj = item(title, link.text if link is not None else "", "arXiv", summary, published, ["research", "arXiv"])
        if obj: out.append(obj)
    return out


DEFAULT_GITHUB_TOPICS = ["llm", "ai-agents", "machine-learning", "generative-ai"]


def collect_github(limit, source_cfg):
    """Collect new repositories that quickly gained stars in AI topics.

    GitHub search cannot OR topic qualifiers, so each topic is one request.
    Repositories are ranked by stars across topics.
    """
    min_stars = env_int("GITHUB_MIN_STARS", int(source_cfg.get("min_stars", 50)))
    days = env_int("GITHUB_CREATED_WITHIN_DAYS", int(source_cfg.get("created_within_days", 14)), minimum=1)
    since = (datetime.now(timezone.utc) - timedelta(days=days)).date().isoformat()
    topics = source_cfg.get("topics") or DEFAULT_GITHUB_TOPICS
    repos: dict[str, dict] = {}
    errors = []
    for topic in topics:
        query = quote(f"topic:{topic} stars:>={min_stars} created:>={since}")
        try:
            data = get_json(f"https://api.github.com/search/repositories?q={query}&sort=stars&order=desc&per_page={limit}")
        except (HTTPError, URLError, TimeoutError, ValueError) as exc:
            errors.append(exc)
            continue
        for repo in data.get("items", []):
            if repo.get("html_url") and not repo.get("fork") and not repo.get("archived"):
                repos[repo["html_url"]] = repo
    if errors and not repos:
        raise errors[0]
    top = sorted(repos.values(), key=lambda repo: repo.get("stargazers_count") or 0, reverse=True)[:limit]
    out = []
    for repo in top:
        description = repo.get("description") or ""
        if repo.get("topics"):
            description = f"{description} Темы: {', '.join(repo['topics'][:8])}."
        if repo.get("language"):
            description = f"{description} Язык: {repo['language']}."
        obj = item(repo.get("full_name"), repo.get("html_url"), "GitHub",
                   description.strip(), repo.get("created_at"),
                   ["open-source", "GitHub", "AI"],
                   {"stars": repo.get("stargazers_count"), "forks": repo.get("forks_count")})
        if obj: out.append(obj)
    return out


def describe_hf_model(model: dict) -> str:
    """Build a factual description from catalogue metadata only."""
    parts = []
    if model.get("pipeline_tag"):
        parts.append(f"Задача: {model['pipeline_tag']}.")
    if model.get("library_name"):
        parts.append(f"Библиотека: {model['library_name']}.")
    stats = []
    if isinstance(model.get("downloads"), int):
        stats.append(f"загрузок: {model['downloads']}")
    if isinstance(model.get("likes"), int):
        stats.append(f"лайков: {model['likes']}")
    if stats:
        parts.append("Статистика Hugging Face: " + ", ".join(stats) + ".")
    tags = [tag for tag in model.get("tags") or [] if isinstance(tag, str) and ":" not in tag][:10]
    if tags:
        parts.append("Теги: " + ", ".join(tags) + ".")
    return " ".join(parts)


def collect_huggingface(limit, source_cfg):
    """Collect trending models with enough community interest.

    A name search such as "llm" mostly returns personal fine-tunes, so by
    default the whole trending list is used and filtered by likes.
    """
    params = [f"sort={quote(source_cfg.get('sort') or 'trendingScore')}", "direction=-1",
              f"limit={max(limit * 3, limit)}"]
    if source_cfg.get("query"):
        params.append(f"search={quote(source_cfg['query'])}")
    if source_cfg.get("pipeline_tag"):
        params.append(f"pipeline_tag={quote(source_cfg['pipeline_tag'])}")
    min_likes = env_int("HF_MIN_LIKES", int(source_cfg.get("min_likes", 20)))
    data = get_json("https://huggingface.co/api/models?" + "&".join(params))
    out = []
    for model in data:
        model_id = model.get("modelId") or model.get("id")
        if not model_id: continue
        likes = model.get("likes")
        if not isinstance(likes, int) or likes < min_likes:
            continue
        obj = item(model_id, f"https://huggingface.co/{model_id}", "Hugging Face",
                   describe_hf_model(model), model.get("createdAt") or model.get("lastModified"),
                   ["models", "Hugging Face"],
                   {"likes": likes, "downloads": model.get("downloads")})
        if obj: out.append(obj)
        if len(out) >= limit:
            break
    return out



FEED_NS = {"atom": "http://www.w3.org/2005/Atom", "content": "http://purl.org/rss/1.0/modules/content/"}
# Habr and other blogs end the teaser with a "read more" link.
READ_MORE = re.compile(r"\s*(?:Читать далее|Read more|Continue reading)\s*(?:→|…|\.\.\.)?\s*$", re.IGNORECASE)


def rfc822_to_iso(value: str | None) -> str | None:
    if not value:
        return None
    from email.utils import parsedate_to_datetime
    try:
        parsed = parsedate_to_datetime(value.strip())
    except (TypeError, ValueError):
        return value.strip() if parse_timestamp(value) else None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat()


XML_ENTITIES = {"amp", "lt", "gt", "quot", "apos"}
INVALID_XML_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
NAMED_ENTITY = re.compile(r"&([A-Za-z][A-Za-z0-9]*);")


def sanitize_feed_xml(xml_text: str) -> str:
    """Make a slightly broken feed parseable as XML."""
    import html

    def numeric(match):
        name = match.group(1)
        if name in XML_ENTITIES:
            return match.group(0)
        value = html.unescape(match.group(0))
        return "".join(f"&#{ord(ch)};" for ch in value) if value != match.group(0) else ""

    text = INVALID_XML_CHARS.sub("", (xml_text or "").lstrip("\ufeff \t\r\n"))
    return NAMED_ENTITY.sub(numeric, text)


def parse_feed(xml_text: str) -> list[dict]:
    """Parse RSS 2.0 or Atom into dicts with title, url, description, published_at."""
    import xml.etree.ElementTree as ET
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        # Blogs sometimes ship HTML entities (&nbsp;), control characters or
        # a BOM that strict XML rejects; clean them and try once more.
        root = ET.fromstring(sanitize_feed_xml(xml_text))
    entries = []
    if root.tag.endswith("rss") or root.find("channel") is not None:
        for node in root.iter("item"):
            description = (node.findtext("description") or node.findtext("content:encoded", namespaces=FEED_NS) or "")
            entries.append({
                "title": node.findtext("title") or "",
                "url": (node.findtext("link") or "").strip(),
                "description": description,
                "published_at": rfc822_to_iso(node.findtext("pubDate")),
            })
    else:
        for node in root.findall("atom:entry", FEED_NS):
            link = ""
            for candidate in node.findall("atom:link", FEED_NS):
                if candidate.get("rel", "alternate") == "alternate" and candidate.get("href"):
                    link = candidate.get("href")
                    break
            entries.append({
                "title": node.findtext("atom:title", default="", namespaces=FEED_NS),
                "url": link.strip(),
                "description": node.findtext("atom:summary", default="", namespaces=FEED_NS)
                or node.findtext("atom:content", default="", namespaces=FEED_NS),
                "published_at": node.findtext("atom:published", default=None, namespaces=FEED_NS)
                or node.findtext("atom:updated", default=None, namespaces=FEED_NS),
            })
    for entry in entries:
        entry["description"] = READ_MORE.sub("", clean_text(entry["description"], 2000))[:1200]
    return entries


def collect_feeds(limit, source_cfg):
    """Collect lab blogs and Russian-language feeds listed in config/sources.json."""
    out = []
    errors = []
    for feed in source_cfg.get("feeds") or []:
        if not feed.get("url") or feed.get("enabled") is False:
            continue
        try:
            entries = parse_feed(get_text(feed["url"]))
        except Exception as exc:  # One broken feed must not stop the others.
            errors.append(f"{feed.get('name') or feed['url']}: {type(exc).__name__} {exc}".strip())
            continue
        if feed.get("ai_only"):
            # General tech feeds: filter first, so max_items counts AI news only.
            entries = [entry for entry in entries if mentions_ai(entry)]
        tags = feed.get("tags") or ["AI"]
        for entry in entries[: int(feed.get("max_items", limit))]:
            obj = item(entry["title"], entry["url"], feed.get("name") or "Блог", entry["description"],
                       entry["published_at"], list(tags), {"priority": int(feed.get("priority", 50))})
            if obj:
                obj["language"] = feed.get("language", "en")
                out.append(obj)
    if errors:
        print("[WARN] feeds: " + "; ".join(errors))
    return out


def strip_fences(text: str) -> str:
    """Remove a Markdown code fence only when it wraps the whole response."""
    stripped = (text or "").strip()

    match = re.fullmatch(
        r"```(?:json)?\s*\n?(.*?)\n?```",
        stripped,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if match:
        stripped = match.group(1).strip()

    return stripped


MAX_TITLE_CHARS = 160


def is_russian_title(title) -> bool:
    """True when a title reads as Russian: names may stay Latin, words may not."""
    return isinstance(title, str) and len(re.findall(r"[а-яё]{3,}", title, flags=re.IGNORECASE)) >= 2


def is_russian_text(text) -> bool:
    """True when most letters are Cyrillic; links and code blocks do not count."""
    if not isinstance(text, str):
        return False
    prose = re.sub(r"```.*?```|https?://\S+", " ", text, flags=re.DOTALL)
    cyrillic = len(re.findall(r"[а-яё]", prose, flags=re.IGNORECASE))
    latin = len(re.findall(r"[a-z]", prose, flags=re.IGNORECASE))
    return cyrillic > latin


def validate_generated_content(raw: str):
    """Parse and validate the common AI Portal content contract."""
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("AI response is empty")

    cleaned = strip_fences(raw)

    try:
        generated = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        if exc.msg == "Extra data":
            raise ValueError(
                "AI response contains extra data after JSON "
                f"(line={exc.lineno}, column={exc.colno}, "
                f"trailing_chars={len(cleaned) - exc.pos})"
            ) from exc

        raise ValueError(
            "AI response contains invalid JSON "
            f"(line={exc.lineno}, column={exc.colno}, reason={exc.msg})"
        ) from exc

    if not isinstance(generated, dict):
        raise ValueError("AI response must be a JSON object")

    required = ("summary", "kids", "general", "pro", "tags")
    missing = [key for key in required if key not in generated]

    if missing:
        raise ValueError(
            "AI response is missing fields: " + ", ".join(missing)
        )

    for key in ("summary", "kids", "general", "pro"):
        value = generated[key]

        if not isinstance(value, str) or not value.strip():
            raise ValueError(
                f"AI response field '{key}' must be a non-empty string"
            )

    if not isinstance(generated["tags"], list) or not all(
        isinstance(tag, str) and tag.strip()
        for tag in generated["tags"]
    ):
        raise ValueError(
            "AI response field 'tags' must be a list of non-empty strings"
        )

    fact_check = generated.get("fact_check", [])
    if not isinstance(fact_check, list) or not all(
        isinstance(claim, str) and claim.strip() for claim in fact_check
    ):
        raise ValueError(
            "AI response field 'fact_check' must be a list of non-empty strings"
        )
    generated["fact_check"] = [claim.strip() for claim in fact_check]

    worth = generated.get("worth_publishing", True)
    if not isinstance(worth, bool):
        raise ValueError("AI response field 'worth_publishing' must be true or false")
    generated["worth_publishing"] = worth
    skip_reason = generated.get("skip_reason") or ""
    generated["skip_reason"] = skip_reason.strip() if isinstance(skip_reason, str) else ""

    title = generated.get("title")
    title = re.sub(r"\s+", " ", title).strip() if isinstance(title, str) else ""
    # A rejected source gets no article, so its title does not matter.
    if worth and not is_russian_title(title):
        raise ValueError("AI response field 'title' must be a Russian headline")
    if worth and len(title) > MAX_TITLE_CHARS:
        raise ValueError(f"AI response field 'title' must be at most {MAX_TITLE_CHARS} characters")
    generated["title"] = title

    if worth:
        for key in ("summary", "kids", "general", "pro"):
            if not is_russian_text(generated[key]):
                raise ValueError(f"AI response field '{key}' must be written in Russian")

    return generated




PROMPT_SOURCE_FIELDS = ("title", "url", "source", "published_at", "description", "signals", "language")


def source_for_prompt(source_item: dict) -> dict:
    """Only the source material itself: no queue or retry bookkeeping."""
    return {key: source_item[key] for key in PROMPT_SOURCE_FIELDS if source_item.get(key)}


def generate_content(manager: AIProviderManager, source_item):
    prompt = f"""
Ты — редактор русскоязычного образовательного портала об искусственном интеллекте.

На основе предоставленных метаданных подготовь один материал,
представленный в трёх самостоятельных версиях.

ТРЕБОВАНИЯ К СОДЕРЖАНИЮ:

1. summary — краткое содержание материала.
2. kids — версия для школьника 8–14 лет:
   - простые формулировки;
   - понятная аналогия;
   - без опасных инструкций.
3. general — версия для широкой аудитории:
   - объясни суть;
   - опиши практическую значимость;
   - избегай необоснованных утверждений.
4. pro — техническая версия для разработчиков:
   - технические детали;
   - практическое применение;
   - отделяй подтверждённые факты от предположений.
5. tags — массив коротких тематических тегов на русском или английском языке.
6. fact_check — массив утверждений из твоего текста, которые редактор должен
   проверить по первоисточнику перед публикацией: цифры, сравнения с другими
   моделями и продуктами, заявления о первенстве или качестве, названия
   организаций. Каждое утверждение — одна короткая строка. Если проверять
   нечего, верни пустой массив.
7. worth_publishing — true или false. Верни false, если материал не интересен
   читателям портала: личный или учебный проект, портфолио, домашнее задание,
   копия чужой модели без изменений, реклама, пиратское ПО, новость не про ИИ,
   мелкая корпоративная новость (сделка, награда, участие в выставке) без новой
   модели, продукта или исследования, или если в источнике нет
   содержательной информации.
8. skip_reason — если worth_publishing = false, коротко объясни почему
   на русском языке; иначе пустая строка.
9. title — заголовок новости на русском языке, до 100 символов:
   - скажи, что это и что нового или полезного, а не просто назови проект;
   - названия моделей, продуктов и компаний оставляй в оригинале,
     например: «PocketRL: дообучение языковой модели на одной RTX 5090»;
   - не используй имя репозитория вида owner/name, префиксы «Show HN» и
     «Ask HN» и точку в конце;
   - без кликбейта, оценок и обещаний, которых нет в источнике;
   - если заголовок источника уже на русском, верни его без изменений.

ЯЗЫК:

- summary, kids, general и pro пиши на русском языке, даже если источник
  на английском. Это относится и к технической версии pro.
- В оригинале оставляй только названия, код и термины без устоявшегося
  перевода; обычные английские слова переводи.

ТРЕБОВАНИЯ К ДОСТОВЕРНОСТИ:

- Опирайся только на title и description первоисточника ниже.
  Всё, чего там нет, считается неподтверждённым.
- Объём материала соответствует объёму источника: если описание
  короткое, версии тоже короткие. Не растягивай текст общими словами.
- Не добавляй неподтверждённые факты.
- Не выдумывай цитаты, результаты исследований и характеристики.
- Каждая цифра в тексте должна быть в источнике. Не называй языки
  программирования, библиотеки, наборы данных, метрики и функции,
  которых в источнике нет, даже со словами «например» или «вероятно».
- Если данных недостаточно, прямо укажи это.
- Не представляй предположения как установленные факты.
- Не выдумывай URL и ссылки.
- Ссылка на первоисточник уже будет сохранена системой отдельно.
  Не включай её в JSON.

СТРОГИЙ ФОРМАТ ОТВЕТА:

Верни ровно один корректный JSON-объект.

Обязательная структура:

{{
  "title": "Заголовок на русском языке",
  "summary": "Краткое содержание",
  "kids": "Материал для школьников",
  "general": "Материал для широкой аудитории",
  "pro": "Технический материал",
  "tags": ["AI", "LLM"],
  "fact_check": ["Утверждение для проверки"],
  "worth_publishing": true,
  "skip_reason": ""
}}

ОГРАНИЧЕНИЯ:

- Только JSON.
- Никакого Markdown.
- Не используй блоки ```json.
- Не добавляй пояснения до или после JSON.
- Не возвращай несколько JSON-объектов.
- Все девять ключей должны присутствовать.
- Все текстовые значения должны быть строками.
- tags должен быть массивом строк.
- Используй двойные кавычки.
- Не используй завершающие запятые.

Метаданные первоисточника:

{json.dumps(source_for_prompt(source_item), ensure_ascii=False)}
"""

    result = manager.generate(
        messages=[
            {
                "role": "system",
                "content": (
                    "You are a careful Russian-language AI editor. "
                    "Return exactly one valid JSON object. "
                    "Never include text outside the JSON object."
                ),
            },
            {"role": "user", "content": prompt},
        ],
        temperature=0.2,
        max_tokens=env_int("AI_MAX_TOKENS", 3500, minimum=1),
        validator=validate_generated_content,
    )

    return validate_generated_content(result.text), result



def load_inbox_items(existing_urls: set[str]) -> tuple[list[dict], set[str]]:
    """Return retryable inbox entries and URLs of every valid queued entry.

    The second value deliberately includes entries whose retry time is in the
    future or whose retry budget is exhausted. They must not be re-added as new
    items by source collectors.

    Entries that are older than INBOX_MAX_AGE_DAYS, have too little source text
    or are already in data/news are deleted: they would never be worth
    generating and only make the queue grow.
    """
    pending = []
    queued_urls: set[str] = set()
    now = datetime.now(timezone.utc)
    max_attempts = env_int("INBOX_MAX_ATTEMPTS", 8)
    pruned = 0
    if not INBOX.exists():
        return pending, queued_urls

    for path in sorted(INBOX.glob("*.json")):
        try:
            entry = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(entry, dict) or not isinstance(entry.get("url"), str):
                continue
            if (entry["url"] in existing_urls or is_stale(entry, now)
                    or is_low_information(entry) or is_junk(entry) or is_legacy_card(entry)
                    or is_off_topic(entry)):
                path.unlink()
                pruned += 1
                continue
            queued_urls.add(entry["url"])
            attempts = env_int_value(entry.get("generation_attempts", 0), 0)
            if attempts >= max_attempts:
                continue
            retry_after = entry.get("retry_after")
            if retry_after:
                try:
                    retry_at = datetime.fromisoformat(retry_after.replace("Z", "+00:00"))
                    if retry_at.tzinfo is None:
                        retry_at = retry_at.replace(tzinfo=timezone.utc)
                    if retry_at > now:
                        continue
                except (ValueError, TypeError, AttributeError):
                    pass
            pending.append(entry)
        except (OSError, ValueError, TypeError) as exc:
            print(f"[WARN] inbox item {path.name}: cannot read: {exc}")
    if pruned:
        print(f"[INFO] inbox: removed {pruned} stale, low-information, junk, legacy, off-topic or already generated items")
    return rank_queue(pending, now), queued_urls


def env_int_value(value, default: int) -> int:
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return default


def retry_delay_seconds(attempts: int) -> int:
    base = env_int("INBOX_RETRY_BASE_SECONDS", 3600)
    maximum = env_int("INBOX_RETRY_MAX_SECONDS", 86400)
    return min(base * (2 ** max(0, attempts - 1)), maximum)


def save_json(folder: Path, name: str, data):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}.json"
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def main():
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    limit = env_int("MAX_ITEMS_PER_SOURCE", CONFIG.get("max_items_per_source", 10), minimum=1)
    collectors = [
        ("hackernews", collect_hn),
        ("arxiv", collect_arxiv),
        ("github", collect_github),
        ("huggingface", collect_huggingface),
        ("feeds", collect_feeds),
    ]
    existing_urls: set[str] = set()
    if NEWS.exists():
        for path in NEWS.glob("*.json"):
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
                if record.get("url"):
                    existing_urls.add(record["url"])
            except (OSError, ValueError, AttributeError):
                print(f"[WARN] cannot read published candidate: {path.name}")

    collected = []
    for source_id, collector in collectors:
        source_cfg = next((source for source in CONFIG["sources"] if source["id"] == source_id), {})
        if not source_cfg.get("enabled", False):
            continue
        try:
            results = collector(limit, source_cfg)
            print(f"[OK] {source_id}: {len(results)} items")
            collected.extend(results)
        except (HTTPError, URLError, TimeoutError, ValueError, KeyError) as exc:
            print(f"[WARN] {source_id}: {exc}")
        except Exception as exc:
            print(f"[WARN] {source_id}: unexpected error: {type(exc).__name__}: {exc}")

    inbox_items, queued_urls = load_inbox_items(existing_urls)
    new_items = []
    seen_urls = set(existing_urls) | set(queued_urls)
    now = datetime.now(timezone.utc)
    skipped = 0
    for entry in collected:
        if entry["url"] in seen_urls:
            continue
        if is_stale(entry, now) or is_low_information(entry) or is_junk(entry) or is_off_topic(entry):
            skipped += 1
            continue
        new_items.append(entry)
        seen_urls.add(entry["url"])

    # Persist every newly collected item before applying generation limits. This
    # guarantees that unprocessed items survive the end of this workflow run.
    for source_item in new_items:
        save_json(INBOX, source_item["id"], source_item)

    if skipped:
        print(f"[INFO] skipped {skipped} new items: too old, too little source text, junk or off-topic")

    # The daily generation budget is much smaller than the number of collected
    # items, so the order decides what gets written: fresh and popular first,
    # sources taking turns.
    work_items = rank_queue(inbox_items + new_items, now)
    manager = AIProviderManager()
    print(
        f"Collected {len(collected)}; retryable inbox {len(inbox_items)}; "
        f"new {len(new_items)}; generation limit {manager.max_generations}"
    )

    generated_count = 0
    skipped_by_model = 0
    try:
        if not manager.providers:
            print("[INFO] no AI providers configured; collected items were saved to data/inbox")
        for idx, source_item in enumerate(work_items if manager.providers else []):
            if generated_count >= manager.max_generations:
                print(f"[SKIP] generation limit reached; {len(work_items) - idx} items remain queued")
                break

            try:
                generated, result = generate_content(manager, source_item)
                # Before the title is replaced: the check needs the source's own.
                unsupported = number_warnings(generated, source_item)
                generated_count += 1
                if not generated["worth_publishing"]:
                    # The model judged the source not worth an article. Drop it
                    # from the queue instead of sending editors an empty piece.
                    inbox_path = INBOX / f"{source_item['id']}.json"
                    if inbox_path.exists():
                        inbox_path.unlink()
                    skipped_by_model += 1
                    print(
                        f"[SKIP] {source_item['id']}: model judged it not worth publishing: "
                        f"{generated['skip_reason'] or 'no reason given'}"
                    )
                    time.sleep(DELAY_BETWEEN)
                    continue
                # Russian sources keep their own headline. The slug still comes
                # from the source title, so page addresses do not change.
                if not is_russian_title(source_item.get("title")):
                    source_item["original_title"] = source_item.get("title")
                    source_item["title"] = generated["title"]
                source_item["summary"] = generated["summary"]
                source_item["content"] = {
                    "kids": generated["kids"],
                    "general": generated["general"],
                    "pro": generated["pro"],
                }
                source_item["tags"] = generated["tags"] or source_item.get("tags", [])
                source_item["fact_check"] = unsupported + generated["fact_check"]
                source_item["status"] = "review"
                source_item["review"] = {
                    "assigned_to": None,
                    "reviewed_by": None,
                    "reviewed_at": None,
                    "decision": None,
                    "comment": None,
                    "revision": 0,
                    "history": [{
                        "action": "generated",
                        "status": "review",
                        "actor": "ai-agent",
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "comment": f"Generated by {result.provider} ({result.model})",
                    }],
                }
                source_item["ai_provider"] = result.provider
                source_item["ai_model"] = result.model
                source_item["generated_at"] = datetime.now(timezone.utc).isoformat()
                source_item.pop("generation_error", None)
                source_item.pop("retry_after", None)
                slug = source_item.get("slug") or source_item["id"]
                target = NEWS / f"{slug}.json"
                if target.exists():
                    current = json.loads(target.read_text(encoding="utf-8"))
                    if current.get("url") != source_item.get("url"):
                        slug = f"{slug}-{source_item['id'][:8]}"
                # The site builds the page from "slug": keep it equal to the
                # file name, or two articles would share one URL.
                source_item["slug"] = slug
                save_json(NEWS, slug, source_item)
                inbox_path = INBOX / f"{source_item['id']}.json"
                if inbox_path.exists():
                    inbox_path.unlink()
                print(
                    f"[OK] generation {source_item['id']}: provider={result.provider} "
                    f"model={result.model} saved to news ({generated_count}/{manager.max_generations})"
                )
            except Exception as exc:
                attempts = env_int_value(source_item.get("generation_attempts", 0), 0) + 1
                source_item["generation_attempts"] = attempts
                source_item["generation_error"] = f"{type(exc).__name__}: {exc}"[:500]
                source_item["last_attempt_at"] = datetime.now(timezone.utc).isoformat()
                delay = retry_delay_seconds(attempts)
                retry_at = datetime.now(timezone.utc).timestamp() + delay
                source_item["retry_after"] = datetime.fromtimestamp(retry_at, timezone.utc).isoformat()
                save_json(INBOX, source_item["id"], source_item)
                print(f"[WARN] generation {source_item['id']}: {type(exc).__name__}; retry in {delay}s")

            if idx < len(work_items) - 1:
                time.sleep(DELAY_BETWEEN)
    finally:
        manager.close()

    print(
        f"Agent run complete. Generated {generated_count - skipped_by_model} items this run, "
        f"{skipped_by_model} judged not worth publishing. "
        "Items remain in review until editorial approval."
    )


if __name__ == "__main__":
    main()
