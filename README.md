# email-monitor

Incremental inbox triage with reviewable drafts and durable action tracking.

[![Claude Code Skill](https://img.shields.io/badge/Claude%20Code-Skill-orange?style=flat)](https://docs.anthropic.com/en/docs/claude-code)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Languages](https://img.shields.io/badge/Languages-EN%20%2F%20CN-blue?style=flat)](README_CN.md)
[![Roadmap](https://img.shields.io/badge/Roadmap-v0.2.0-purple?style=flat)](ROADMAP.md)
[![Built with skill-smith](https://img.shields.io/badge/Built%20with-skill--smith-blueviolet?style=flat)](https://github.com/DaizeDong/skill-smith)

[English](README.md) | [中文版](README_CN.md)

---

## ⭐ Design Philosophy

email-monitor coordinates incremental Gmail triage, classification, archive actions and
reviewable replies using the Gmail IMAP toolchain and Discord relay. The optional schedule-reminder
base provides task tracking and daily summaries. Reusing these services avoids duplicate stores,
schedulers and notifiers; each enabled feature depends on its corresponding service.
**Replies remain drafts for your review and manual sending.** Default agent classification includes
mail content, including the body, in prompts sent through the installed `llmcall` routing policy.
That policy may use external providers. Discord alerts contain a redacted one-line gist.

For enforced local-only model processing, set `runtime.local_only=true`,
`classifier.mode="heuristic"`, and `topic_labeling.enabled=false` in the private registry.
The runtime rejects agent classification and topic models when their locality cannot be verified.
Mail access and explicitly configured notifications still use their respective services.

Importance, topic labels and archive actions are evaluated separately so adding a label cannot
hide a message. Local heuristics avoid external model processing and give up model classification.

📜 **[Read the full design philosophy -> PHILOSOPHY.md](PHILOSOPHY.md)**

---

<a id="what-it-is-and-isnt"></a>
## Scope

The inbox loop reads new mail with a UID cursor, classifies importance through the selected agent
or heuristic route, alerts important mail and archives noise according to configuration. The
calling session can draft replies using the configured signature and language. Use
`skills/email-monitor/scripts/gmail-imap-label.py` directly for bulk inbox cleanup.

## Mail processing flow

After configuration and storage preflight passes, the heartbeat plans the configured mail actions.
Several branches can apply to one message: alerts default to URGENT/ACTION, pool tracking covers
URGENT/ACTION/FYI when schedule-reminder is available, and topic labels use an independent evidence
gate. The dotted branch runs in the calling session when a reply is requested.
If schedule-reminder is not installed, monitoring continues without pool tracking.

<p align="center">
  <a href="docs/diagrams/workflow-en.png"><img src="docs/diagrams/workflow-en.png" width="760" alt="Email workflow: read and classify mail, save private intents, apply enabled actions, and confirm or reconcile; the caller drafts replies for manual sending."></a>
</p>

Editable [DOT source](docs/diagrams/workflow-en.dot) and [rendering helper](docs/diagrams/render.py).

Observation and action completion have separate checkpoints. Uncertain actions wait for
reconciliation; a retry reuses the same key only after evidence that the action was not applied.
See [delivery and recovery](skills/email-monitor/reference/delivery-state.md) for the receipt
requirements and current limits, and [drafting](skills/email-monitor/reference/drafting.md) for
the review workflow. The heartbeat does not create or send replies. Optional daily summaries
use a separate workflow.

## Install

```
/plugin install github:DaizeDong/email-monitor
```

Or clone manually:

```bash
git clone https://github.com/DaizeDong/email-monitor.git ~/.claude/plugins/email-monitor
```

Use Python 3.11 or later. Install dependencies in the interpreter selected for the heartbeat:

```bash
python -m pip install -e "$(git config --get fleet.guards)"
python -m pip install -r requirements.txt
```

The declared llmcall Git source requires authorized repository access through your host's existing
credential or SSH setup. An anonymous checkout can return "Repository not found". The package named
`llmcall` on PyPI is a different project; do not substitute it for this dependency.

If your host supplies an approved llmcall wheel, use this alternate path instead of the requirements
command above. Replace the example wheel path with the actual file supplied by your host:

```bash
python -m pip install -e "$(git config --get fleet.guards)"
python -m pip install --no-index "/path/to/llmcall-0.2.0-py3-none-any.whl"
python -m pip install "tzdata; sys_platform == 'win32'"
python -c "from llmcall import Result, active_chain, call; print('llmcall API imports successfully')"
```

The requirements command still fetches its declared Git source even after a wheel is installed.
The configuration doctor checks the selected interpreter. Routing, credentials, timeouts and
fallback remain owned by the installed host package; installing Email Monitor does not configure them.

You also need a private companion config repo (`email-monitor-config`) holding account topology, rules,
templates, versioned runtime DATA and vault references (credentials kept separate). See
[summary and deployment](skills/email-monitor/reference/summary-and-deploy.md).

## Quick start

Review the model-routing choice above and configure a PRIVATE companion before processing mail.
A dry tick plans actions without applying them; it still reads and classifies messages according to
your configured routing policy. Test with a controlled mailbox before registering unattended work.

```bash
# one dry tick (no alert / no archive), shows what it would do
python skills/email-monitor/scripts/em_tick.py --config <path>/registry.json --dry
```

The scheduled tasks ship with the skill: [automation/tasks.json](automation/tasks.json) declares the
5-minute `EmailMonitorTick` heartbeat and the opt-in `EmailClassificationReview`. A task registration
tool that reads this manifest installs them (on the author's machines, background-task-core's
`install-skill`); per-machine choices such as enabled state, another time or a console category go
in the companion's `automation/tasks.local.json`. Paths in the manifest are `${SKILL_ROOT}` and
`${COMPANION_ROOT}` (`%EMAIL_MONITOR_CONFIG%`), so set that variable before installing.

## Config

`email-monitor` is **config-bearing**, it reads per-user/per-machine state (account topology,
classification rules, draft templates, vault credential references) from a **separate, private**
companion config repo (`email-monitor-config`). Full contract: **[CONFIG.md](CONFIG.md)**.

- **Discovery:** explicit `--config <registry.json>` wins, followed by the fleet-guards resolver
  candidates: an existing `EMAIL_MONITOR_DATA_DIR`, then `EMAIL_MONITOR_CONFIG`, then the sibling
  `email-monitor-config` (no home-directory location). A final `data` component selects its
  parent as the companion root. A candidate that does not exist is skipped. The selected
  root supplies `registry.json`. Failure produces structured output and a nonzero exit without
  sending an alert. See [CONFIG.md](CONFIG.md) for eligibility requirements.
- **First time:** create or clone a PRIVATE Git companion and point `EMAIL_MONITOR_CONFIG`
  at it before initializing. Runtime DATA remains versioned there. Writes resolve to that companion
  and refuse paths inside the public source tree or Git metadata; repository visibility is not
  checked at runtime, and commit-time gates enforce the data boundary.
  ```bash
  export EMAIL_MONITOR_CONFIG=<private-companion>
  python scripts/init_config.py    # stamp a conformant skeleton (deterministic)
  # edit registry.json (cred_path = cv://<record>/app_password), fill _personal_layer.json
  python scripts/verify_config.py   # doctor: PASS/FAIL, names what is missing
  ```
- **Switch configurations:** select another PRIVATE companion with `EMAIL_MONITOR_CONFIG`,
  for example `~/configs/work` or `~/configs/personal`, then run its configuration doctor.
  `cred_path` is a vault reference; validate the selected interpreter, credentials and helper paths separately.
- **Secrets:** Mode B, `secrets/*` is gitignored and never enters git; real app passwords stay outside
  both repos in a credential vault and the registry keeps only the `cred_path` reference
  (`cv://<record>/app_password`) the companion's resolver opens.

## Topic labeling (opt-in, add-only)

email-monitor can additionally attach topic labels to new mail -- what a message is about, not just
how important it is. This is a separate, off-by-default capability: `topic_labeling.enabled` in
`registry.json` (default `false`), documented in **[CONFIG.md](CONFIG.md)**. Every label decision
must quote a verbatim span from the sender or subject as evidence; a proposed label whose evidence
does not check out is dropped rather than guessed, and a message with no clear evidence gets no
label at all. Labels are added to the message; the write path can never remove it from the inbox --
adding a label and hiding a message are different decisions. The label taxonomy itself (what labels
exist, which senders map to which label) is DATA, not code: it lives only in the private companion
config, never in this public repo.

## How to invoke

"monitor my email", "triage my inbox", "draft a reply to this", "what important mail came in",
"daily email summary". The heartbeat runs unattended once registered.

## Example output

Alerts use a redacted gist, and drafts use the
signature and language selected in the private configuration. Review drafts before sending.

## Limitations

The skill does not guarantee live classification quality, successful delivery, or unattended scheduler readiness.

Default importance classification runs through llmcall; the heuristic's `needs_l2` flag does not
trigger a separate heartbeat model call. Reply prose is produced by the calling session, whose
transport requires its own routing review. Gmail-only IMAP. State/status-change monitoring (read,
relabel, delete) remains roadmap v0.4.

## Acknowledgements and Citation

Built with [skill-smith](https://github.com/DaizeDong/skill-smith) v0.2.0. The scaffold and conformance checks come from skill-smith (MIT); email-monitor keeps its own [LICENSE](LICENSE). To cite email-monitor, use [CITATION.cff](CITATION.cff) ("Cite this repository" on GitHub).

## Languages

English (`README.md`, authoritative) · 中文 (`README_CN.md`)

## Roadmap · Contributing · License

See [ROADMAP.md](ROADMAP.md) · [CONTRIBUTING.md](CONTRIBUTING.md) · [LICENSE](LICENSE) (MIT).
