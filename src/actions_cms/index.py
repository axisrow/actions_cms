"""The article index: one JSON registry of every post and draft, rebuilt from the files."""
from __future__ import annotations

import json
from pathlib import Path

from .config import Site
from .content import load_index, read_frontmatter, save_index, slug_of
from .errors import ContentError, Problem


def article_files(site: Site) -> list[Path]:
    return sorted(site.posts.glob("*.md")) + sorted(site.drafts.glob("*/*.md"))


def entry(site: Site, path: Path, meta: dict) -> dict:
    """The index entry of one article. ContentError if it cannot be indexed or the index cannot store it."""
    slug = slug_of(path)
    missing = [k for k in site.required if not meta.get(k)]
    if missing:
        raise ContentError([Problem(path, f"missing {', '.join(missing)}")])
    item = {
        "slug": slug,
        "title": meta["title"],
        "date": str(meta["date"]),
        "rubric": meta["rubric"],
        "tags": meta.get("tags") or [],
        "status": meta["status"],
        "path": site.rel(path),
    }
    try:
        json.dumps(item)
    except (TypeError, ValueError) as e:  # e.g. an unquoted YAML date inside `tags`
        raise ContentError([Problem(path, f"the index cannot store this article ({e})")]) from e
    return item


def build(site: Site) -> list[dict]:
    """Index entries for every article on disk. All or nothing: any bad file raises ContentError."""
    entries: dict[str, dict] = {}
    owners: dict[str, Path] = {}
    problems: list[Problem] = []
    for path in article_files(site):
        try:
            item = entry(site, path, read_frontmatter(path)[0])
        except ContentError as e:
            problems += e.problems
            continue
        slug = item["slug"]
        if slug in owners:
            problems.append(Problem(path, f"slug '{slug}' is already used by {site.show(owners[slug])}"))
            continue
        owners[slug] = path
        entries[slug] = item
    if problems:
        raise ContentError(problems)
    return sorted(entries.values(), key=lambda i: (i["date"], i["path"]))


def sync(site: Site) -> tuple[list[str], list[str]]:
    """Rewrite the index from the files. Returns the slugs that appeared and those that went away."""
    new = build(site)
    sound = True
    try:
        old = load_index(site.index)
    except ContentError:  # unreadable: the articles are the source of truth, so every article counts as newly indexed
        old, sound = [], False
    if not sound or not site.index.exists() or new != old:
        save_index(site.index, new)
    before, after = {i["slug"] for i in old}, {i["slug"] for i in new}
    return sorted(after - before), sorted(before - after)
