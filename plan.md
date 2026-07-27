# Plan: turn a Slack channel into a living GitHub Wiki (free, low-overhead)

## 1. Goal

Let the lab's Q&A in a Slack channel accumulate into a browsable, durable
knowledge base on the `dbauerlab/knowledge-base` GitHub Wiki — with as little
manual effort and ongoing maintenance as possible, using **only free tooling**.

## 2. Confirmed facts (from clarifications — not assumptions)

| Fact | Value | Consequence |
| --- | --- | --- |
| Budget | £0 — nothing paid | Rules out paid hosting and paid API usage. |
| Repo visibility | **Public** (`dbauerlab/knowledge-base`) | GitHub Actions minutes are **free and unlimited** on this repo. Wiki is world-readable. |
| Wiki enabled | Yes | Backing repo `…/knowledge-base.wiki.git` is usable. |
| Default branch | `main` | Scheduled/dispatch workflows fire from here. |
| Can install a Slack app | **Yes** | We can create a bot token with the scopes a poller needs. |
| Always-on host | **No** | A persistent listener (Socket Mode / HTTP Events) is **not viable** — nothing to run it on for free. |
| @Claude in Slack | **Works today, free** | The summariser already exists inside Slack; we never call the Anthropic API ourselves. |
| Curation gate | **📌 on Claude's reply** | Curated, near-zero effort. See §6. |
| Poll interval | **Hourly** | `cron: "0 * * * *"`. Latency ≤ 1 h, well within GitHub's floor. |
| In-thread confirmations | **Yes** | Poller posts ✅ back to the thread → needs `chat:write`. |
| Target channel | **`C0BJYM67RC2`, public** | Public org channel → `channels:history` scope. |
| Sensitivity | **None** | Public wiki is acceptable. |

## 3. Key architectural finding

Real-time Slack event handling requires a process that is always listening —
either an HTTPS endpoint (Events API) or an outbound WebSocket (Socket Mode).
**Both need an always-on host, which we don't have and can't pay for.**

The free, hostless substitute is to **let GitHub Actions do the work on a
schedule**: a cron-triggered workflow wakes up, asks Slack "what's new that a
human marked for archiving?", and writes those to the wiki. GitHub hosts and
runs it for free; there is nothing for us to keep alive.

