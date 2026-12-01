#!/usr/bin/env python3
"""email-monitor daily summary worker (content side; due=signal / worker=content, decoupled).

The base `tick` only emits a trigger line and cannot carry a body (store.py limit). So email-monitor
reads `due` (read-only) to learn the summary event fired, then THIS worker assembles the plain-text
digest and ships it via the Discord relay. After running it
marks today's event done and re-arms tomorrow's event by local-calendar recompute (NOT naive +24h,
which drifts an hour across DST).

Digest sections (Chinese): 待处理 / 等对方回复 / 草稿已备等你点发送 / 今日新增
New tasks today / Archived today (count). No bodies, no PII beyond local titles already in the pool.

Usage:
  python em_summary.py --config <registry.json> [--python PATH] [--db PATH] [--reminder PATH] [--now ISO] [--dry]
--python overrides the configured interpreter for every helper used by this worker.
Stdlib only.
"""
import argparse
import contextlib
import datetime
import copy
import hashlib
import json
import os
import sys
from datetime import timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import em_pool   # noqa: E402
import em_alert  # noqa: E402
import em_actions
import em_runtime
import em_watch

try:
    from zoneinfo import ZoneInfo
    NY = ZoneInfo("America/New_York")
except Exception:  # pragma: no cover
    NY = timezone(timedelta(hours=-4))


def _past(value):
    try:
        when = datetime.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return False
    return when.tzinfo is not None and when <= datetime.datetime.now(timezone.utc)


def _older_than(value, hours):
    try:
        when = datetime.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return False
    return when.tzinfo is not None and when <= datetime.datetime.now(timezone.utc) - timedelta(hours=hours)


def next_summary_utc(local_time="08:00", now=None):
    """The next summary slot strictly after `now` at local_time NY, as UTC RFC3339 (DST-correct).

    Today's slot when it is still ahead (arming at 02:46 must not skip today's 08:00), otherwise
    tomorrow's. The day is stepped on the local calendar, never by adding 24 hours.
    """
    base = now or datetime.datetime.now(tz=NY)
    if base.tzinfo is None:
        base = base.replace(tzinfo=NY)
    base = base.astimezone(NY)
    hh, mm = (int(x) for x in local_time.split(":"))
    day = base.date()
    while True:
        slot = datetime.datetime(day.year, day.month, day.day, hh, mm, tzinfo=NY)
        if slot > base:
            return slot.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        day += timedelta(days=1)


def assemble(reminder, db, python=None):
    """Pull open/active items from the base and bucket them into a plain-text digest."""
    res = em_pool._run(reminder, db, "list", ["--source", "email-monitor", "--active", "--limit", "200"],
                       python=python)
    items = res.get("items", [])
    important, awaiting, drafted, newtoday = [], [], [], []
    today = datetime.datetime.now(tz=timezone.utc).date().isoformat()
    for it in items:
        ext = it.get("ext") or {}
        st = it.get("state")
        pr = it.get("priority") or 9
        # pool titles are Chinese now (em_tick.derive_title); the old ASCII-only filter here would
        # strip every one of them back down to an empty row.
        title = (it.get("title") or "").strip()
        if st == "blocked":
            awaiting.append(title)
        elif ext.get("x_email_monitor_draft_id"):
            drafted.append(title)
        elif pr <= 4:
            important.append(title)
        if (it.get("created_at") or "").startswith(today):
            newtoday.append(title)

    lines = ["📬 每日邮件汇总 (%s)" % today, ""]
    def section(name, rows):
        lines.append("%s (%d):" % (name, len(rows)))
        for r in rows[:15]:
            lines.append("  - " + r)
        if not rows:
            lines.append("  (无)")
        lines.append("")
    section("待处理", important)
    section("等对方回复", awaiting)
    section("草稿已备,等你点发送", drafted)
    section("今日新增", newtoday)
    return "\n".join(lines).rstrip()


TERMINAL = ("done", "cancelled")
# Summary steps use the base action states only; message_gone belongs to mail actions.
STEP_STATES = {"pending", "failed", "uncertain", "completed"}


