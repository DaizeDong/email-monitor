# Private Data

email-monitor keeps every piece of real mail state in a PRIVATE companion Git repository and none
in this public tool. [storage.contract.json](storage.contract.json) is the home of the companion
layout: each path, what writes and reads it, how to restore it and how long to keep it. This page
covers what you do with that companion. Its configuration files are described in
[configuration](skills/email-monitor/reference/configuration.md).

## Initialize

Create the companion repository with a private remote before the first real run, point
`EMAIL_MONITOR_CONFIG` at it and run the initializer, which stamps a zero-secret skeleton. Runtime
storage then defaults to paths inside it: per-account state under `data/state`, the log at
`data/email-monitor.log` (machine-local and gitignored) and, when schedule-reminder is installed,
the pool at `data/pool.db`. If a shared schedule-reminder database already exists, point
`storage.db` at it instead of creating a second one.

## When It Is Missing

Reads degrade and writes fail. With no companion found, the heartbeat prints a structured
configuration failure and exits nonzero without alerting. Missing topic files mean topic labeling
is off, and a missing sweep memory starts empty. Every write destination, including CLI overrides,
must sit inside a Git worktree outside this source tree; anything else is refused before credentials
or mail are touched. There is no fallback into the public repository. Repository visibility is not
checked at run time, so keeping the remote private is your job.

## Keep

- Pending, uncertain and failed actions in `data/state`, with the identities that stop a replay.
  A newer cursor or a clean exit does not prove an action was delivered.
- The active registry, rule layers, taxonomy, sender map, label sets and draft templates.
- `rules/sender_learned.json` while topic labeling is on. Deleting an entry makes the sweep judge
  that sender again; deleting the file repeats every judgment.
- Quality-review findings while a correction depends on them.

Logs and derived reports can be rotated once no diagnosis or unresolved action depends on them. The
contract's 64 MiB size threshold is a review signal only; it never justifies deleting required state.

## Move or Restore

Stop the heartbeat first: one writer at a time holds the state directory. Move or clone the whole
companion repository, point `EMAIL_MONITOR_CONFIG` at the new place and run the doctor. Storage
paths are relative to the companion and follow it; `runtime.python` and credential references are
per machine and need checking. When restoring, put the state back before enabling any writer, then
let the heartbeat reconcile uncertain actions instead of clearing them.

## Storage Changes

A release that reshapes stored data ships its migration in the same release and says so in the
[CHANGELOG](CHANGELOG.md); an incompatible change is a major release.
