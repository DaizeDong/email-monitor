# email-monitor, Design Philosophy

email-monitor optimizes for unattended inbox triage you can leave running: it must never act in
your name, never lose or repeat an action, and never become a second home for mail, tasks or
notifications. It gives up latency, coverage of old mail and some convenience to keep those
properties. The operative rules are the Hard Rules in
[SKILL.md](skills/email-monitor/SKILL.md); this file holds their reasons and the alternatives
they reject.

## P1, Own the Seam, Delegate the Engines

The Gmail label adapter (`gmail-imap-label.py`, shipped beside the tick), the optional
schedule-reminder pool and the Discord relay already own mail mutation, task storage and delivery.
email-monitor adds only incremental watch, classification, labeling and draft orchestration. The
pool is reached through `reminder.py` as a subprocess, never by reading its database, and without
schedule-reminder the skill keeps watching, classifying and alerting while pool tracking and the
daily summary are skipped.

Rejected: a built-in task store, scheduler or notifier. Each would be a second source of truth
that drifts from the one the user already trusts.

## P2, A Reply Is Never Sent Automatically

A classification error must not send mail in the user's name. Drafting is reversible; sending is
not. Replies end as Gmail drafts for the user to review and send by hand, the SMTP send path is
never imported into the loop, and the draft linter rejects a draft that carries a send marker.

Rejected: auto-replies for "obvious" mail. The cost of one wrong send outweighs every saved click.

## P3, Private Storage Apart, Model Routing Explicit

Real mail state, rules and templates live in a PRIVATE companion repository; the public tool holds
none and has no in-repo fallback. A local process does not mean local model calls: default agent
classification puts sender, subject and body text into prompts that installed `llmcall` may route
to external providers. So the choice is made before mail is read, and `runtime.local_only=true`
accepts only heuristic classification with topic models off, refusing modes it cannot prove local.
Discord receives a redacted gist, and app passwords stay in a credential vault behind each account's
`credential_ref`, out of git, argv and logs.

Rejected: a "local" label on a pipeline whose model route nobody checked.

## P4, Omit Rather Than Mislabel

A missing label costs the user nothing; a wrong one teaches them to distrust every label. Topic
labeling is opt-in and add-only: it never removes a label or touches `\Inbox`, every label needs a
verbatim evidence span from From or Subject, and anything outside an account's allowed set is
dropped. The sweep judges a sender once and remembers the verdict, but the hand-written sender map
always wins over what it learned.

Rejected: keyword or full-text labeling, which is cheap and confidently wrong on mixed senders.

## P5, Never Lose or Repeat an Action

Reading a message and finishing what it calls for are separate checkpoints. An action completes
only on a matching receipt; an uncertain one waits for reconciliation instead of being resent, and
one writer at a time holds the state directory. See
[delivery state](skills/email-monitor/reference/delivery-state.md) for keys and recovery.

Rejected: retry-on-doubt, which turns one lost receipt into duplicate alerts, labels or tasks.

## P6, Stability Over Latency

A bare IMAP IDLE daemon can stall on a dead socket without reporting anything. email-monitor runs a
short heartbeat instead: each tick reconciles UID and UIDVALIDITY state, saves progress in small
chunks and stops starting work before its time budget ends, so it resumes cleanly after sleep or
shutdown. New mail waits up to one tick. IDLE is not implemented; if it comes, it is an accelerant
behind the heartbeat, never a replacement (see [ROADMAP.md](ROADMAP.md)).

Rejected: a resident IDLE connection as the only watch.

## P7, Programs Judge, Models Do Not Grade Themselves

Draft compliance, deduplication, deadline time zones and watermark math are decided by
deterministic code. These checks say nothing about live classification quality or delivery
readiness; those are confirmed on a controlled mailbox before the task is registered.

Rejected: asking the model that classified a message whether it classified it well.
