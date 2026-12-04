---
title: Do I need to set NXF_HOME to my own folder when running pretosca?
tags: [nextflow, pretosca, permissions]
source_issue: 4
date: 2026-12-04
---

# Do I need to set NXF_HOME to my own folder when running pretosca?

## Short answer

Yes, `NXF_HOME` should point at a folder you can write to. If it points at someone
else's folder, Nextflow prints a `Permission denied` error, then falls back to your
own `$HOME` and the pipeline still runs.

## Details

A lab member ran pretosca with `NXF_HOME` set to a Nextflow folder inside another
user's lab home directory. The run completed, but with this error:

```text
/camp/apps/eb/software/Nextflow/23.10.0/bin/nextflow: line 448: /nemo/lab/bauerd/home/users/<username>/nextflow/tmp/launcher/nextflow-all_23.10.0/cn015/classpath-1d53ef3700e8e7dc0ab4e3711d8bcad0: Permission denied
```

What happened:

- Nextflow tried to write its launcher files under `NXF_HOME` and was refused, because
  the folder belongs to another user.
- It then defaulted to the `$HOME` folder of the person running the pipeline. This was
  confirmed by checking their home folder after the run.

So the error is not fatal, but it means Nextflow's files end up in your `$HOME` rather
than where you intended. To avoid it, set `NXF_HOME` to a folder of your own before
launching:

```bash
export NXF_HOME=/nemo/lab/bauerd/home/users/<username>/nextflow
```

## Open points

- There is no agreed lab-wide guidance yet on where `NXF_HOME` should point. Options
  raised were more detailed per-user instructions or a shared location.

## Source

[Issue #4](https://github.com/dbauerlab/knowledge-base/issues/4) · [Slack thread](https://crick.slack.com/archives/C0BJYM67RC2/p1784896019402259?thread_ts=1784896019.402259&cid=C0BJYM67RC2)
