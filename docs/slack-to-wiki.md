# Slack → Wiki archiver

Automatically archives bioinformatics Q&A threads from Slack into the
[`dbauerlab/knowledge-base`](https://github.com/dbauerlab/knowledge-base/wiki)
GitHub Wiki, summarising each thread with the Claude API.

## What it does

A scheduled GitHub Actions workflow ([`.github/workflows/slack-to-wiki.yml`](../.github/workflows/slack-to-wiki.yml)):

1. Fetches threads from the last 7 days in Slack channel `C0BJYM67RC2`.
2. Summarises each thread into a self-contained wiki page with Claude
   (`claude-opus-4-8`) — see [`scripts/archive_threads.py`](../scripts/archive_threads.py).
3. Regenerates `_Sidebar.md`, grouping pages by tag — see
   [`scripts/update_sidebar.py`](../scripts/update_sidebar.py).
4. Commits and pushes the changes to the wiki repository.

It runs every **day at 11:00 UTC** and can also be triggered manually from
the **Actions** tab (**Run workflow**).

## Required secrets

Add these three repository secrets under **Settings → Secrets and variables →
Actions → New repository secret**:

| Secret | Purpose | How to obtain |
| --- | --- | --- |
| `WIKI_PAT` | Push access to the wiki repository (`dbauerlab/knowledge-base.wiki.git`). A wiki is a separate Git repo, so `GITHUB_TOKEN` is not sufficient. | Create a GitHub **fine-grained personal access token** (or a classic token with the `repo` scope) that can write to `dbauerlab/knowledge-base`. Fine-grained: grant **Contents: Read and write** on that repository. |
| `SLACK_BOT_TOKEN` | Read channel history and resolve user names. | In your Slack app's **OAuth & Permissions**, add the bot scopes `channels:history` (or `groups:history` for private channels), `users:read`, and install the app to the workspace. Copy the **Bot User OAuth Token** (`xoxb-…`). The bot must be a member of channel `C0BJYM67RC2`. |
| `ANTHROPIC_API_KEY` | Authenticate to the Claude API for summarisation. | Create a key in the [Anthropic Console](https://console.anthropic.com/) → **API Keys**. |

> **Note on the wiki repository:** the workflow checks out
> `dbauerlab/knowledge-base.wiki` (the wiki's backing repo). The wiki must have
> been initialised at least once (create any page in the GitHub UI) before the
> `.wiki.git` repository exists.

## Configuration

Non-secret settings live in the workflow's `env:` block:

| Variable | Default | Meaning |
| --- | --- | --- |
| `SLACK_CHANNEL_ID` | `C0BJYM67RC2` | Channel to archive. |
| `WIKI_DIR` | `wiki` | Local checkout path of the wiki. |
| `LOOKBACK_DAYS` | `7` | How many days of history to scan (set on the archive step). |

## Running locally

```bash
pip install -r requirements.txt

# Point at a local clone of the wiki
git clone https://github.com/dbauerlab/knowledge-base.wiki.git wiki

export SLACK_BOT_TOKEN=xoxb-...
export ANTHROPIC_API_KEY=sk-ant-...
export SLACK_CHANNEL_ID=C0BJYM67RC2
export WIKI_DIR=wiki

python scripts/archive_threads.py
python scripts/update_sidebar.py
```

## How pages are structured

Each archived thread becomes one Markdown page. `archive_threads.py` writes two
HTML-comment metadata lines that the sidebar generator reads:

```markdown
<!-- thread_ts: 1699999999.000100 -->
<!-- tags: RNA-seq, Alignment -->
# How do I handle multi-mapping reads in STAR?

...summary and resolution...
```

- `thread_ts` makes archiving **idempotent** — a thread that already has a page
  is skipped on re-runs.
- `tags` drive the sidebar grouping; the first tag is the primary group.
