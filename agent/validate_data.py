"""Check every JSON file in data/ against the content contract.

    python -m agent.validate_data

The site build, the agent and the Editorial API all read these files; a
malformed one breaks a page or hides an article. CI runs this check through
tests/test_data_files.py. Exit code 1 lists every problem.
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
STATUSES = {"review", "revision", "approved", "rejected", "published"}
# Statuses whose files must carry a finished article.
WRITTEN_STATUSES = {"review", "revision", "approved", "published"}
LIBRARY_CATEGORIES = {"terms", "models", "tools", "guides", "cases"}
REJECT_REASONS = {"personal", "empty", "off_topic", "not_interesting", "duplicate", "factual", "spam", "other"}


def _strings(value) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def _check_written(record: dict, problems: list[str]) -> None:
    if record.get("status") not in WRITTEN_STATUSES:
        return
    if not isinstance(record.get("summary"), str):
        problems.append("summary must be a string")
    content = record.get("content")
    if not isinstance(content, dict):
        problems.append("content must be an object with kids, general and pro")
        return
    for key in ("kids", "general", "pro"):
        if not isinstance(content.get(key), str) or not content[key].strip():
            problems.append(f"content.{key} must be a non-empty string")


def _check_review(record: dict, problems: list[str]) -> None:
    review = record.get("review")
    if review is None:
        return
    if not isinstance(review, dict):
        problems.append("review must be an object")
        return
    history = review.get("history", [])
    if not isinstance(history, list) or not all(isinstance(event, dict) for event in history):
        problems.append("review.history must be a list of objects")
    reason = review.get("reject_reason")
    if reason is not None and reason not in REJECT_REASONS:
        problems.append(f"review.reject_reason {reason!r} is unknown")


def check_news(record: dict) -> list[str]:
    problems = []
    if not isinstance(record.get("title"), str) or not record["title"].strip():
        problems.append("title must be a non-empty string")
    if not isinstance(record.get("url"), str) or not record["url"].startswith(("http://", "https://")):
        problems.append("url must be an http(s) link")
    if not isinstance(record.get("slug"), str) or not record["slug"]:
        problems.append("slug must be a non-empty string")
    if record.get("status") not in STATUSES:
        problems.append(f"status {record.get('status')!r} is not one of {sorted(STATUSES)}")
    original = record.get("original_title")
    if original is not None and (not isinstance(original, str) or not original.strip()):
        problems.append("original_title must be a non-empty string")
    if "tags" in record and not _strings(record["tags"]):
        problems.append("tags must be a list of strings")
    if "fact_check" in record and not _strings(record["fact_check"]):
        problems.append("fact_check must be a list of strings")
    _check_written(record, problems)
    _check_review(record, problems)
    return problems


def check_library(record: dict, path: Path) -> list[str]:
    problems = []
    if path.parent.name not in LIBRARY_CATEGORIES:
        problems.append(f"category folder {path.parent.name!r} is not one of {sorted(LIBRARY_CATEGORIES)}")
    if not isinstance(record.get("title"), str) or not record["title"].strip():
        problems.append("title must be a non-empty string")
    if record.get("slug") != path.stem:
        problems.append(f"slug {record.get('slug')!r} must match the file name {path.stem!r}")
    if record.get("status") not in STATUSES:
        problems.append(f"status {record.get('status')!r} is not one of {sorted(STATUSES)}")
    if "related" in record and not _strings(record["related"]):
        problems.append("related must be a list of strings")
    sources = record.get("sources", [])
    if not isinstance(sources, list) or not all(
        isinstance(item, dict) and isinstance(item.get("title"), str) and item["title"].strip()
        and isinstance(item.get("url"), str) and item["url"].startswith(("http://", "https://"))
        for item in sources
    ):
        problems.append("sources must be a list of objects with title and an http(s) url")
    _check_written(record, problems)
    _check_review(record, problems)
    return problems


def check_inbox(record: dict, path: Path) -> list[str]:
    problems = []
    for key in ("title", "url", "source"):
        if not isinstance(record.get(key), str) or not record[key].strip():
            problems.append(f"{key} must be a non-empty string")
    if record.get("id") != path.stem:
        problems.append(f"id {record.get('id')!r} must match the file name {path.stem!r}")
    return problems


def check_digest(record: dict, path: Path) -> list[str]:
    problems = []
    if record.get("id") != path.stem:
        problems.append(f"id {record.get('id')!r} must match the file name {path.stem!r}")
    if not isinstance(record.get("title"), str) or not record["title"].strip():
        problems.append("title must be a non-empty string")
    for key in ("items", "library"):
        value = record.get(key, [])
        if not isinstance(value, list) or not all(
            isinstance(item, dict) and isinstance(item.get("slug"), str) and isinstance(item.get("title"), str)
            for item in value
        ):
            problems.append(f"{key} must be a list of objects with slug and title")
    return problems


def validate(data: Path = DATA) -> list[str]:
    """Return "path: problem" lines; an empty list means every file is valid."""
    problems: list[str] = []
    slugs: dict[str, list[str]] = defaultdict(list)

    def load(path: Path):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            problems.append(f"{path.relative_to(data.parent)}: invalid JSON: {exc}")
            return None
        if not isinstance(record, dict):
            problems.append(f"{path.relative_to(data.parent)}: must be a JSON object")
            return None
        return record

    for path in sorted((data / "news").glob("*.json")):
        record = load(path)
        if record is None:
            continue
        problems += [f"{path.relative_to(data.parent)}: {problem}" for problem in check_news(record)]
        if record.get("status") in {"approved", "published"} and isinstance(record.get("slug"), str):
            slugs[record["slug"]].append(path.name)
    for path in sorted((data / "library").glob("*/*.json")):
        record = load(path)
        if record is not None:
            problems += [f"{path.relative_to(data.parent)}: {problem}" for problem in check_library(record, path)]
    for path in sorted((data / "inbox").glob("*.json")):
        record = load(path)
        if record is not None:
            problems += [f"{path.relative_to(data.parent)}: {problem}" for problem in check_inbox(record, path)]
    for path in sorted((data / "digests").glob("*.json")):
        record = load(path)
        if record is not None:
            problems += [f"{path.relative_to(data.parent)}: {problem}" for problem in check_digest(record, path)]
    # Two public articles with one slug would be built to the same page.
    for slug, names in slugs.items():
        if len(names) > 1:
            problems.append(f"data/news: public articles {', '.join(names)} share the slug {slug!r}")
    return problems


def main() -> int:
    problems = validate()
    for problem in problems:
        print(problem)
    print(f"{len(problems)} problems" if problems else "All data files are valid")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
