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
| [`slack_app/app.py`](../slack_app/app.py) | Slack Bolt app (**Socket Mode**). Listens for `reaction_added` with 📌, finds the most recent **Claude** message in the thread, and fires the `wiki_entry` `repository_dispatch`. |
| [`Dockerfile`](../Dockerfile) / [`compose.yaml`](../compose.yaml) | Package and run the app as an always-on container (`restart: unless-stopped`). |
| [`.github/workflows/wiki-push.yml`](../.github/workflows/wiki-push.yml) | Triggered by the dispatch. Writes the markdown to the wiki, updates the sidebar, commits & pushes, and posts a Slack confirmation. |
| [`scripts/write_wiki_page.py`](../scripts/write_wiki_page.py) | Turns the payload markdown into a slugified `.md` page; refuses to overwrite an existing page. |
| [`scripts/update_sidebar.py`](../scripts/update_sidebar.py) | Regenerates `_Sidebar.md`, grouping pages by tag. |

## Secrets

### GitHub Actions (repo → Settings → Secrets and variables → Actions)

| Secret | Purpose |
| --- | --- |
| `WIKI_PAT` | Push access to `dbauerlab/knowledge-base.wiki.git`. A wiki is a separate git repo, so `GITHUB_TOKEN` is not sufficient. Fine-grained token: **Contents: Read and write** on `dbauerlab/knowledge-base`. |
| `SLACK_BOT_TOKEN` | Used by the workflow to post the confirmation back to the thread. |

`ANTHROPIC_API_KEY` is **not** required — Claude Tag does the summarising in Slack.

### Slack app (the container's environment — `.env`)

| Variable | Purpose |
| --- | --- |
| `SLACK_BOT_TOKEN` | Bot token (`xoxb-…`). Scopes: `reactions:read`, `channels:history` (and `groups:history` for private channels), `chat:write`, `users:read`. |
| `SLACK_APP_TOKEN` | App-level token (`xapp-…`) with the `connections:write` scope — opens the Socket Mode connection. |
| `WIKI_PAT` | GitHub PAT with `repo` scope, used to fire `repository_dispatch`. (Same token as the Actions secret.) |
| `GITHUB_REPO` | Dispatch target, defaults to `dbauerlab/knowledge-base`. |

## Slack app setup

Socket Mode means the app dials **out** to Slack — no public URL, no reverse
proxy, no Request URL to configure.

1. **Create / open the app** at <https://api.slack.com/apps>.
2. **OAuth & Permissions** → add the bot scopes: `reactions:read`,
   `channels:history`, `groups:history`, `chat:write`, `users:read`. Install
   (or reinstall) to the workspace and copy the **Bot User OAuth Token** into
   `SLACK_BOT_TOKEN`.
3. **Socket Mode** → toggle **Enable Socket Mode → On**. Slack prompts you to
   create an **app-level token** with the `connections:write` scope — generate
   it and copy it into `SLACK_APP_TOKEN`. (You can also manage it under **Basic
   Information → App-Level Tokens**.)
4. **Event Subscriptions** → **Enable Events → On**, then under **Subscribe to
   bot events** add **`reaction_added`** and save. In Socket Mode there is *no*
   Request URL — events arrive over the socket.
5. **Invite both bots to the channel**: the Claude Tag bot (so it can answer
   `@Claude`) and this app's bot (so it receives reactions and can post
   confirmations): `/invite @<app-name>`.

## Running the app (Docker)

```bash
cp .env.example .env      # then fill in the four values
docker compose up -d --build
```

That's it — the container runs the Socket Mode listener with no exposed ports.

- **Logs:** `docker compose logs -f`
- **Update after a code change:** `docker compose up -d --build`
- **Stop:** `docker compose down`

### Keeping it always on

`restart: unless-stopped` in `compose.yaml` restarts the container if it
crashes and when the Docker daemon restarts. For it to survive a full reboot,
Docker itself must start on boot (Docker Desktop: *Settings → General → Start
Docker Desktop when you sign in*; Linux: `sudo systemctl enable docker`).

Because it runs on this machine, the listener is only up while the machine is
powered on with Docker running. If you need it up 24/7 independent of a
workstation, build the same image on an always-on host — no code changes; only
`.env` moves with it.

## Notes & gotchas

- **The wiki must exist.** Create any page once in the GitHub UI so
  `dbauerlab/knowledge-base.wiki.git` exists.
- **`repository_dispatch` only triggers workflows on the default branch** —
  `wiki-push.yml` must be on `main` (it is, once this work is merged).
- **No overwrites.** If a page with the same slug already exists, the workflow
  skips it and says so in the thread — edit the wiki page directly to update it.
- **Tags / sidebar grouping.** `update_sidebar.py` groups pages by a
  `<!-- tags: … -->` metadata line. Markdown coming straight from Slack won't
  have one, so those pages land under **Uncategorised** until a tag line is
  added to the page.
