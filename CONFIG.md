# Configuration

Everything email-monitor reads from its private companion. The schema is
[config.schema.json](config.schema.json); the blocks below are generated from it, the storage
contract and the migrations, and the prose around them covers workflows and what the choices mean.

The companion is a PRIVATE Git repository. It holds three JSON documents under `config/`
(settings, rules, sender map), the owner's prose and template assets beside them, and the runtime
DATA under `data/`. Gmail app passwords never enter it: each account carries only a
`credential_ref`, which the resolver named by `--resolve-cred` turns into the password inside the
run. The documents hold only what you chose; a missing field takes the default shown below.

## First Setup

Create an empty PRIVATE repository, clone it, install `requirements.txt` in the interpreter the
heartbeat uses, then:

<!-- generated:config-setup -->
Discovery: `--config-dir`, then `EMAIL_MONITOR_CONFIG`, then `EMAIL_MONITOR_DATA_DIR` when it ends in `data`, then a proven sibling `email-monitor-config`.

```bash
python skills/email-monitor/scripts/config_cli.py init --config-dir <private-clone>
python skills/email-monitor/scripts/config_cli.py set settings /accounts <value>
python skills/email-monitor/scripts/config_cli.py set settings /draft/signature <value>
python skills/email-monitor/scripts/config_cli.py set settings /runtime/python <value>
python skills/email-monitor/scripts/config_cli.py doctor
```
<!-- /generated:config-setup -->

Add one account per mailbox with `config_cli.py set settings /accounts '<json array>'` or by editing
`config/settings.json`, write `config/taxonomy.md` and `config/sender-map.json` before turning on
topic labeling, write the four reply templates under `config/templates/` if you draft replies, and
put the credential resolver at `config/hooks/resolve-cred.ps1` if your app passwords live in a vault.
`python skills/email-monitor/scripts/verify_config.py` then adds the runtime probes `doctor` cannot
make: the interpreter and its llmcall import and every DATA destination.

## Upgrading and Switching

After installing a release, `config_cli.py doctor` says whether the companion's stamp is behind.
`config_cli.py migrate` prints the plan (files written, removed and moved, keys with no place in the
new shape) without writing; `migrate --apply` writes it in place and stages it with Git, and you
review `git diff --cached` and commit in the companion. A companion from before the schema (a
`registry.json` at its root) migrates from schema 0 and needs `--previous-release <installed
version>`. Values and notes the new shape has no place for are kept in `docs/retired-config.json`.

To keep separate configurations, keep separate companions and point `EMAIL_MONITOR_CONFIG` (or
`--config-dir`) at the one you want; each has its own state.

## What the Choices Mean

- **Model policy.** Agent classification, topic labeling and quality review call installed
  `llmcall` in judge mode; routing, model, timeout and fallback are configured there, never here.
  The schema rejects the old per-section model keys. `runtime.local_only` refuses every model
  route, so it needs `classifier.mode` heuristic and topic labeling off; the bundled daily summary
  uses no model.
- **Topic labeling** reads the taxonomy asset, the sender map and the account's `topic_labels`.
  Every proposed label must carry a verbatim evidence span from From or Subject, and a label outside
  the account's set is dropped. The sender map may hold SOURCE labels only; a label listed in
  `type_labels` needs the model to judge each message.
- **Rules.** `config/rules.json` is maintained by the owner; the tick reads only the document.
- **Storage.** Paths come from [layout.json](layout.json); only the task database is a setting.
  Every companion destination must lie inside a Git worktree outside this source tree; parent
  traversal, Git metadata, alternate streams, links and hard links are refused. Repository
  visibility is not checked at run time. State and the pool are versioned in the companion; the log
  and the writer lock are machine-local.

Readiness covers configuration and runtime probes only. Read
[delivery-state.md](skills/email-monitor/reference/delivery-state.md) before recovery or rollout.

## Documents

<!-- generated:config-documents -->
| Document | Path | Shape | Activity |
|---|---|---|---|
| `settings` | `config/settings.json` | single | always active |
| `rules` | `config/rules.json` | single | always active |
| `sender_map` | `config/sender-map.json` | single | optional |
<!-- /generated:config-documents -->

