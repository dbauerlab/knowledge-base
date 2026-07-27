#!/usr/bin/env python3
"""Helpers for turning a markdown blob into a GitHub-wiki page file.

Importable by `poll_slack.py`; also runnable standalone for manual testing
(reads MARKDOWN + WIKI_DIR from the environment).

A page is written as `<WIKI_DIR>/<slug>.md`, where the slug comes from the
markdown's first H1 (or first non-empty line). Existing pages are never
overwritten — that would clobber manual edits — so writes are idempotent.
"""

from __future__ import annotations

import os
import re
import sys


def slug(text: str) -> str:
    """Turn a title into a GitHub-wiki-safe page filename stem."""
    text = re.sub(r"[^\w\s-]", "", text).strip()
    text = re.sub(r"[\s_]+", "-", text)
    return text[:80] or "Untitled"


def derive_title(markdown: str) -> str:
    """Prefer the first H1; otherwise the first non-empty line."""
    for line in markdown.splitlines():
        match = re.match(r"^#\s+(.*)", line.strip())
        if match:
            return match.group(1).strip()
    for line in markdown.splitlines():
        if line.strip():
            return line.strip()[:80]
    return "Untitled"


def write_page_if_absent(wiki_dir: str, markdown: str):
    """Write a wiki page unless one with the same slug already exists.

    Returns (written: bool, filename: str, title: str, stem: str).
    `written` is False when the page already existed (nothing changed).
    """
    title = derive_title(markdown)
    stem = slug(title)
    filename = f"{stem}.md"
    path = os.path.join(wiki_dir, filename)

    if os.path.exists(path):
        return False, filename, title, stem

    with open(path, "w", encoding="utf-8") as fh:
        fh.write(markdown.rstrip() + "\n")
    return True, filename, title, stem


def main() -> int:
    wiki_dir = os.environ.get("WIKI_DIR", "wiki")
    markdown = (os.environ.get("MARKDOWN") or "").strip()
    if not markdown:
        print("No markdown content supplied (MARKDOWN is empty).", file=sys.stderr)
        return 1
    if not os.path.isdir(wiki_dir):
        print(f"Wiki directory '{wiki_dir}' does not exist.", file=sys.stderr)
        return 1

    written, filename, _title, _stem = write_page_if_absent(wiki_dir, markdown)
    print(f"{'Wrote' if written else 'Skipped (exists)'}: {filename}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