def reconcile_step(step, reminder, db, python=None):
    """Prove an uncertain pool step's disposition from the pool itself; None when it cannot be read.

    summary_mark_done: the event is closed (done, or cancelled by the pool's own expiry, which
    `done` can never succeed on) -> confirmed; still open -> not_applied (no done landed).
    summary_arm_next: an item carries the step key -> confirmed; none does -> not_applied (the
    keyed add is an upsert, so retrying it cannot create a second event).
    The alert step has no such source of truth and is never reconciled here.
    """
    adapter, key, payload = step["adapter"], step["key"], step["payload"]
    receipt = {"idempotency_key": key, "adapter": adapter}
    try:
        if adapter == "summary_mark_done":
            item = em_pool._run(reminder, db, "get", ["--id", payload["item_id"]], python=python)["item"]
            if not isinstance(item, dict) or item.get("id") != payload["item_id"]:
                return None
            if item.get("state") in TERMINAL:
                return dict(receipt, status="confirmed", receipt_id="%s:%s" % (item["id"], item["state"]))
            return dict(receipt, status="not_applied",
                        evidence="event %s is still %s" % (item["id"], item.get("state")))
        if adapter == "summary_arm_next":
            items = [item for item in em_pool.list_items(reminder, db, python=python)
                     if isinstance(item, dict) and item.get("idempotency_key") == key]
            if items:
                return dict(receipt, status="confirmed", receipt_id=str(items[0]["id"]))
            return dict(receipt, status="not_applied", evidence="no pool item carries the step key")
    except Exception:
        return None
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--python", help="override runtime.python for all subprocess adapters")
    ap.add_argument("--db", default=None)
    ap.add_argument("--reminder", default=em_pool.default_reminder_path())
    ap.add_argument("--now", default=None)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    import machine_role
    machine_role.refuse_on_secondary()  # the daily summary is sent and recorded only on the primary

    report = {"status": "failed", "delivery": "not_measured", "reconciliation": "manual"}
    try:
        # The config and storage paths are checked once here and passed down.
        a.config = str(em_runtime.private_path(a.config))
        with open(a.config, encoding="utf-8-sig") as handle:
            cfg = json.load(handle)
        companion = os.path.dirname(os.path.abspath(a.config))
        storage = em_runtime.storage_config(cfg, companion, db=a.db)
    except Exception as error:
        report.update(error=str(error))
        print(json.dumps(report, ensure_ascii=False))
        return 1
    with contextlib.ExitStack() as writer:
        if not a.dry:
            try:
                _hold_writer(writer, storage["state_dir"])
            except em_runtime.WriterBusy as busy:
                report.update(status="refused", error=str(busy))
                print(json.dumps(report, ensure_ascii=False))
                return 3
            except Exception as error:
                report.update(error=str(error))
                print(json.dumps(report, ensure_ascii=False))
                return 1
        return _locked_main(a, report, cfg, companion, storage)


def _hold_writer(stack, state_dir):
    """Take the state directory's writer lock, unless the tick that started this worker holds it.

    The tick holds the lock for its whole run and starts this worker as its child, which then
    works under the tick's lock. That is accepted only when the lock is really held (taking it
    fails) and its recorded holder is a tick whose pid is this process's parent. A worker
    started by hand takes the lock itself and is refused while any other writer holds it.
    """
    try:
        stack.enter_context(em_runtime.writer_lock(state_dir, "summary"))
    except em_runtime.WriterBusy:
        holder = em_runtime.writer_holder(state_dir) or {}
        if holder.get("role") == "tick" and holder.get("pid") == os.getppid():
            return
        raise