## Fields

<!-- generated:config-fields -->
### `settings`

| Pointer | Type | Default | Scope | Override | Description |
|---|---|---|---|---|---|
| `/accounts` | array of object | required | per-user |  | The mailboxes the tick watches, processed in this order with an equal share of the remaining time budget each. |
| `/accounts/*/slug` | string | required | per-user |  | Short unique name; it keys the account's cursor, its labels and its learned senders. |
| `/accounts/*/user` | string | required | per-user |  | The mailbox address used to log in over IMAP. |
| `/accounts/*/role` | string: `"primary"`, `"secondary"`, `"academic"` | required | per-user |  | What the mailbox is for; alerts and summaries group by it. |
| `/accounts/*/credential_ref` | string | `""` | per-user |  | Reference to the app password, passed unchanged to the --resolve-cred resolver; never the password itself. Empty means GMAIL_APP_PW supplies it. |
| `/accounts/*/display_name` | string or null | `null` | per-user |  | The owner's own name for the mailbox, shown in alerts; null shows no name. |
| `/accounts/*/monitored_folders` | array of string | `["INBOX"]` | per-user |  | Folders read for new mail; a system folder may be named by its special-use token such as \All, which also works when Gmail shows folder names in another language. |
| `/accounts/*/label_scheme` | string | `"EM/{priority}/{semantic}"` | shared |  | Gmail label written for each verdict; {priority} and {semantic} are filled in. |
| `/accounts/*/max_batch` | integer | `400` | per-machine |  | Most messages fetched per tick from each monitored folder. |
| `/accounts/*/topic_labels` | array of string | `[]` | per-user |  | The closed set of topic labels this account may receive; empty turns topic labeling off for it. |
| `/classifier` | group | always active | | | How each new message gets its importance (URGENT, ACTION, FYI or NOISE). |
| `/classifier/mode` | string: `"agent"`, `"heuristic"` | `"agent"` | shared |  | agent asks the installed llmcall judge for every new message and falls back to the deterministic rules when the whole chain fails; heuristic uses the deterministic rules only. |
| `/classifier/owner` | string | `""` | per-user |  | Who the mail belongs to and how to calibrate priority, given to the agent classifier as task context. |
| `/classifier/max_parallel` | integer | `8` | per-machine |  | How many messages the agent classifier judges at once. |
| `/archive` | group | always active | | | Whether NOISE leaves the inbox. |
| `/archive/enabled` | boolean | `false` | shared |  | true labels NOISE and removes it from the inbox; false keeps every message in the inbox and only records the verdict. |
| `/daily_summary` | group | always active | | | The once-a-day digest of open mail tasks, sent by the tick through schedule-reminder. |
| `/daily_summary/enabled` | boolean | `false` | shared |  | Send the daily digest; it needs schedule-reminder installed. |
| `/daily_summary/local_time` | string | `"08:00"` | per-user |  | Local time (America/New_York) of the digest, as HH:MM. |
| `/topic_labeling` | group | always active | | | Evidence-gated topic labels added to new mail (add-only; a label is never removed). |
| `/topic_labeling/enabled` | boolean | `false` | shared |  | Add topic labels on every tick; an account also needs topic_labels and the taxonomy asset needs to exist. |
| `/topic_labeling/type_labels` | array of string | `["Receipt", "Promo"]` | shared |  | Labels that say what kind of mail a message is, so a sender-map hit alone never settles them and the model judges each message. |
| `/quality_review` | group | always active | | | The manual adversarial review of labels already applied (em_quality_review.py). |
| `/quality_review/enabled` | boolean | `false` | shared |  | Let em_quality_review.py run without --force; it costs model calls and only reports. |
| `/draft` | group | always active | | | Rules every reply draft must follow; em_draft_lint.py enforces them. |
| `/draft/signature` | string | required | per-user |  | The name that closes every draft, on one line. |
| `/draft/language` | string: `"en"`, `"zh"`, `"any"` | `"en"` | per-user |  | en allows ASCII drafts only; zh and any also allow Chinese and other Unicode. |
| `/draft/style` | group | always active | | | Length and format limits; an unset limit uses the profile's own cap. |
| `/draft/style/max_lines` | integer or null | `null` | shared |  | Most lines a draft may have; null uses the profile's cap. |
| `/draft/style/max_sentences` | integer or null | `null` | shared |  | Most sentences a draft may have; null uses the profile's cap. |
| `/draft/style/allow_markdown` | boolean | `false` | shared |  | Allow Markdown in drafts. |
| `/runtime` | group | always active | | | The helper interpreter and the model policy. |
| `/runtime/python` | string | required | per-machine | `--python` | Interpreter that runs the helpers; it must import llmcall, and the tick probes it before reading mail. Path: external. |
| `/runtime/local_only` | boolean | `false` | shared |  | Refuse every model route; it requires classifier mode heuristic and topic labeling off. |
| `/storage` | group | always active | | | The task database. Every other runtime file has its place in layout.json. |
| `/storage/db` | string | `"data/pool.db"` | per-machine | `--db` | The schedule-reminder task database; point it at the shared reminder database when one exists instead of creating a second. The default is the companion's pool node. |

