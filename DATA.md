# Private Data

email-monitor keeps every piece of real mail state in a PRIVATE companion Git repository and none
in this public tool. [layout.json](layout.json) is the home of the companion layout: one tree with
a description on every node, rendered in the companion's README. Code names a node's address and
the tree decides the path. This page covers what you do with that companion. Its configuration files and every setting are described in [CONFIG.md](CONFIG.md).

## Initialize

Create the companion repository with a private remote before the first real run, point
`EMAIL_MONITOR_CONFIG` at it and run `config_cli.py init`, which writes the marker, the schema stamp
and a `.gitignore` that keeps `secrets/` out of Git. Runtime
storage then follows the layout: one state file per mailbox under `data/mailboxes/`, the summary
and catch-up journals beside it, and, when schedule-reminder is installed, the pool at
`data/pool.db`. The log and the writer lock live in the machine-local root
(`%LOCALAPPDATA%/skill-local/email-monitor-<id8>/`) and are never versioned. If a shared
schedule-reminder database already exists, point settings `/storage/db` at it instead of creating a
second one.

## When It Is Missing

Reads degrade and writes fail. With no companion found, or one whose schema stamp is older than
the release, the heartbeat prints a structured configuration failure, writes nothing and exits 75. Missing topic files mean topic labeling
is off, and a missing sweep memory starts empty. Every companion destination, including CLI outputs,
must sit inside a Git worktree outside this source tree; anything else is refused before credentials
or mail are touched. There is no fallback into the public repository. Repository visibility is not
checked at run time, so keeping the remote private is your job.

## Keep

- Pending, uncertain and failed actions in `data/mailboxes/`, `data/summary.json` and
  `data/catchup.json`, with the identities that stop a replay. A newer cursor or a clean exit does
  not prove an action was delivered.
- `config/` (settings, rules, sender map, taxonomy, templates and hooks) and `.skill-config.json`.
- `data/sender-memory.json` while topic labeling is on. Deleting an entry makes the sweep judge
  that sender again; deleting the file repeats every judgment.
- `data/quality-reviews/` while a correction depends on them.

The machine-local log can be rotated once no diagnosis depends on it; the mailbox state, not the
log, is the record. `notes/` holds whatever the owner keeps for themselves; the skill never reads it.

## Move or Restore

Stop the heartbeat first: one writer at a time holds the writer lock. Move or clone the whole
companion repository, point `EMAIL_MONITOR_CONFIG` at the new place and run the doctor. Companion
paths come from the layout and follow it, and the machine-local root follows the companion's path; `runtime.python` and credential references are
per machine and need checking. When restoring, put the state back before enabling any writer, then
let the heartbeat reconcile uncertain actions instead of clearing them.

## Storage Changes

A release that reshapes stored data ships its migration in the same release and says so in the
[CHANGELOG](CHANGELOG.md); an incompatible change is a major release.

## Layout

<!-- generated:layout -->
Generated from `layout.json`. Code asks for an address; the tree decides the path.

- `config/`: owner-written settings, never written by the skill
  - `settings.json` `settings`: Mailboxes, classifier, archive, summary, topic labeling, drafting and runtime choices; overrides only, a field left out takes its default (validated by `config.schema.json` document `settings`).
  - `rules.json` `rules`: Deterministic classification rules: VIP and permanent-noise globs, per-sender priorities, alert levels and thresholds (validated by `config.schema.json` document `rules`).
  - `sender-map.json` `sender-map`: Source labels settled by sender address, domain or list identity before any model call; always wins over learned verdicts (validated by `config.schema.json` document `sender_map`).
  - `taxonomy.md` `taxonomy`: Prose definition of every topic label, the topic judge's only standard; topic labeling stays off while it is absent (asset `taxonomy`).
  - `templates/` `templates`: Reply skeletons, one per drafting profile, with {name} and {body} slots and the draft signature.
    - `business.txt` `template-business`: Business correspondence (asset `template_business`).
    - `dealer.txt` `template-dealer`: Sales and negotiation threads (asset `template_dealer`).
    - `personal.txt` `template-personal`: Personal mail (asset `template_personal`).
    - `support.txt` `template-support`: Customer service and vendor tickets (asset `template_support`).
  - `hooks/` `hooks`: Owner-supplied programs the skill or its tasks run; each finds the companion from its own location.
    - `resolve-cred.ps1` `credential-resolver`: Turns an account's credential_ref into its app password on stdout; the tick and the catch-up use it when no --resolve-cred is given (asset `credential_resolver`).
    - `classification-review.ps1` `review-launcher`: Entry of the daily classification review task: runs the review script over the tick log, writes the review report and notifies only on a verdict that needs action (asset `review_launcher`).
    - `classification-review.py` `review-script`: Reads the tick log and prints the topic labeling verdict; its exit code is the verdict (asset `review_script`).
- `data/`: everything else the skill keeps
  - `mailboxes/{account}.json` `mailboxes`: Watch state of one mailbox: UIDVALIDITY cursors, the seen set, the action ledger with intents and receipts, topic retries and held backlog.
  - `summary.json` `summary`: Daily summary runs with their steps and receipts, so a summary is never sent twice.
  - `catchup.json` `catchup`: Catch-up journal: backlog alert intents recorded before delivery and the marks applied after it.
  - `sender-memory.json` `sender-memory`: Per account, the sweep's remembered verdict for each sender and the message ids already judged; deleting an entry makes the sweep judge that sender again.
  - `quality-reviews/{review}.json` `quality-reviews`: Findings of each topic labeling quality review, named by date and scope; written with em_quality_review.py --json (protected).
  - `classification-review.txt` `review-report`: Latest classification review verdict, rewritten by the review hook on every run, clean ones included (written by the importer).
  - `filters.xml` `filter-export`: Gmail filter export compiled from the sender map, for import in Gmail by hand (rebuild: `python skills/email-monitor/scripts/em_filters.py --sender-map <companion>/config/sender-map.json --out <companion>/data/filters.xml`).
  - `pool.db` `pool`: Task pool kept inside this companion, only for an install whose settings /storage/db names data/pool.db; written by the reminder CLI, never opened directly (written by the importer).
- local, `%LOCALAPPDATA%/skill-local/email-monitor-<id8>/`: losable caches, logs and scratch
  - `email-monitor.log` `log`: Tick log, appended by every run; the review hook reads it. Losable: the mailbox state, not the log, is the record.
  - `writer.lock` `writer-lock`: Single-writer lock for the mailbox, summary and catch-up state; the operating system releases it when its holder exits.

Skeleton: `.companion`, `.skill-config.json`, `README.md`, `.gitignore`, `automation/tasks.local.json`, `notes/` (the owner's, never read by the skill).
<!-- /generated:layout -->
