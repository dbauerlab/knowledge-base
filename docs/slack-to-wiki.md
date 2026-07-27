# Slack → Wiki archiver (📌 pin-to-publish)

Archives bioinformatics Q&A from Slack into the
[`dbauerlab/knowledge-base`](https://github.com/dbauerlab/knowledge-base/wiki)
GitHub Wiki. The summary is written **by Claude inside Slack** (via Claude Tag,
Enterprise) — this project only moves that markdown to the wiki when a human
approves it with a 📌 reaction. There is no Anthropic API key and no
summarisation code here.

## End-to-end flow

```
 human tags @Claude in a thread
        │
        ▼
 Claude Tag replies with formatted markdown  (in Slack)
        │
        ▼
 someone reacts 📌 to Claude's reply
        │
        ▼
 slack_app/app.py  ── reaction_added ──►  finds latest Claude message in thread
        │
        ▼
 repository_dispatch  (event_type: "wiki_entry", payload: markdown + channel + thread_ts)
        │
        ▼
 .github/workflows/wiki-push.yml
        │  • writes markdown to a slugified <title>.md (skips if it already exists)
        │  • regenerates _Sidebar.md
        │  • commits & pushes the wiki
        ▼
 ✅ confirmation posted back to the Slack thread
```

## Components

| File | Role |
| --- | --- |
| [`slack_app/app.py`](../slack_app/app.py) | Slack Bolt app. Listens for `reaction_added` with 📌, finds the most recent **Claude** message in the thread, and fires the `wiki_entry` `repository_dispatch`. |
| [`.github/workflows/wiki-push.yml`](../.github/workflows/wiki-push.yml) | Triggered by the dispatch. Writes the markdown to the wiki, updates the sidebar, commits & pushes, and posts a Slack confirmation. |
| [`scripts/write_wiki_page.py`](../scripts/write_wiki_page.py) | Turns the payload markdown into a slugified `.md` page; refuses to overwrite an existing page. |
| [`scripts/update_sidebar.py`](../scripts/update_sidebar.py) | Regenerates `_Sidebar.md`, grouping pages by tag. |

## Secrets

### GitHub Actions (repo → Settings → Secrets and variables → Actions)

| Secret | Purpose |
| --- | --- |
| `WIKI_PAT` | Push access to `dbauerlab/knowledge-base.wiki.git`. A wiki is a separate git repo, so `GITHUB_TOKEN` is not sufficient. Fine-grained token: **Contents: Read and write** on `dbauerlab/knowledge-base`. |
| `SLACK_BOT_TOKEN` | Used by the workflow to post the confirmation back to the thread. |

`ANTHROPIC_API_KEY` is **no longer required** — Claude Tag does the summarising in Slack.

### Slack app (environment where `slack_app/app.py` runs)

| Variable | Purpose |
| --- | --- |
| `SLACK_BOT_TOKEN` | Bot token (`xoxb-…`). Scopes: `reactions:read`, `channels:history` (and `groups:history` for private channels), `chat:write`, `users:read`. |
| `SLACK_SIGNING_SECRET` | Verifies incoming Slack event requests. |
| `WIKI_PAT` | GitHub PAT with `repo` scope, used to fire `repository_dispatch`. (Same token as the Actions secret.) |
| `GITHUB_REPO` | Dispatch target, defaults to `dbauerlab/knowledge-base`. |
| `PORT` | Port the events endpoint listens on (default `3000`). |

## Slack app setup

1. **Create / open the app** at <https://api.slack.com/apps>.
2. **OAuth & Permissions** → add the bot scopes: `reactions:read`,
   `channels:history`, `groups:history`, `chat:write`, `users:read`. Install
   (or reinstall) the app to the workspace and copy the **Bot User OAuth Token**
   into `SLACK_BOT_TOKEN`.
3. **Basic Information** → copy the **Signing Secret** into `SLACK_SIGNING_SECRET`.
4. **Deploy `slack_app/app.py`** somewhere publicly reachable over HTTPS (see
   below). It serves the events endpoint at **`/slack/events`**.
5. **Event Subscriptions** → toggle **Enable Events → On**. Set the
   **Request URL** to your deployment's events endpoint, e.g.
   `https://<your-host>/slack/events`. Slack sends a one-time `url_verification`
   challenge; Bolt answers it automatically, so the URL turns green once the app
   is running and reachable.
6. Under **Subscribe to bot events**, add **`reaction_added`**. Save changes
   (this may prompt a reinstall).
7. **Invite both bots to the channel**: the Claude Tag bot (so it can answer
   `@Claude`) and this app's bot (so it receives reactions and can post
   confirmations): `/invite @<app-name>`.

### Running the app

Any always-on host works — a small VM, a container platform, or an internal
service. During development you can expose a local run with an HTTPS tunnel
(e.g. `ngrok http 3000`) and point the Request URL at the tunnel.

```bash
pip install -r requirements.txt

export SLACK_BOT_TOKEN=xoxb-...
export SLACK_SIGNING_SECRET=...
export WIKI_PAT=github_pat_...
export GITHUB_REPO=dbauerlab/knowledge-base   # optional; this is the default

python slack_app/app.py     # serves on http://0.0.0.0:$PORT , path /slack/events
```

## Notes & gotchas

- **`repository_dispatch` only triggers workflows on the default branch.**
  `wiki-push.yml` must be merged to `main` before a 📌 will do anything.
- **The wiki must exist.** Create any page once in the GitHub UI so
  `dbauerlab/knowledge-base.wiki.git` exists.
- **No overwrites.** If a page with the same slug already exists, the workflow
  skips it and says so in the thread — edit the wiki page directly to update it.
- **Tags / sidebar grouping.** `update_sidebar.py` groups pages by a
  `<!-- tags: … -->` metadata line. Markdown coming straight from Slack won't
  have one, so those pages land under **Uncategorised** until a tag line is
  added to the page.
