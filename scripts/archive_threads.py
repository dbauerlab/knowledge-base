#!/usr/bin/env python3
"""Archive Slack bioinformatics Q&A threads to a GitHub Wiki checkout.

For each thread started in the target channel within the last 7 days, the
whole thread is summarised with Claude into a self-contained wiki page and
written as a Markdown file into the local wiki checkout.

Environment variables
----------------------
SLACK_BOT_TOKEN    Slack bot token (xoxb-...) with channels:history + users:read.
ANTHROPIC_API_KEY  Anthropic API key. Resolved automatically by the SDK.
SLACK_CHANNEL_ID   The channel to archive (e.g. C0BJYM67RC2).
WIKI_DIR           Path to the local wiki checkout (default: "wiki").
LOOKBACK_DAYS      Days of history to scan (default: 7).
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone

import anthropic
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

MODEL = "claude-opus-4-8"

# JSON schema Claude must fill in for each thread. Structured output guarantees
# we get a title, tags for sidebar grouping, and a clean Markdown body.
PAGE_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {
            "type": "string",
            "description": "Concise, descriptive page title (a question or topic).",
        },
        "tags": {
            "type": "array",
            "items": {"type": "string"},
            "description": (
                "1-3 short topic tags for grouping, e.g. 'RNA-seq', "
                "'Alignment', 'Variant calling'. Title Case, no '#'."
            ),
        },
        "body": {
            "type": "string",
            "description": (
                "Markdown body of the wiki page: a short summary of the "
                "question, then the resolution/answer, then any useful "
                "commands, links, or caveats. Do NOT include the title as a "
                "heading; it is added separately."
            ),
        },
    },
    "required": ["title", "tags", "body"],
    "additionalProperties": False,
}

SYSTEM_PROMPT = (
    "You are a scientific documentation assistant for a bioinformatics lab. "
    "You are given a Slack Q&A thread. Distil it into a durable, self-contained "
    "knowledge-base page that a lab member could read months later without the "
    "original context. Preserve concrete technical detail: tool names, "
    "parameters, file formats, commands, and the accepted resolution. Be "
    "accurate and do not invent facts not present in the thread."
)


def slug(text: str) -> str:
    """Turn a title into a GitHub-wiki-safe page filename stem."""
    text = re.sub(r"[^\w\s-]", "", text).strip()
    text = re.sub(r"[\s_]+", "-", text)
    return text[:80] or "Untitled"


def build_user_resolver(client: WebClient):
    """Return a function mapping Slack user IDs to display names (cached)."""
    cache: dict[str, str] = {}

    def resolve(user_id: str) -> str:
        if not user_id:
            return "unknown"
        if user_id not in cache:
            try:
                info = client.users_info(user=user_id)
                profile = info["user"]["profile"]
                cache[user_id] = (
                    profile.get("display_name")
                    or profile.get("real_name")
                    or user_id
                )
            except SlackApiError:
                cache[user_id] = user_id
        return cache[user_id]

    return resolve


def fetch_thread_roots(client: WebClient, channel: str, oldest: float):
    """Yield root messages that have replies, from `oldest` until now."""
    cursor = None
    while True:
        try:
            resp = client.conversations_history(
                channel=channel,
                oldest=f"{oldest:.6f}",
                limit=200,
                cursor=cursor,
            )
        except SlackApiError as exc:
            if exc.response.get("error") == "ratelimited":
                delay = int(exc.response.headers.get("Retry-After", "5"))
                time.sleep(delay)
                continue
            raise
        for msg in resp["messages"]:
            # A thread root has replies; skip plain messages and reply copies.
            if msg.get("reply_count", 0) > 0 and msg.get("subtype") is None:
                yield msg
        cursor = resp.get("response_metadata", {}).get("next_cursor")
        if not cursor:
            break


def fetch_replies(client: WebClient, channel: str, thread_ts: str):
    """Return all messages in a thread, oldest first."""
    messages = []
    cursor = None
    while True:
        try:
            resp = client.conversations_replies(
                channel=channel, ts=thread_ts, limit=200, cursor=cursor
            )
        except SlackApiError as exc:
            if exc.response.get("error") == "ratelimited":
                delay = int(exc.response.headers.get("Retry-After", "5"))
                time.sleep(delay)
                continue
            raise
        messages.extend(resp["messages"])
        cursor = resp.get("response_metadata", {}).get("next_cursor")
        if not cursor:
            break
    return messages


def render_thread(messages, resolve) -> str:
    """Render a thread as plain text for the model to summarise."""
    lines = []
    for msg in messages:
        author = resolve(msg.get("user") or msg.get("bot_id", ""))
        ts = datetime.fromtimestamp(float(msg["ts"]), tz=timezone.utc)
        text = msg.get("text", "").strip()
        lines.append(f"[{ts:%Y-%m-%d %H:%M} UTC] {author}: {text}")
    return "\n".join(lines)


def summarise(client: anthropic.Anthropic, transcript: str) -> dict:
    """Ask Claude to turn a thread transcript into a structured wiki page."""
    response = client.messages.create(
        model=MODEL,
        max_tokens=4096,
        system=SYSTEM_PROMPT,
        output_config={"format": {"type": "json_schema", "schema": PAGE_SCHEMA}},
        messages=[
            {
                "role": "user",
                "content": (
                    "Summarise the following Slack thread into a wiki page.\n\n"
                    f"---\n{transcript}\n---"
                ),
            }
        ],
    )
    if response.stop_reason == "refusal":
        raise RuntimeError("Model refused to summarise the thread.")
    text = next(b.text for b in response.content if b.type == "text")
    return json.loads(text)


def write_page(wiki_dir: str, thread_ts: str, permalink: str, page: dict) -> str:
    """Write a wiki page Markdown file. Returns the filename written."""
    filename = f"{slug(page['title'])}.md"
    path = os.path.join(wiki_dir, filename)
    tags = ", ".join(page.get("tags") or ["Uncategorised"])
    header = (
        f"<!-- thread_ts: {thread_ts} -->\n"
        f"<!-- tags: {tags} -->\n"
    )
    footer = (
        f"\n\n---\n\n*Archived from Slack on {datetime.now(timezone.utc):%Y-%m-%d}."
        + (f" [View original thread]({permalink})." if permalink else "")
        + "*\n"
    )
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(header)
        fh.write(f"# {page['title']}\n\n")
        fh.write(page["body"].strip())
        fh.write(footer)
    return filename


def already_archived(wiki_dir: str, thread_ts: str) -> bool:
    """True if a page for this thread_ts already exists (idempotency)."""
    marker = f"<!-- thread_ts: {thread_ts} -->"
    for name in os.listdir(wiki_dir):
        if not name.endswith(".md"):
            continue
        try:
            with open(os.path.join(wiki_dir, name), encoding="utf-8") as fh:
                if marker in fh.read(200):
                    return True
        except OSError:
            continue
    return False


def main() -> int:
    channel = os.environ["SLACK_CHANNEL_ID"]
    wiki_dir = os.environ.get("WIKI_DIR", "wiki")
    lookback = int(os.environ.get("LOOKBACK_DAYS", "7"))

    if not os.path.isdir(wiki_dir):
        print(f"Wiki directory '{wiki_dir}' does not exist.", file=sys.stderr)
        return 1

    slack = WebClient(token=os.environ["SLACK_BOT_TOKEN"])
    claude = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the env
    resolve = build_user_resolver(slack)

    oldest = (datetime.now(timezone.utc) - timedelta(days=lookback)).timestamp()

    archived = 0
    for root in fetch_thread_roots(slack, channel, oldest):
        thread_ts = root["ts"]
        if already_archived(wiki_dir, thread_ts):
            print(f"Skipping already-archived thread {thread_ts}")
            continue

        messages = fetch_replies(slack, channel, thread_ts)
        if len(messages) < 2:
            continue  # no actual discussion

        transcript = render_thread(messages, resolve)
        try:
            page = summarise(claude, transcript)
        except (RuntimeError, json.JSONDecodeError, KeyError) as exc:
            print(f"Failed to summarise thread {thread_ts}: {exc}", file=sys.stderr)
            continue

        permalink = ""
        try:
            permalink = slack.chat_getPermalink(
                channel=channel, message_ts=thread_ts
            )["permalink"]
        except SlackApiError:
            pass

        filename = write_page(wiki_dir, thread_ts, permalink, page)
        archived += 1
        print(f"Archived thread {thread_ts} -> {filename}")

    print(f"Done. Archived {archived} new thread(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