- `/accounts`: Each account's slug names its mailbox state file, so renaming a slug starts that mailbox over at its newest message.
- `/accounts/*/slug`: Synthetic example: `"work"`.
- `/accounts/*/user`: Synthetic example: `"user1@example.com"`.
- `/accounts/*/role`: Synthetic example: `"primary"`.
- `/accounts/*/credential_ref`: Synthetic example: `"vault://work-mail/app_password"`.
- `/accounts/*/display_name`: Synthetic example: `"Work"`.
- `/accounts/*/max_batch`: Size it so (sum over accounts of max_batch times folders) times the per-message time fits the 40-minute tick budget; progress is saved every 5 messages, so a smaller value only spreads a backlog over more ticks.
- `/accounts/*/topic_labels`: Synthetic example: `["Work/Billing", "Life/Receipt"]`.
- `/classifier/owner`: Synthetic example: `"AcmeCorp analyst. URGENT means a real person needs a reply today; bank notices for my own logins are FYI."`.
- `/draft/signature`: Synthetic example: `"Alex Doe"`.
- `/runtime/python`: Synthetic example: `"/opt/acmecorp/venv/bin/python"`.
- `/storage/db`: A relative path resolves inside the companion; an absolute path may name another private companion's database, which is reached only through the reminder CLI.

### `rules`

| Pointer | Type | Default | Scope | Override | Description |
|---|---|---|---|---|---|
| `/vip` | array of string | `[]` | per-user |  | Sender address or domain globs promoted to ACTION; they also beat permanent_noise. |
| `/permanent_noise` | array of string | `[]` | per-user |  | Sender globs that are always NOISE unless also VIP. |
| `/sender_priority_overrides` | object | `{}` | per-user |  | Sender glob to the priority it always gets. |
| `/discord_push_levels` | array of string | `["URGENT", "ACTION"]` | shared |  | Priorities that send an alert. |
| `/l1_threshold_default` | number | `0.6` | shared |  | Behavioral score above which the heuristic classifier escalates a message. |
| `/thresholds` | object | `{}` | per-user |  | Per-account override of l1_threshold_default, keyed by account slug. |

- `/vip`: Synthetic example: `["boss@example-employer.com", "*.example-employer.com"]`.
- `/permanent_noise`: Synthetic example: `["*@news.example.com"]`.
- `/sender_priority_overrides`: Synthetic example: `{"alerts@bank.example.com": "URGENT"}`.

### `sender_map`

| Pointer | Type | Default | Scope | Override | Description |
|---|---|---|---|---|---|
| `/by_address` | object | `{}` | per-user |  | Exact sender address to label. |
| `/by_domain` | object | `{}` | per-user |  | Sender domain to label. |
| `/by_list_id` | object | `{}` | per-user |  | List-Id header to label. |

- `/by_address`: Synthetic example: `{"billing@example.com": "Work/Billing"}`.
- `/by_domain`: Synthetic example: `{"example.com": "Work/Billing"}`.
- `/by_list_id`: Synthetic example: `{"news.example.com": "Life/News"}`.
<!-- /generated:config-fields -->

