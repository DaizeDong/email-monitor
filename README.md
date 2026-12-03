# email-monitor

<!-- generated:languages -->
**English** | [简体中文](README_CN.md)
<!-- /generated:languages -->

Incremental Gmail triage with redacted alerts, optional topic labels and review-only reply drafts.

<!-- generated:badges -->
[![Claude Code: Skill](https://img.shields.io/badge/Claude%20Code-Skill-D97757)](https://docs.claude.com/en/docs/claude-code/skills)
[![Version: v2.0.1](https://img.shields.io/badge/Version-v2.0.1-blue)](CHANGELOG.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-green)](LICENSE)
[![Config Schema: v1](https://img.shields.io/badge/Config%20Schema-v1-informational)](CONFIG.md)
[![Built with: skill-smith](https://img.shields.io/badge/Built%20with-skill--smith-blueviolet)](https://github.com/DaizeDong/skill-smith)
<!-- /generated:badges -->

## What It Is and Is Not

email-monitor is a Claude Code skill that runs a five-minute heartbeat over one or more Gmail
mailboxes. Each tick reads new mail read-only by UID, classifies importance, alerts important mail
to Discord with a redacted one-line gist, optionally archives noise and adds evidence-gated topic
labels, and, when schedule-reminder is installed, tracks the resulting tasks and a daily summary.
The calling session can draft replies in your configured signature and language.

<p align="center">
  <a href="docs/diagrams/workflow-en.png"><img src="docs/diagrams/workflow-en.png" width="760" alt="Email workflow: read and classify mail, save private intents, apply enabled actions, and confirm or reconcile; the caller drafts replies for manual sending."></a>
</p>

It is not a mail client or sender: replies stay Gmail drafts until you send them by hand. It does
not do bulk inbox cleanup (use `skills/email-monitor/scripts/gmail-imap-label.py` directly), and it
watches new mail only, not read, relabel or delete events on old mail.

Default agent classification sends sender, subject and up to 12,000 body characters through the
installed `llmcall` routing policy, which may use external providers. For local-only processing set
`runtime.local_only=true`, `classifier.mode="heuristic"` and `topic_labeling.enabled=false`.

Invoke it with phrases such as "monitor my email", "triage my inbox", "draft a reply to this" or
"daily email summary". How each step works is in [SKILL.md](skills/email-monitor/SKILL.md).

## Install

<!-- generated:install -->
```text
/plugin install github:DaizeDong/email-monitor
```
<!-- /generated:install -->

Use Python 3.11 or later, and install dependencies in the interpreter the heartbeat will use:

```bash
python -m pip install -e "$(git config --get fleet.guards)"
python -m pip install -r requirements.txt
```

The `llmcall` Git source needs authorized repository access; the PyPI package named `llmcall` is a
different project. If your host supplies an approved llmcall wheel, install it with
`python -m pip install --no-index <wheel>` plus `tzdata` on Windows instead of the requirements file.

Then create a PRIVATE companion repository for accounts, rules, templates and runtime state, point
`EMAIL_MONITOR_CONFIG` at it, and initialize it with `config_cli.py init`; [CONFIG.md](CONFIG.md)
describes every setting and the setup and upgrade steps, and [DATA.md](DATA.md) covers keeping,
moving and restoring the companion. A dry tick plans actions without applying them (it still reads
and classifies mail through your routing policy):

```bash
python skills/email-monitor/scripts/config_cli.py init --config-dir <companion>
python skills/email-monitor/scripts/em_tick.py --config-dir <companion> --dry
```

[automation/tasks.json](automation/tasks.json) declares the `EmailMonitorTick` heartbeat and the
opt-in `EmailClassificationReview`, for a task registration tool that reads the manifest.

## Limitations

- Gmail over IMAP only.
- Classification quality, alert delivery and unattended scheduling are not guaranteed; verify them on
  a controlled mailbox before registering the task.
- Reply prose comes from the calling session, whose model routing needs its own review.

## Documentation

<!-- generated:docs -->
- [CONFIG.md](CONFIG.md)
- [DATA.md](DATA.md)
- [PHILOSOPHY.md](PHILOSOPHY.md)
- [ROADMAP.md](ROADMAP.md)
<!-- /generated:docs -->

## Acknowledgements and Citation

Built with [skill-smith](https://github.com/DaizeDong/skill-smith) (MIT); email-monitor keeps its own [LICENSE](LICENSE). To cite email-monitor, use [CITATION.cff](CITATION.cff) ("Cite this repository" on GitHub).