This is a deliberate pivot away from the Socket Mode + Docker listener in the
open PR (#2) and the HTTP-listener/`repository_dispatch` design on `main` — both
assumed a host. See §7 for what that means for the existing code.

## 4. Recommended architecture — Option A: scheduled GitHub Actions poll

```
 human tags @Claude in a thread ─► Claude replies with markdown (in Slack)
        │
        ▼
 a human marks the reply for archiving (curation gate — see §6)
        │
        ▼ (every ~15 min)
 GitHub Actions cron  ──►  scripts/poll_slack.py
        │     • reads recent channel history + thread replies (bot token)
        │     • finds marked, not-yet-archived Claude messages
        │     • for each: write slugified .md  (scripts/write_wiki_page.py)
        │     • regenerate _Sidebar.md          (scripts/update_sidebar.py)
        │     • commit & push the wiki          (WIKI_PAT)
        │     • (optional) post a ✅ back to the thread
        ▼
 GitHub Wiki updated
```

**Why it fits:** completely automated, £0, no host, no external dependency
beyond GitHub + Slack. Matches the stated preference ("completely automated")
without incurring cost or overhead.

**Trade-offs (acceptable for a wiki, but real):**
- **Latency:** up to the poll interval (proposal: 15 min). GitHub's cron floor
  is ~5 min and runs can be delayed under load — not instant.
- **Scanning cost:** reactions on *thread replies* aren't returned by
  `conversations.history`; the poller must open recent threads with
  `conversations.replies`. Fine for one channel; see §9.
- **Inactivity pause:** GitHub disables scheduled workflows after 60 days with
  no repo commits. A monthly commit (or the wiki pushes themselves) avoids this.

## 5. Alternative — Option B: event-driven via Slack Workflow Builder

If near-instant archiving matters, Slack **Workflow Builder** can trigger on an
emoji reaction and send an outbound HTTP request. Point that request at a GitHub
`repository_dispatch`, and the existing `wiki-push.yml` (already on `main`) does
the rest.

- **Pros:** near-instant; still hostless; reuses machinery we already built.
- **Depends on (must verify, do not assume):** that your Slack plan exposes the
  Workflow Builder **webhook / "send an HTTP request"** step and an emoji
  trigger. Availability varies by Slack tier.
- **Extra work:** the Slack webhook payload can't carry the full Claude markdown
  cleanly, so `wiki-push.yml` gains a step that fetches the thread via the bot
  token (given `channel` + `thread_ts` from the payload) before writing.

**Decision: not pursuing Option B.** Scheduled poll only. Hourly latency is
acceptable; Option B stays documented here as a possible future upgrade.

## 6. Curation gate — DECIDED

**A human reacts 📌 to the specific Claude reply they want kept.** The poller
archives the **exact message that was pinned** (not "the latest Claude message
in the thread") — unambiguous and simplest. No junk pages: nothing is archived
without an explicit human pin.

## 7. Impact on existing code

Current state: `main` carries an HTTP-listener design (`slack_app/app.py` +
`wiki-push.yml` on `repository_dispatch`); PR #2 (`socket-mode-docker`) would
switch that to a Socket Mode container. Both assume a host we don't have.

| Item | Action under Option A |
| --- | --- |
| PR #2 (Socket Mode + Docker) | **Close unmerged** — not needed (no host). |
| `slack_app/app.py`, `Dockerfile`, `compose.yaml`, `.env.example` | **Remove** — no listener, no container. |
| `.github/workflows/wiki-push.yml` (`repository_dispatch`) | **Remove** for Option A. *Keep* only if we later do Option B. |
| `scripts/write_wiki_page.py` | **Keep** — reused by the poller (slug + write-if-absent). |
| `scripts/update_sidebar.py` | **Keep** — unchanged. |
| `requirements.txt` | Slim to `slack-sdk` (drop `slack-bolt`, `websocket-client`; `requests` optional). |
| `docs/slack-to-wiki.md` | Rewrite for the poll model. |

New to add:
- `scripts/poll_slack.py` — the poller (history + replies scan, dedupe, write).
- `.github/workflows/slack-poll.yml` — `schedule` (cron) + `workflow_dispatch`;
  checks out repo + wiki, runs poller, updates sidebar, commits & pushes.

## 8. Secrets & Slack app scopes

Only **two** secrets, both already discussed — no `ANTHROPIC_API_KEY`, no
Slack app-level/signing token (no listener):

| Secret (GitHub Actions) | Purpose |
| --- | --- |
| `SLACK_BOT_TOKEN` | Read channel history/replies & reactions; optionally post the ✅ confirmation. |
| `WIKI_PAT` | Push to `…/knowledge-base.wiki.git` (wiki is a separate repo; `GITHUB_TOKEN` can't reach it). |

Slack **bot** scopes (public channel + confirmations both confirmed):
`channels:history`, `reactions:read`, `users:read`, `chat:write`. Install the
app and invite it to `C0BJYM67RC2`.

## 9. Idempotency & state

- **No external state store.** A page's existence in the wiki *is* the record —
  `write_wiki_page.py` already refuses to overwrite. Re-runs are safe.
- Each run scans a **lookback window** (proposal: 7 days) of channel history and
  the replies of threads active in that window; anything already archived is
  skipped by filename.
- **Consequence to confirm:** pinning a message older than the lookback window
  won't be picked up. A larger window costs more API calls per run. 7 days is a
  reasonable default; adjust after seeing real usage.

## 10. Milestones

1. **Decisions locked** — curation gate (§6), poll interval, target channel ID,
   whether to post ✅ confirmations. *(Blocks build.)*
2. **Repo cleanup** — close PR #2; remove listener/Docker/dispatch artifacts;
   slim `requirements.txt`.
3. **Poller** — `scripts/poll_slack.py`: history+replies scan → find pinned
   Claude messages → `write_wiki_page.py`. Local dry-run against a real token.
4. **Workflow** — `.github/workflows/slack-poll.yml` (cron + manual), wiki
   checkout, sidebar regen, commit/push, optional Slack confirmation.
5. **Secrets & Slack app** — create/scope/install the app; add the two secrets;
   invite the bot to the channel.
6. **End-to-end test** — pin a Claude reply, run the workflow manually, confirm
   the page + sidebar + (optional) thread reply. Then enable the schedule.
7. **Docs** — rewrite `docs/slack-to-wiki.md`; keep the README pointer.
8. **(Optional) Option B** — only if instant archiving is wanted and Workflow
   Builder webhooks are confirmed available.

## 11. Risks & limitations

- **Latency** is inherent to polling (≤ interval). Acceptable for a wiki; flag
  if not.
- **Public wiki:** anything archived is world-readable. Confirm nothing
  sensitive (unpublished data, credentials) is expected to flow through the
  channel.
- **Slack rate limits:** `conversations.*` are Tier-3 (~50 req/min). One channel
  with a 7-day window is well within limits; a very busy channel may need a
  shorter window or pagination care.
- **Author detection:** identifying "a Claude message" relies on the bot's
  name/ID; if pinning the exact reacted message (recommended §6), this matters
  less.
- **Formatting drift:** Slack `mrkdwn` ≠ GitHub Markdown (e.g. `*bold*` vs
  `**bold**`, `<url|text>` links). Claude's output is close but may need a light
  normalisation pass — flag as a small follow-up if pages look off.

## 12. Decisions (locked)

| # | Decision | Value |
| --- | --- | --- |
| 1 | Curation gate | 📌 reaction on Claude's reply; archive the pinned message |
| 2 | Emoji | 📌 (`:pushpin:`) |
| 3 | Poll interval | Hourly — `cron: "0 * * * *"` + manual `workflow_dispatch` |
| 4 | Target channel | `C0BJYM67RC2` (public org channel → `channels:history`) |
| 5 | In-thread ✅ confirmations | Yes (`chat:write`) |
| 6 | Lookback window | 7 days (default; tune after real usage) |
| 7 | Option B (instant webhook) | Not pursued — scheduled poll only |

**Remaining input needed from you (not blockers I can resolve myself):** add the
two GitHub Actions secrets (`SLACK_BOT_TOKEN`, `WIKI_PAT`), and create + install
the Slack app with the §8 scopes and invite it to the channel. Everything else
in §10 I can build.