## Assets

<!-- generated:config-assets -->
| Asset | Path | Format | Required | Description |
|---|---|---|---|---|
| `taxonomy` | `config/taxonomy.md` | text | no | Prose definition of every topic label, given verbatim to the topic judge as its only standard; topic labeling stays off for every account while it is absent. |
| `template_business` | `config/templates/business.txt` | text | no | Reply skeleton for the business profile, with {name} and {body} slots and the draft signature. |
| `template_dealer` | `config/templates/dealer.txt` | text | no | Reply skeleton for the dealer profile (sales and negotiation threads). |
| `template_personal` | `config/templates/personal.txt` | text | no | Reply skeleton for the personal profile. |
| `template_support` | `config/templates/support.txt` | text | no | Reply skeleton for the support profile (customer service and vendor tickets). |
| `credential_resolver` | `config/hooks/resolve-cred.ps1` | text | no | Program that prints an account's app password for its credential_ref; the tick, the catch-up and the quality review run it when no --resolve-cred is given. Absent: GMAIL_APP_PW supplies the password. |
| `review_launcher` | `config/hooks/classification-review.ps1` | text | no | Entry of the opt-in daily classification review task; it takes -SkillRoot and writes the review report. |
| `review_script` | `config/hooks/classification-review.py` | text | no | The review the launcher runs over the tick log; its exit code is the verdict. |
<!-- /generated:config-assets -->

## Secrets

<!-- generated:config-secrets -->
Resolved only inside a run, first present source first; never printed.

| Secret | Sources in Order | Description |
|---|---|---|
| `gmail_app_password` | `env:GMAIL_APP_PW` | Gmail app password of the mailbox being processed. A scheduled tick gets it per account from the resolver named by --resolve-cred, which receives that account's credential_ref; without a resolver the tick and the manual tools read this variable |
<!-- /generated:config-secrets -->

## Environment

<!-- generated:config-env -->
| Variable | Type | Description |
|---|---|---|
| `EMAIL_MONITOR_LOG` | string | Log file for a module used outside em_tick.py main(); a tick writes to the local log node. |
| `EMAIL_MONITOR_NOTIFIER` | string | Path of the notifier script that delivers alerts; defaults to ~/.local/notifier.py. |
| `SCHEDULE_RELAY_PY` | string | Path of the schedule-reminder relay used when the notifier is absent; defaults to ~/.local/relay.py. |
| `EMAIL_MONITOR_REMINDER_CLI` | string | Path of the schedule-reminder CLI that owns the task pool; defaults to the sibling schedule-reminder checkout. |
| `EMAIL_MONITOR_RESOLVE_CRED` | string | Credential resolver for em_quality_review.py when --resolve-cred is not passed; before the credential_resolver asset. |
| `CLAUDE_MACHINE_ROLE` | string | primary or secondary; a secondary machine refuses to run the tick, so mail cursors and alerts advance on one machine only. |
| `CLAUDE_MACHINE_ID` | string | Name of this machine in the refusal message on a secondary machine. |
| `GMAIL_QUERY` | string | Gmail search query gmail-imap-label.py labels when --query is not passed. |
<!-- /generated:config-env -->

## Versions

<!-- generated:config-versions -->
- Schema 1 (transform): Adopt config.schema.json: registry.json becomes config/settings.json, rules/merged.json config/rules.json, rules/sender_map.json config/sender_map.json, rules/labels.json moves into each account's topic_labels and settings /topic_labeling/type_labels, rules/taxonomy.md and templates/*.txt become assets under config/, and rules/sender_learned.json moves to data/. Every dropped key and note is kept in docs/retired-config.json.
- Schema 2 (transform): Adopt layout.json: mailbox state moves to data/mailboxes/, the summary and catch-up journals to data/summary.json and data/catchup.json, learned sender verdicts to data/sender-memory.json, quality reviews to data/quality-reviews/; the sender map becomes config/sender-map.json and the credential resolver and classification review become hooks under config/hooks/; the log and writer lock move to the machine-local root; rules/, runbooks, operator tools and historical campaigns move to notes/; settings /storage keeps only db.
<!-- /generated:config-versions -->
