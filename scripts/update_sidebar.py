#!/usr/bin/env python3
"""Regenerate `_Sidebar.md` for the GitHub Wiki from the current pages.

Scans every Markdown page in the wiki checkout, reads its tag metadata and
title, and writes a `_Sidebar.md` that groups pages by their primary tag.

Pages are expected to carry metadata written by ``archive_threads.py``:

    <!-- tags: RNA-seq, Alignment -->
    # Page title

Files without tags are grouped under "Uncategorised". The reserved wiki pages
(`_Sidebar`, `_Footer`, `Home`) are never listed.

Environment variables
----------------------
WIKI_DIR    Path to the local wiki checkout (default: "wiki").
"""

from __future__ import annotations

import os
import re
import sys

RESERVED = {"_Sidebar", "_Footer", "Home"}
TAGS_RE = re.compile(r"<!--\s*tags:\s*(.*?)\s*-->", re.IGNORECASE)
H1_RE = re.compile(r"^#\s+(.*)", re.MULTILINE)


def page_link(filename: str) -> str:
    """GitHub wiki links use the filename stem with spaces as hyphens."""
    return filename[:-3] if filename.endswith(".md") else filename


def read_metadata(path: str, filename: str) -> tuple[str, list[str]]:
    """Return (title, tags) for a page."""
    with open(path, encoding="utf-8") as fh:
        content = fh.read()

    tag_match = TAGS_RE.search(content)
    tags = (
        [t.strip() for t in tag_match.group(1).split(",") if t.strip()]
        if tag_match
        else []
    )

    title_match = H1_RE.search(content)
    title = title_match.group(1).strip() if title_match else page_link(filename)

    return title, tags or ["Uncategorised"]


def build_sidebar(wiki_dir: str) -> str:
    """Build the sidebar Markdown grouped by primary tag."""
    groups: dict[str, list[tuple[str, str]]] = {}

    for filename in sorted(os.listdir(wiki_dir)):
        if not filename.endswith(".md"):
            continue
        if page_link(filename) in RESERVED:
            continue

        title, tags = read_metadata(os.path.join(wiki_dir, filename), filename)
        primary = tags[0]  # group by the first tag
        groups.setdefault(primary, []).append((title, page_link(filename)))

    lines = ["## Knowledge base", ""]
    lines.append("[Home](Home)")
    lines.append("")

    for tag in sorted(groups):
        lines.append(f"### {tag}")
        for title, link in sorted(groups[tag]):
            # Escape the link target: GitHub maps spaces in the stem to hyphens.
            lines.append(f"- [{title}]({link})")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    wiki_dir = os.environ.get("WIKI_DIR", "wiki")
    if not os.path.isdir(wiki_dir):
        print(f"Wiki directory '{wiki_dir}' does not exist.", file=sys.stderr)
        return 1

    sidebar = build_sidebar(wiki_dir)
    out_path = os.path.join(wiki_dir, "_Sidebar.md")
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(sidebar)

    print(f"Wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
