---
name: email-monitor
description: "Auto-monitor Gmail: classify new mail by importance, alert important ones, label mail by topic, draft concise replies, track tasks, daily summary."
---

# email-monitor, a thin orchestration skill for your inbox

email-monitor adds incremental watch, classification, draft orchestration and archive/summary
hooks to the Gmail IMAP toolchain and Discord relay. The optional schedule-reminder base supplies
the shared task pool. It owns only the seam: mail access, the pool and notifications stay with
the services that already own them, so there is no second task store, scheduler or notifier.
Replies require user review and manual sending.

## When to Use and When to Stop

- **Use** for: monitoring Gmail inboxes, triaging new mail by importance, alerting on important ones,
  archiving noise, drafting concise replies for review, tracking the resulting tasks, daily digests.
- **Stop / route elsewhere**: bulk relabeling or one-off inbox cleanup -> the raw `scripts/gmail-imap-label.py`
  tool directly. Generic reminders unrelated to mail -> `schedule-reminder`. Sending mail -> the user,
  in Gmail, by hand (this skill only drafts).

## Hard Rules (Never Violate)

Each rule's reason and the alternative it rejects are in [PHILOSOPHY.md](../../PHILOSOPHY.md);
change a rule and its principle together.

1. **Never auto-send.** Replies land as Gmail drafts (`create_draft`) only; the user clicks Send.
   A classification error must never send mail in the user's name: drafting is reversible, sending
   is not. The SMTP send path is never imported into this loop.
2. **The pool is the schedule-reminder base.** Only `reminder.py <verb>` via subprocess with JSON responses; never
   read its `.db`, build SQL, or import internals. ext keys are namespaced `x_email_monitor_*`.
3. **Incremental correctness = UID + UIDVALIDITY.** Never sequence numbers, never `SEARCH SINCE`.
   Read-only `BODY.PEEK[]` (no `\Seen`), INBOX by default; durable keys bind account, mailbox,
   UIDVALIDITY and RFC Message-ID. Observation and action completion are separate checkpoints.
4. **Choose model routing before reading mail.** Default agent classification sends sender, subject
   and up to 12,000 body characters through installed llmcall; its current policy may use external
   providers. Model routing, timeout and fallback are configured in llmcall; obsolete local
   overrides are rejected (see [CONFIG.md](../../CONFIG.md)). `runtime.local_only=true` requires `classifier.mode="heuristic"` and topic models off;
   agent/topic modes fail because llmcall supplies no enforceable local-transport proof. This model
   constraint does not disable IMAP or configured notifications. Discord gets a redacted gist.
   The public repo stores no runtime DATA; keep it versioned in a PRIVATE companion.
   App passwords live in a credential vault outside the repos (each account's `credential_ref`, resolved by the companion's credential-resolver hook), never on argv / in logs / in git.
5. **Drafts are a compliance object.** Signature, language and style come from settings `/draft` in the private companion.
   Use `em_draft_lint.py [--config-dir <companion>]`; Chinese and Unicode are allowed by zh/any,
   en retains ASCII constraints, and no-auto-send checks always apply.
6. **Heartbeat, not a bare IDLE daemon.** One short OS task per tick (`EmailMonitorTick`); IDLE is an
   optional accelerant only, always backed by the reconciliation heartbeat, because a bare IDLE
   socket can stall silently and miss mail.
7. **Programs judge, models do not self-grade.** Draft compliance, deduplication, deadline time
   zones and watermark math are checked by deterministic code. Those checks do not measure live
   classification quality or delivery readiness.

## Workflow (Load Only the Reference for the Current Step)

Before creating a reminder, compare its obligation with existing records across sources.
The pool adapter preserves account-scoped message identity and returns an existing result on
replay. Cross-thread merges require a reviewed rule with account, sender, exact subject,
nonempty entity/period tokens and an expiry. Keep those rules in the PRIVATE pool. Consolidation
aliases route later mail to the retained obligation; completed obligations remain completed.

| # | Step | Load | Code |
|---|------|------|------|
| 1 | Incremental watch + classify each new mail | `reference/monitor-and-classify.md` | `em_watch.py`, `em_agent_classify.py`, `em_classify.py` |
| 2 | Alert important (archiving noise is opt-in, off by default) | `reference/monitor-and-classify.md` | `em_alert.py`, `gmail-imap-label.py` |
| 3 | Track the affair in the pool (+ a *dated* reminder if the mail names a date) | `reference/memory-pool.md` | `em_pool.py`, `em_dates.py`, `em_duenorm.py` |
| 4 | Draft a reply (review-only) | `reference/drafting.md` | `em_draft_lint.py`, Gmail `create_draft` |
| 5 | Topic-label each new mail (add-only, opt-in) | `reference/topic-labeling.md` | `em_topic.py`, `gmail-imap-label.py` |
| 6 | Daily summary + deploy the heartbeat | `reference/summary-and-deploy.md` | `em_summary.py`, `em_tick.py` |

A full unattended cycle is `em_tick.py --config-dir <companion>` (the OS task runs exactly this).
Manual one-shot: `--dry` reads mail and classifies through the selected route, then prints a plan
without persistent writes or delivery. Preflight failures print JSON and exit nonzero without alerts.
Delivery is complete only after a matching receipt. Uncertain actions require reconciliation;
see `reference/delivery-state.md` for keys, retry behavior and live-readiness limits.

Pool integration is optional. When `em_pool.available()` finds schedule-reminder, the heartbeat
tracks actionable/FYI mail and uses extracted dates for reminders. `em_dates.py` preserves the time
in absolute dates; `em_duenorm.py` resolves relative English phrases against the mail's own Date.
Without the base, watch, classification and configured mail actions continue, while pool tracking
and daily summaries are skipped. Missing schedule-reminder does not fail preflight.

## Config Lives in a Private Companion Repo

Account topology, classification rules, the VIP/kill lists, draft templates, and the controlled
project vocabulary are all externalized to a PRIVATE `email-monitor-config` Git repo, along
with versioned runtime state, pending payloads, receipts and logs (Mode B keeps credentials separate
in a vault). Relative storage paths resolve from that companion; there is no public-tool fallback.
Every setting is declared in `config.schema.json` at the repository root. Read
[CONFIG.md](../../CONFIG.md) when initializing, switching, editing, migrating or diagnosing that
configuration; `scripts/config_cli.py` (`where`, `init`, `set`, `show`, `doctor`, `migrate`) is the
owner's tool and `scripts/verify_config.py` adds the runtime probes. The companion's layout is the
tree in `layout.json`: code names a node, the tree decides the path.

Topic labeling uses the private taxonomy asset, the sender map document and each account's
`topic_labels`, all in the companion's config directory. They stay in the PRIVATE companion. The public skill supplies the evidence-gated, add-only method.

## Progressive Loading

This `SKILL.md` is the only always-loaded file. Read one `reference/<shard>.md` at a time, for the step
you are executing. Never load the whole `reference/` directory at once.
