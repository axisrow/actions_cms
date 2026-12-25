"""Articles on disk: front-matter, slugs and the article index.

`read_frontmatter`, `write_frontmatter` and `slug_of` are a stable API — site-side scripts import them.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

from .errors import ContentError, Problem

_OPEN = re.compile(r"\A---[ \t]*\r?\n")
_CLOSE = re.compile(r"^---[ \t]*$", re.M)
_PREFIX = re.compile(r"^(\d{4}-\d{2}-\d{2}|\d{2})-")
_SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")


def read_frontmatter(path: Path) -> tuple[dict, str]:
    """Return (meta, body). The body keeps everything after the closing `---`, newline included."""
    text = path.read_text(encoding="utf-8")
    opened = _OPEN.match(text)
    # Delimiters are whole lines, so a `---` inside a value does not cut the block short.
    closed = _CLOSE.search(text, opened.end()) if opened else None
    if not closed:
        raise ContentError([Problem(path, "no front-matter")])
    try:
        meta = yaml.safe_load(text[opened.end():closed.start()]) or {}
    except yaml.YAMLError as e:
        raise ContentError([Problem(path, f"invalid front-matter: {' '.join(str(e).split())}")]) from e
    if not isinstance(meta, dict):
        raise ContentError([Problem(path, "front-matter must be a mapping")])
    return meta, text[closed.start() + 3:]


def write_frontmatter(path: Path, meta: dict, body: str) -> None:
    fm = yaml.safe_dump(meta, allow_unicode=True, sort_keys=False)
    path.write_text(f"---\n{fm}---{body}", encoding="utf-8")


def slug_of(path: Path) -> str:
    """Strip the `NN-` (drafts) or `YYYY-MM-DD-` (posts) prefix from a file stem."""
    slug = _PREFIX.sub("", path.stem)
    if not _SLUG.fullmatch(slug):
        raise ContentError([Problem(path, f"slug '{slug}' is not latin — name the file NN-latin-slug.md")])
    return slug


def load_index(path: Path) -> list[dict]:
    """The saved index, `[]` when there is none yet. ContentError when the file is not a JSON list."""
    if not path.exists():
        return []
    try:
        items = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(items, list):
            raise ValueError("not a list")
    except ValueError as e:  # a truncated or hand-edited file: JSONDecodeError and UnicodeDecodeError included
        raise ContentError([Problem(path, f"unreadable ({e}) — `cms index sync` rebuilds it from the articles")]) from e
    return items


def save_index(path: Path, items: list[dict]) -> None:
    """Replace the index in one step, so a write that fails leaves the previous file as it was — and no temp file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(json.dumps(items, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)  # a failed write or replace, an interrupt: nothing is left to commit by mistake
