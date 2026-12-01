# Configuration

Load this file when initializing, switching, editing or diagnosing the private companion
configuration. [config.contract.json](../../../config.contract.json) declares the discovery order,
required fields and the initializer and doctor; this file is the schema and workflow it points to.
The companion's artifact layout and retention live in
[storage.contract.json](../../../storage.contract.json).

email-monitor reads account topology, classification rules, draft templates and credential
references from a separate PRIVATE companion Git repository (`email-monitor-config`). It runs in
**Mode B**: the companion commits a zero-secret `registry.json`; real Gmail app passwords live in a
credential vault outside both repositories, and the registry keeps only the `cred_path` reference
(for example `cv://<record>/app_password`) that the companion's `scripts/resolve-cred.ps1` resolves.
`secrets/*` is gitignored. Rules, templates and runtime DATA are versioned in the companion, never in
the public tool.

## Discovery

The installed fleet-guards resolver,
`companion_resolver(source_root=...).resolve_companion_root("email-monitor")`, selects the first
existing eligible companion:

1. An existing `EMAIL_MONITOR_DATA_DIR`; a path ending in `data` selects its parent.
2. `EMAIL_MONITOR_CONFIG` (recommended; location-independent).
3. The sibling `email-monitor-config` repository, with companion identity proof.

There is no home-directory location and no public-tree fallback. An explicit
`--config <dir>/registry.json` on `em_tick.py` or `em_summary.py` wins over discovery. If nothing
resolves, the heartbeat prints a structured configuration failure and exits nonzero without sending
an alert. The registry and its relative storage paths then use that one selected root.

## First-Time Setup

Create or clone a PRIVATE Git companion first, then:

```bash
export EMAIL_MONITOR_CONFIG=<private-companion>
python skills/email-monitor/scripts/init_config.py      # deterministic zero-secret skeleton
# edit registry.json (cred_path = cv://<record>/app_password), fill rules/_personal_layer.json
python skills/email-monitor/scripts/verify_config.py    # doctor: PASS/FAIL per check
```

`init_config.py --out <dir>` stamps another location. A rerun without `--force` preserves existing
registry, template and `.gitignore` bytes and fills only missing files; `--force` resets the
skeleton, including custom content. A freshly stamped skeleton is not ready: select a working
interpreter with llmcall installed, populate accounts and rules, and commit the companion before the
doctor reports ready.

## Switching Configurations

Keep separate PRIVATE companions and switch `EMAIL_MONITOR_CONFIG`:

```bash
export EMAIL_MONITOR_CONFIG=~/configs/work        # config A
export EMAIL_MONITOR_CONFIG=~/configs/personal    # config B: same skill, different state
```

Run `verify_config.py --config-dir <companion> --json` for each. Storage is relative to the selected
companion; interpreter, credential-reference and helper paths may be absolute resources outside Git.

## Registry Schema (`registry.json`)

Committed, zero secrets. The values shown are what `init_config.py` stamps:

```jsonc
{
  "schema_version": 1,                 // REQUIRED int, must be 1
  "spec": "email-monitor companion config (Mode B)", // OPTIONAL str, human note
  "mode": "B",                         // REQUIRED str
  "machine": "<hostname>",             // OPTIONAL str
  "accounts": [                        // REQUIRED array, at least one
    {
      "slug": "primary",               // REQUIRED str, keys cred + state
      "user": "you@example.com",       // REQUIRED str, the mailbox address
      "role": "primary",               // REQUIRED enum: primary | secondary | academic
      "imap_host": "imap.gmail.com",   // OPTIONAL str, default imap.gmail.com
      "cred_path": "cv://<record>/app_password", // OPTIONAL vault reference, passed to the resolver unchanged
      "monitored_folders": ["INBOX"],  // OPTIONAL str[]; a system mailbox by special-use token, e.g. "\\All"
      "label_scheme": "EM/{priority}/{semantic}", // OPTIONAL Gmail label template
      "max_batch": 200,                // OPTIONAL int, max UIDs per tick per monitored folder, saved in chunks of 5;
                                       //   size it so (sum of max_batch x folders) x ~70 s fits the 40 min tick budget
      "health_last": "",               // OPTIONAL str, runtime-stamped
      "app_pw_rotated": ""             // OPTIONAL date
    }
  ],
  "runtime": { "python": "<absolute-path-to-python>", "local_only": true },   // REQUIRED runtime.python
  "classifier": { "mode": "heuristic" },   // or "agent"; optional "owner", "max_parallel"
  "draft": { "signature": "Your Name", "language": "en",                   // REQUIRED draft.signature
             "style": { "max_lines": 8, "max_sentences": 5, "allow_markdown": false } },
  "storage": { "state_dir": "data/state", "log": "data/email-monitor.log", "db": "data/pool.db" },
  "discord": { "bot": "", "relay_fallback": true },
  "daily_summary": { "enabled": true, "cron_hook": "", "local_time": "08:00", "tz": "America/New_York" },
  "topic_labeling": { "enabled": false }   // must default false so an uninitialized machine stays inert
}
```

