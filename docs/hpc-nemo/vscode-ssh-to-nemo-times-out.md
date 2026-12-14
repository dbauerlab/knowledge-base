---
title: Why does ssh into NEMO time out in VSCode?
tags: [nemo, vscode, ssh]
source_issue: 6
date: 2026-12-04
---

# Why does ssh into NEMO time out in VSCode?

## Short answer

Raise the `remote.SSH.connectTimeout` setting in VSCode (the value is in seconds).
Setting it to 5 minutes worked for a lab member. A cluster-side problem with NEMO
was also under way at the time, so check whether NEMO is having issues or is in
maintenance.

## Details

Connecting to NEMO with VSCode Remote-SSH failed. VSCode only showed that the
connection timed out.

Add this to your VSCode `settings.json`:

```json
"remote.SSH.connectTimeout": 300
```

The value is in seconds, so `300` is 5 minutes.

At the same time there was a cluster-side problem with NEMO, with maintenance going
on. Issues from the day before had carried over despite their announced fixes. If the
timeout continues after you raise the setting, ask in the lab's HPC Slack channel,
because other people may see the same problem.

## Open points

- It is not clear whether the larger timeout fixed the problem itself or only waited
  out the cluster-side problem.

## Source

[Issue #6](https://github.com/dbauerlab/knowledge-base/issues/6) · [Slack thread](https://crick.slack.com/archives/C0BJYM67RC2/p1786006755258449?thread_ts=1786006755.258449&cid=C0BJYM67RC2)
