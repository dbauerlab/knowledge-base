#!/usr/bin/env python3
"""Poll a Slack channel for 📌-pinned Claude replies and archive them.

Run in two modes by the `slack-poll.yml` GitHub Actions workflow:

    poll_slack.py scan      Scan recent history + thread replies for Claude
                            messages that carry a 📌 reaction. Write each one
                            (that isn't already archived) into the wiki
                            checkout, and record newly-created pages in the
                            manifest file (NEW_PAGES_FILE).

    poll_slack.py confirm   Read the manifest and post a ✅ reply into each
                            source thread. Run only AFTER the wiki push
                            succeeds, so we never confirm a page that didn't
                            actually land.

Splitting scan/confirm means a failed wiki push (which aborts the workflow
before `confirm`) leaves no false ✅ in Slack.

Environment variables
----------------------
SLACK_BOT_TOKEN   Bot token (xoxb-...): channels:history, reactions:read,
                  users:read, chat:write.
SLACK_CHANNEL_ID  Channel to poll (e.g. C0BJYM67RC2).
WIKI_DIR          Path to the local wiki checkout (default: "wiki").
LOOKBACK_DAYS     How many days of history to scan (default: 7).
NEW_PAGES_FILE    Path to the manifest JSON shared between scan and confirm.
GITHUB_OUTPUT     (set by Actions) — scan appends `written=<count>`.
GITHUB_REPO       owner/repo, for building the wiki page URL in confirmations
                  (default: dbauerlab/knowledge-base).
"""

from __future__ import annotations

import json
import os
import sys
import time

from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

# Import the shared page-writing helpers from the sibling script.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from write_wiki_page import write_page_if_absent  # noqa: E402

PIN_EMOJI = "pushpin"        # the 📌 reaction shortcode
CLAUDE_BOT_NAME = "Claude"   # display name of the Claude Tag bot
GITHUB_REPO = os.environ.get("GITHUB_REPO", "dbauerlab/knowledge-base")


# --------------------------------------------------------------------------- #
# Slack helpers
# --------------------------------------------------------------------------- #
def _call(method, **kwargs):
    """Call a Slack Web API method, retrying once on rate limiting."""
    while True:
        try:
            return method(**kwargs)
        except SlackApiError as exc:
            if exc.response.get("error") == "ratelimited":
                delay = int(exc.response.headers.get("Retry-After", "5"))
                time.sleep(delay)
                continue
            raise


def _name_matches_claude(name: str) -> bool:
    return (name or "").strip().lower() == CLAUDE_BOT_NAME.lower()


def _is_claude_message(message: dict, client: WebClient) -> bool:
    """Best-effort check that a message was authored by the Claude bot."""
    if _name_matches_claude(message.get("username", "")):
        return True

    bot_id = message.get("bot_id")
    if bot_id:
        try:
            info = _call(client.bots_info, bot=bot_id)
            if _name_matches_claude(info["bot"].get("name", "")):
                return True
        except SlackApiError:
            pass

    user = message.get("user")
    if user:
        try:
            profile = _call(client.users_info, user=user)["user"]["profile"]
            display = profile.get("display_name") or profile.get("real_name") or ""
            if _name_matches_claude(display):
                return True
        except SlackApiError:
            pass

    return False


def _has_pushpin(message: dict) -> bool:
    return any(r.get("name") == PIN_EMOJI for r in message.get("reactions", []))


def _iter_history(client: WebClient, channel: str, oldest: float):
    """Yield top-level messages in the channel since `oldest`."""
    cursor = None
    while True:
        resp = _call(
            client.conversations_history,
            channel=channel,
            oldest=f"{oldest:.6f}",
            limit=200,
            cursor=cursor,
        )
        yield from resp["messages"]
        cursor = resp.get("response_metadata", {}).get("next_cursor")
        if not cursor:
            break


def _iter_replies(client: WebClient, channel: str, thread_ts: str):
    """Yield all messages in a thread (parent + replies)."""
    cursor = None
    while True:
        resp = _call(
            client.conversations_replies,
            channel=channel,
            ts=thread_ts,
            limit=200,
            cursor=cursor,
        )
        yield from resp["messages"]
        cursor = resp.get("response_metadata", {}).get("next_cursor")
        if not cursor:
            break


# --------------------------------------------------------------------------- #
# Modes
# --------------------------------------------------------------------------- #
def scan() -> int:
    channel = os.environ["SLACK_CHANNEL_ID"]
    wiki_dir = os.environ.get("WIKI_DIR", "wiki")
    lookback = int(os.environ.get("LOOKBACK_DAYS", "7"))
    manifest_path = os.environ.get("NEW_PAGES_FILE", "new_pages.json")

    if not os.path.isdir(wiki_dir):
        print(f"Wiki directory '{wiki_dir}' does not exist.", file=sys.stderr)
        return 1

    client = WebClient(token=os.environ["SLACK_BOT_TOKEN"])
    oldest = time.time() - lookback * 86400

    new_pages: list[dict] = []
    seen: set[str] = set()  # dedupe: a thread parent appears in history and replies

    for parent in _iter_history(client, channel, oldest):
        candidates = [parent]
        if parent.get("reply_count", 0) > 0:
            candidates = list(_iter_replies(client, channel, parent["ts"]))

        for msg in candidates:
            ts = msg.get("ts")
            if not ts or ts in seen:
                continue
            seen.add(ts)

            if not _has_pushpin(msg) or not _is_claude_message(msg, client):
                continue
            markdown = (msg.get("text") or "").strip()
            if not markdown:
                continue

            written, filename, title, stem = write_page_if_absent(wiki_dir, markdown)
            if written:
                new_pages.append(
                    {
                        "channel": channel,
                        # reply → post in its thread; top-level → start one on it
                        "thread_ts": msg.get("thread_ts") or ts,
                        "slug": stem,
                        "title": title,
                    }
                )
                print(f"Archived pinned message {ts} -> {filename}")

    with open(manifest_path, "w", encoding="utf-8") as fh:
        json.dump(new_pages, fh)

    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as fh:
            fh.write(f"written={len(new_pages)}\n")

    print(f"Scan complete. {len(new_pages)} new page(s).")
    return 0


def confirm() -> int:
    manifest_path = os.environ.get("NEW_PAGES_FILE", "new_pages.json")
    if not os.path.exists(manifest_path):
        print("No manifest; nothing to confirm.")
        return 0

    with open(manifest_path, encoding="utf-8") as fh:
        new_pages = json.load(fh)
    if not new_pages:
        print("No new pages; nothing to confirm.")
        return 0

    client = WebClient(token=os.environ["SLACK_BOT_TOKEN"])
    for page in new_pages:
        url = f"https://github.com/{GITHUB_REPO}/wiki/{page['slug']}"
        try:
            _call(
                client.chat_postMessage,
                channel=page["channel"],
                thread_ts=page["thread_ts"],
                text=f"📌 Archived to the wiki: {url}",
                unfurl_links=False,
            )
        except SlackApiError as exc:
            # A confirmation failure must not fail the run — the page is saved.
            print(f"Confirmation failed for {page['slug']}: {exc}", file=sys.stderr)

    print(f"Posted {len(new_pages)} confirmation(s).")
    return 0


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else "scan"
    if mode == "scan":
        return scan()
    if mode == "confirm":
        return confirm()
    print(f"Unknown mode '{mode}' (expected 'scan' or 'confirm').", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