## Model Policy

Classification, topic labeling and quality review call installed `llmcall` in judge mode; routing,
model, timeout and fallback are configured there. `classifier.mode="agent"` means model-based text
classification and does not enable tool use. `classifier.owner` supplies task context and
`classifier.max_parallel` bounds concurrency.

The doctor and heartbeat reject the legacy keys `chain`, `providers`, `timeout`, `timeout_sec`,
`model`, `reasoning_effort`, `codex_model`, `codex_reasoning`, `claude_model` and `fallback` in
classifier, topic-labeling and quality-review blocks, even when the feature is disabled. The
classifier CLI switches `--chain`, `--timeout`, `--codex-model`, `--codex-reasoning` and
`--claude-model` report a migration error.

`runtime.local_only=true` permits heuristic classification with topic models disabled. llmcall
offers no enforceable local-transport proof, so agent and topic model modes fail before credentials,
mail or model calls under that policy. The bundled summary is deterministic and uses no model.

## Topic Labeling Files

`topic_labeling.enabled: true` reads three PRIVATE companion files. Nothing is written unless all
three are present and valid; a missing or malformed set means "not configured", not an error.
Enabled judgments pass headers and the taxonomy to llmcall, which may use external providers.

- `rules/taxonomy.md`: prose describing each label, fed verbatim to the model as its only standard.
- `rules/sender_map.json`: `{"by_address": {}, "by_domain": {}, "by_list_id": {}}`, each value a
  label; address beats domain beats list identity. It is checked before any model call and may hold
  SOURCE labels only; the doctor rejects TYPE labels in any bucket, case-insensitively.
- `rules/labels.json`: `{"<account_slug>": ["<label>", ...]}`, the closed set per account. A model
  reply or sender-map hit outside the set is dropped. The optional `_type_labels` key lists labels
  that describe what kind of mail a message is, so a sender-map hit alone never settles them; it
  falls back to the module default, and if that default is absent from an account's list the tick
  logs a warning.

Every proposed label must carry a verbatim evidence span from the message's From or Subject, or it
is dropped. See [topic-labeling.md](topic-labeling.md) for the method.

## Draft Settings

`draft.signature` is required and must be a nonempty single line; `draft.language` is `en`, `zh` or
`any`. `draft.style` accepts positive `max_lines` and `max_sentences` and boolean `allow_markdown`.
Malformed settings fail visibly. The linter needs `--config`; there is no built-in signature. The
initializer stamps `Your Name` as a placeholder and renders templates from it, so set the real
signature and keep template signatures in step.

`rules/merged.json` is the effective rule set the tick reads; it is maintained by hand from
`rules/classification.yaml` and `rules/_personal_layer.json`. If it is absent the tick runs with no
rules, so keep it in step with both layers.

## Runtime and Storage

`runtime.python` selects the helper interpreter; the doctor probes its Python and llmcall import.
The scheduled task launches `em_tick.py` with `%ProgramData%\miniconda3\pythonw.exe`, and the tick
then uses `runtime.python` for its helpers.

`storage.state_dir`, `storage.log` and `storage.db` default to `data/state`,
`data/email-monitor.log` and `data/pool.db` in the selected companion. State and pool are versioned;
the log is machine-local and gitignored. When a shared schedule-reminder pool exists, point
`storage.db` at that single database instead of creating a second one; it is accessed only through
the reminder CLI.

Each destination, including CLI `--state-dir`, `--db` and output overrides, is checked once with
filesystem checks only: it must lie inside a Git worktree that is not this public source tree, and
parent traversal, Git metadata, alternate streams, symlinks, junctions and hardlinks are refused.
Repository visibility is not checked at runtime; keeping the companion remote private is the
operator's job and the commit-time hooks enforce the data boundary. State, report and filter exports
are written atomically through an fsynced temporary file.

Doctor readiness covers configuration and runtime probes only. Read
[delivery-state.md](delivery-state.md) before recovery or rollout.