def _locked_main(a, report, cfg, companion, storage):
    possible_effect = False
    try:
        runtime = em_runtime.runtime_config(cfg, companion)
        if a.python:
            runtime['python'] = em_runtime.resolve_path(a.python, companion)
        if a.dry:
            report.update(status="planned", planned_actions=["assemble", "alert", "mark_done", "arm_next"])
            print(json.dumps(report, ensure_ascii=False))
            return 0
        state_path = os.path.join(storage["state_dir"], "summary.state.json")
        state = copy.deepcopy(em_watch.load_state(state_path))
        if not isinstance(state, dict) or any(k.startswith("pending") and v for k, v in state.items()):
            raise ValueError("malformed or legacy pending summary state; migration required")
        runs = state.setdefault("summary_runs", {})
        if not isinstance(runs, dict):
            raise ValueError("summary_runs must be an object")
        for run in runs.values():
            if not isinstance(run, dict) or not isinstance(run.get("steps"), list):
                raise ValueError("malformed summary steps")
            for step in run["steps"]:
                if not isinstance(step, dict) or not {"key", "adapter", "status", "payload", "receipt"}.issubset(step):
                    raise ValueError("malformed summary step")
                if step["status"] not in STEP_STATES:
                    raise ValueError("invalid summary step status")
                if step["status"] == "completed" and em_actions.receipt_status(step["receipt"], step["key"], step["adapter"]) != "confirmed":
                    raise ValueError("summary completion is missing its receipt")
        # The alert step has no source of truth to reconcile against, so a send whose receipt never
        # arrived would stay uncertain forever and hold every later summary behind it. After a day
        # the run is dropped; the still-open daily-summary event then starts a fresh run below,
        # with a current summary instead of the stale one.
        for run_key, run in list(runs.items()):
            alert = next((s for s in run["steps"] if s["adapter"] == "alert"), None)
            if alert and alert["status"] != "completed" and _older_than(run.get("scheduled_at"), hours=24):
                del runs[run_key]
        due = em_pool.due(a.reminder, storage["db"], python=runtime['python'])
        for item in due.get("items", []):
            if (item.get("ext") or {}).get("x_email_monitor_kind") != "daily-summary":
                continue
            run_key = hashlib.sha256(str(item["id"]).encode()).hexdigest()
            if run_key in runs:
                continue
            next_at = next_summary_utc(cfg.get("daily_summary", {}).get("local_time", "08:00"))
            plans = [("alert", {"message": assemble(a.reminder, storage["db"], python=runtime['python'])}),
                     ("summary_mark_done", {"item_id": item["id"]}),
                     ("summary_arm_next", {"due_at": next_at})]
            runs[run_key] = {"scheduled_at": item.get("due_at") or item.get("created_at"),
                             "steps": [{"key": run_key + ":" + adapter, "adapter": adapter,
                                        "status": "pending", "payload": payload, "receipt": None}
                                       for adapter, payload in plans]}
        em_watch.save_state(state_path, state)
        for run in runs.values():
            for step in run["steps"]:
                if step["status"] == "completed":
                    continue
                if step["status"] == "uncertain":
                    proof = reconcile_step(copy.deepcopy(step), a.reminder, storage["db"], python=runtime['python'])
                    disposition = em_actions.receipt_status(proof, step["key"], step["adapter"])
                    if disposition == "confirmed":
                        step.update(status="completed", receipt=copy.deepcopy(proof))
                        em_watch.save_state(state_path, state)
                        continue
                    if disposition != "not_applied":
                        break
                    step.update(status="failed", receipt=copy.deepcopy(proof))
                    em_watch.save_state(state_path, state)
                if step["adapter"] == "summary_arm_next" and _past(step["payload"].get("due_at")):
                    # Missed summaries are not re-run: arm the next future slot instead of an
                    # event that is already due (which would fire a stale summary at once).
                    step["payload"]["due_at"] = next_summary_utc(
                        cfg.get("daily_summary", {}).get("local_time", "08:00"))
                step.update(status="uncertain", receipt=None)
                em_watch.save_state(state_path, state)
                possible_effect = True
                adapter, key, payload = step["adapter"], step["key"], step["payload"]
                receipt = None
                try:
                    if adapter == "alert":
                        receipt = em_alert.send(payload["message"], idempotency_key=key, python=runtime["python"])
                    elif adapter == "summary_mark_done":
                        confirmed = em_pool.mark_done(a.reminder, storage["db"], payload["item_id"],
                                                      python=runtime['python'])
                        if isinstance(confirmed, dict) and confirmed.get("id") == payload["item_id"] and confirmed.get("state") == "done":
                            receipt = {"status": "confirmed", "idempotency_key": key,
                                       "adapter": adapter, "receipt_id": str(confirmed["id"])}
                    elif adapter == "summary_arm_next":
                        response = em_pool._run(a.reminder, storage["db"], "add", [
                            "--kind", "event", "--title", "每日邮件汇总", "--due-at", payload["due_at"],
                            "--source", "email-monitor", "--idempotency-key", key,
                            "--ext", json.dumps({"x_email_monitor_kind": "daily-summary"})],
                            python=runtime['python'])
                        item = response.get("item", {})
                        if item.get("id") and item.get("idempotency_key") == key and item.get("due_at") == payload["due_at"]:
                            receipt = {"status": "confirmed", "idempotency_key": key,
                                       "adapter": adapter, "receipt_id": str(item["id"])}
                    else:
                        raise ValueError("unknown summary action")
                except Exception:
                    receipt = None
                disposition = em_actions.receipt_status(receipt, key, adapter)
                if disposition == "confirmed":
                    step.update(status="completed", receipt=copy.deepcopy(receipt))
                elif disposition == "not_applied":
                    step.update(status="failed", receipt=copy.deepcopy(receipt))
                em_watch.save_state(state_path, state)
                if step["status"] != "completed":
                    break
        pending = sum(step["status"] != "completed" for run in runs.values() for step in run["steps"])
        report.update(status="incomplete" if pending else "completed", pending=pending)
    except Exception as error:
        report.update(status="incomplete" if possible_effect else "failed", error=str(error))
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["status"] == "completed" else 1


if __name__ == "__main__":
    sys.exit(main())
