# Slack → Wiki archiver (📌 pin, hourly poll)

Turns Slack Q&A into a living GitHub Wiki, using only free tooling and **no
server to run**. Claude writes the summary inside Slack (via `@Claude` / Claude
Tag); a human 📌-reacts the reply they want kept; an hourly GitHub Actions job
picks it up and publishes it to the
[wiki](https://github.com/dbauerlab/knowledge-base/wiki). There is no Anthropic
API key and no listener process to host.

## End-to-end flow

```
 human tags @Claude in a thread ─► Claude replies with markdown (in Slack)
        │
        ▼
 a human reacts 📌 to that reply
        │
        ▼ (hourly GitHub Actions cron)
 scripts/poll_slack.py  scan
        │  • reads recent channel history + thread replies (SLACK_BOT_TOKEN)
        │  • finds Claude messages carrying a 📌 that aren't archived yet
        │  • writes each as a slugified <title>.md   (scripts/write_wiki_page.py)
        │  • regenerates _Sidebar.md                 (scripts/update_sidebar.py)
        ▼
 commit & push the wiki  (WIKI_PAT)
        │
        ▼
 scripts/poll_slack.py  confirm  ─►  ✅ reply posted back to each thread
```

Why polling? A real-time Slack listener needs an always-on host, which isn't
available for free. GitHub Actions runs the poll on a schedule at no cost
(the repo is public, so Actions minutes are unlimited) — the trade-off is
latency of up to one hour, which is fine for a wiki.

## Components

| File | Role |
| --- | --- |
| [`.github/workflows/slack-poll.yml`](../.github/workflows/slack-poll.yml) | Hourly cron (+ manual `workflow_dispatch`). Checks out the wiki, runs the poller, updates the sidebar, commits & pushes, posts confirmations. |
| [`scripts/poll_slack.py`](../scripts/poll_slack.py) | `scan` mode: find pinned Claude messages and write new pages. `confirm` mode: post ✅ back to the threads (after the push). |
| [`scripts/write_wiki_page.py`](../scripts/write_wiki_page.py) | Slug + write-if-absent helper (never overwrites an existing page). |
| [`scripts/update_sidebar.py`](../scripts/update_sidebar.py) | Regenerates `_Sidebar.md`, grouping pages by tag. |

## Secrets (repo → Settings → Secrets and variables → Actions)

Only two — no `ANTHROPIC_API_KEY`, no Slack signing/app-level token (there's no
listener):

| Secret | Purpose |
| --- | --- |
| `SLACK_BOT_TOKEN` | Read channel history/replies & reactions; post the ✅ confirmations. |
| `WIKI_PAT` | Push to `dbauerlab/knowledge-base.wiki.git` (the wiki is a separate git repo, so `GITHUB_TOKEN` can't reach it). Fine-grained token: **Contents: Read and write** on `dbauerlab/knowledge-base`. |

## Slack app setup

1. **Create / open the app** at <https://api.slack.com/apps>.
2. **OAuth & Permissions → Bot Token Scopes:** `channels:history`,
   `reactions:read`, `users:read`, `chat:write`. Install to the workspace and
   copy the **Bot User OAuth Token** (`xoxb-…`) into the `SLACK_BOT_TOKEN`
   repo secret.
3. **Invite both bots to the channel** `C0BJYM67RC2`: the Claude Tag bot (so it
   answers `@Claude`) and this app's bot (so it can read history and post
   confirmations): `/invite @<app-name>`.

No Event Subscriptions, Socket Mode, or Request URL — the app is only ever
*called by* GitHub Actions; it never receives events.

## Configuration

Set in the workflow's `env:` blocks:

| Variable | Default | Meaning |
| --- | --- | --- |
| `SLACK_CHANNEL_ID` | `C0BJYM67RC2` | Channel to poll. |
| `LOOKBACK_DAYS` | `7` | How far back each run scans. Pinning a message older than this won't be picked up. |
| `WIKI_DIR` | `wiki` | Local wiki checkout path. |

Change the cadence by editing the `cron` line in `slack-poll.yml` (GitHub's
minimum is ~5 minutes; runs can be delayed under load).

## Testing without waiting an hour

Actions tab → **Poll Slack for pinned wiki entries** → **Run workflow**. Pin a
Claude reply first, then trigger it and watch the run.

## Notes & gotchas

- **The wiki must exist.** Create any page once in the GitHub UI so
  `dbauerlab/knowledge-base.wiki.git` exists.
- **Idempotent, quiet in steady state.** A page's existence is the only state —
  the ✅ is posted **only** the run a page is first created, so re-polls don't
  spam the thread.
- **No overwrites.** If a new pin produces the same slug as an existing page,
  it's skipped silently (edit the wiki page directly to update it). Distinct
  answers with identical first-line titles will collide — rare, but possible.
- **Public wiki.** Everything archived is world-readable; keep anything
  sensitive out of the channel.
- **Scheduled workflows pause after 60 days of no repo commits** — the wiki
  pushes themselves keep it active; a dormant channel plus a dormant repo could
  pause it. Any commit re-enables it.
- **Tags / sidebar grouping.** `update_sidebar.py` groups pages by a
  `<!-- tags: … -->` line. Markdown straight from Slack has none, so pages land
  under **Uncategorised** until a tag line is added to the page.
