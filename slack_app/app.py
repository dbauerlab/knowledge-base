#!/usr/bin/env python3
"""Slack listener that pushes 📌-pinned Claude replies to the GitHub Wiki.

Flow
----
1. A human tags @Claude in a thread (Claude Tag, Enterprise). Claude replies
   with formatted markdown directly in Slack.
2. Someone reacts to that reply with 📌 (``:pushpin:``).
3. This app catches the ``reaction_added`` event, finds the most recent
   message from the Claude bot in that thread, and triggers the
   ``wiki_entry`` ``repository_dispatch`` on the GitHub repo. The
   ``wiki-push.yml`` workflow then writes the markdown to the wiki.

This app does NOT call the Anthropic API — Claude Tag produces the summary
inside Slack. We only shuttle its markdown to GitHub.

Runs in Socket Mode — the app dials out to Slack over a WebSocket, so it needs
no public URL, no TLS, and no inbound ports. It only needs outbound internet.

Environment variables
----------------------
SLACK_BOT_TOKEN   Bot token (xoxb-...): reactions:read, channels:history /
                  groups:history, chat:write, users:read.
SLACK_APP_TOKEN   App-level token (xapp-...) with the connections:write scope,
                  used to open the Socket Mode connection.
WIKI_PAT          GitHub PAT with repo scope, used to fire repository_dispatch.
GITHUB_REPO       owner/repo to dispatch to (default: dbauerlab/knowledge-base).
"""

from __future__ import annotations

import logging
import os

import requests
from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler

logging.basicConfig(level=logging.INFO)

PIN_EMOJI = "pushpin"          # the 📌 reaction shortcode
CLAUDE_BOT_NAME = "Claude"     # display name of the Claude Tag bot
GITHUB_REPO = os.environ.get("GITHUB_REPO", "dbauerlab/knowledge-base")

# Socket Mode: no signing secret needed (auth is the bot + app-level tokens).
app = App(token=os.environ["SLACK_BOT_TOKEN"])


def _name_matches_claude(name: str) -> bool:
    return name.strip().lower() == CLAUDE_BOT_NAME.lower()


def _is_claude_message(message: dict, client) -> bool:
    """Best-effort check that a message was authored by the Claude bot."""
    # Bot messages frequently carry a username directly.
    if _name_matches_claude(message.get("username", "")):
        return True

    # Resolve the bot profile name.
    bot_id = message.get("bot_id")
    if bot_id:
        try:
            info = client.bots_info(bot=bot_id)
            if _name_matches_claude(info["bot"].get("name", "")):
                return True
        except Exception:  # noqa: BLE001 - non-fatal lookup
            pass

    # Fall back to the app bot's user profile display/real name.
    user = message.get("user")
    if user:
        try:
            profile = client.users_info(user=user)["user"]["profile"]
            display = profile.get("display_name") or profile.get("real_name") or ""
            if _name_matches_claude(display):
                return True
        except Exception:  # noqa: BLE001
            pass

    return False


def _resolve_thread_ts(client, channel: str, ts: str) -> str:
    """Return the thread root ts for the reacted message (itself if a root)."""
    try:
        resp = client.conversations_replies(channel=channel, ts=ts, limit=1)
        msgs = resp.get("messages", [])
        if msgs and msgs[0].get("thread_ts"):
            return msgs[0]["thread_ts"]
    except Exception:  # noqa: BLE001
        pass
    return ts


def _find_latest_claude_message(client, channel: str, thread_ts: str):
    """Return the most recent Claude-authored message in the thread, or None."""
    resp = client.conversations_replies(channel=channel, ts=thread_ts, limit=200)
    for msg in reversed(resp.get("messages", [])):  # newest first
        if _is_claude_message(msg, client):
            return msg
    return None


def _dispatch_wiki_entry(markdown: str, channel: str, thread_ts: str) -> None:
    """Fire the wiki_entry repository_dispatch on the GitHub repo."""
    response = requests.post(
        f"https://api.github.com/repos/{GITHUB_REPO}/dispatches",
        headers={
            "Authorization": f"Bearer {os.environ['WIKI_PAT']}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
        json={
            "event_type": "wiki_entry",
            "client_payload": {
                "markdown": markdown,
                "channel": channel,
                "thread_ts": thread_ts,
            },
        },
        timeout=15,
    )
    response.raise_for_status()


@app.event("reaction_added")
def handle_reaction_added(event, client, logger):
    # Only the pushpin reaction on a message triggers an archive.
    if event.get("reaction") != PIN_EMOJI:
        return
    item = event.get("item", {})
    if item.get("type") != "message":
        return

    channel = item["channel"]
    thread_ts = _resolve_thread_ts(client, channel, item["ts"])

    claude_msg = _find_latest_claude_message(client, channel, thread_ts)
    if claude_msg is None:
        client.chat_postMessage(
            channel=channel,
            thread_ts=thread_ts,
            text=(
                ":warning: I couldn't find a message from *Claude* in this thread "
                "to archive. Tag @Claude to generate a summary first, then 📌 that "
                "reply."
            ),
        )
        return

    markdown = (claude_msg.get("text") or "").strip()
    if not markdown:
        client.chat_postMessage(
            channel=channel,
            thread_ts=thread_ts,
            text=":warning: Claude's message looks empty — nothing to archive.",
        )
        return

    try:
        _dispatch_wiki_entry(markdown, channel, thread_ts)
    except Exception as exc:  # noqa: BLE001
        logger.exception("repository_dispatch failed")
        client.chat_postMessage(
            channel=channel,
            thread_ts=thread_ts,
            text=f":x: Failed to push to the wiki: {exc}",
        )
        return

    logger.info("Dispatched wiki_entry for thread %s in %s", thread_ts, channel)


if __name__ == "__main__":
    SocketModeHandler(app, os.environ["SLACK_APP_TOKEN"]).start()
