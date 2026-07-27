#!/usr/bin/env python3
"""Write a wiki page from markdown supplied via the MARKDOWN env var.

Used by the `wiki-push.yml` workflow. Derives a page title from the markdown's
first H1 (falling back to the first non-empty line), slugifies it into a
GitHub-wiki-safe filename, and writes `<WIKI_DIR>/<slug>.md`.

It never overwrites an existing page — that would clobber manual edits — and
instead reports `skipped=true` so the workflow can post a friendly notice.

Step outputs are appended to `$GITHUB_OUTPUT`:
    skipped   "true" | "false"
    filename  the .md filename
    title     the derived page title
    slug      the filename stem (also the wiki page name)

Environment variables
----------------------
MARKDOWN   The markdown body to write (required).
WIKI_DIR   Path to the local wiki checkout (default: "wiki").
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


def emit_outputs(**outputs: str) -> None:
    """Append key=value lines to the GitHub Actions step output file."""
    out_path = os.environ.get("GITHUB_OUTPUT")
    if not out_path:
        return
    with open(out_path, "a", encoding="utf-8") as fh:
        for key, value in outputs.items():
            fh.write(f"{key}={value}\n")


def main() -> int:
    wiki_dir = os.environ.get("WIKI_DIR", "wiki")
    markdown = (os.environ.get("MARKDOWN") or "").strip()

    if not markdown:
        print("No markdown content supplied (MARKDOWN is empty).", file=sys.stderr)
        return 1
    if not os.path.isdir(wiki_dir):
        print(f"Wiki directory '{wiki_dir}' does not exist.", file=sys.stderr)
        return 1

    title = derive_title(markdown)
    stem = slug(title)
    filename = f"{stem}.md"
    path = os.path.join(wiki_dir, filename)

    if os.path.exists(path):
        print(f"Page '{filename}' already exists — skipping (won't overwrite).")
        emit_outputs(skipped="true", filename=filename, title=title, slug=stem)
        return 0

    with open(path, "w", encoding="utf-8") as fh:
        fh.write(markdown.rstrip() + "\n")

    print(f"Wrote {path}")
    emit_outputs(skipped="false", filename=filename, title=title, slug=stem)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
