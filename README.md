# Bauer Lab Knowledge Base

Answers to questions asked in the lab Slack, written up as a searchable website:
**https://dbauerlab.github.io/knowledge-base/**

## How it works

1. A resolved Slack thread is posted to this repository as an issue labelled `kb-inbox`.
2. Once a week a scheduled Claude task runs [`/kb-ingest`](.claude/commands/kb-ingest.md).
   It writes each issue up as a Markdown entry under `docs/<subject>/` and opens a pull
   request titled `KB ingest YYYY-MM-DD`.
3. Someone reviews and merges the pull request. Merging rebuilds the site and closes
   the source issues.

## Labels

| Label | Meaning |
|-------|---------|
| `kb-inbox` | Came from Slack; waiting to be (or already) written up |
| `kb-drafted` | Included in an ingest pull request |
| `kb-needs-info` | Not enough in the issue to write an entry. Add the missing detail and remove this label to have it picked up again |

## Adding or fixing an entry by hand

Entries are plain Markdown. Edit a file under `docs/` (or use the edit button on any
page of the site) and open a pull request. To add a new entry, copy
[`docs/nextflow/nxf-home-when-running-pretosca.md`](docs/nextflow/nxf-home-when-running-pretosca.md)
as a template. The sidebar is built from the folders, so there is no navigation file
to update.

## Previewing locally

```bash
pip install -r requirements.txt
zensical serve
```

The site is built with [Zensical](https://zensical.org) (the successor to Material for
MkDocs; it reads `mkdocs.yml`) and deployed to GitHub Pages by
[`.github/workflows/deploy.yml`](.github/workflows/deploy.yml).

The site is public. Entries must not contain people's names, usernames or credentials.
