#!/usr/bin/env python3
"""Sweep: drain the unlabeled backlog one sender at a time, and remember what was learned.

The tick labels forward only: it judges each new message once, from a UID watermark. Everything
it could not settle then (an `unsure` verdict, a sender it had never met, all mail from before
topic labeling went live) stayed unlabeled for good, and the sender map that would have settled
it grows only when a person edits it. The sweep closes that gap with one idea: judge the SENDER
once, write the answer down, and apply it to everything that sender ever sent.

  label  one allowed source label fits all of this sender's mail. Applied to every unlabeled
         message from the address now, and remembered, so the next message is a deterministic hit.
  mixed  the same address serves several topics (a department list, a notification service).
         Remembered, and its unlabeled mail is judged message by message, each judged once.
  none   no allowed label fits. Remembered, so it is never asked again.

Additive like everything else here: labels are only added, nothing is archived or removed, and a
message that already carries a topic label is never touched. A pass is idempotent, so it keeps no
receipts: the search itself excludes what is already labeled. It runs at most once per IDLE_HOURS
when there was nothing to do, and every tick while there is backlog, a few senders at a time.

Memory is per account, in the companion's sender-memory node, because the allowed
label set differs by account. Entries in the hand-written sender map always win over it.
"""
import datetime
import email
import imaplib
import json
import os
import re
from email.header import decode_header, make_header

import em_topic

imaplib._MAXLINE = 1000000

LOOK = 2500            # newest unlabeled messages examined per pass
SAMPLES = 8            # subjects shown to the model for one sender
MAX_SENDERS = 6        # sender-level model calls per pass
MAX_MESSAGES = 12      # message-level model calls per pass, for mixed senders
IDLE_HOURS = 6         # pause after a pass that found nothing to do
JUDGED_KEEP = 6000     # message ids remembered as already judged
UNLABELED = "has:nouserlabels -in:trash -in:spam"
_SYSTEM = {"Accounts", "Life/Receipt"}   # parent and type labels are never learned per sender


def memory_path(config_dir):
    import em_runtime
    return str(em_runtime.layout(config_dir).path("sender-memory"))


def load_memory(config_dir, slug):
    """This account's remembered verdicts: {"senders": {addr: {...}}, "judged": [...], "idle_until": ts}."""
    try:
        with open(memory_path(config_dir), encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, ValueError):
        doc = {}
    acct = (doc.get("accounts") or {}).get(slug) or {}
    return {"senders": dict(acct.get("senders") or {}), "judged": list(acct.get("judged") or []),
            "idle_until": acct.get("idle_until") or ""}


def save_memory(config_dir, slug, mem):
    path = memory_path(config_dir)
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, ValueError):
        doc = {}
    doc.setdefault("version", 1)
    doc.setdefault("accounts", {})[slug] = {
        "senders": dict(sorted(mem["senders"].items())),
        "judged": mem["judged"][-JUDGED_KEEP:], "idle_until": mem["idle_until"]}
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def _dec(value):
    try:
        return str(make_header(decode_header(value or "")))
    except Exception:
        return value or ""


def _quote(label):
    return '("' + label.replace("\\", "\\\\").replace('"', '\\"') + '")'


def _all_mail(M):
    _, lines = M.list()
    for ln in lines:
        if b"\\All" in ln:
            parts = ln.split(b'"')
            if len(parts) >= 2:
                return parts[-2].decode("latin-1")
    return "[Gmail]/All Mail"


def _search(M, query):
    M.literal = query.encode("utf-8")
    typ, data = M.uid("SEARCH", "CHARSET", "UTF-8", "X-GM-RAW")
    return data[0].split() if typ == "OK" and data and data[0] else []


def _headers(M, uids):
    out = []
    for i in range(0, len(uids), 200):
        _, resp = M.uid("FETCH", b",".join(uids[i:i + 200]),
                        "(X-GM-MSGID BODY.PEEK[HEADER.FIELDS (FROM SUBJECT LIST-ID DATE)])")
        for item in resp:
            if not isinstance(item, tuple):
                continue
            uid = re.search(rb"UID (\d+)", item[0])
            gm = re.search(rb"X-GM-MSGID (\d+)", item[0])
            msg = email.message_from_bytes(item[1])
            out.append({"uid": uid.group(1) if uid else b"", "gm": gm.group(1).decode() if gm else "",
                        "from": _dec(msg["From"]), "subject": _dec(msg["Subject"]),
                        "date": msg["Date"] or "", "list_id": msg["List-Id"] or ""})
    return out


def _add(M, uids, label):
    for i in range(0, len(uids), 200):
        M.uid("STORE", b",".join(uids[i:i + 200]), "+X-GM-LABELS", _quote(label))


def run(user, app_pw, slug, cfg, config_dir, call_sender, call_message, log, past=lambda: False, now=None):
    """One sweep pass for one account. Returns counts; never raises for mail it could not judge."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    mem = load_memory(config_dir, slug)
    if mem["idle_until"] and mem["idle_until"] > now.isoformat():
        return {"skipped": "idle"}
    allowed = set(cfg["allowed_labels"])
    types = {t.casefold() for t in cfg.get("type_labels", [])}
    sender_map = cfg["sender_map"]          # hand map plus what this account has learned (load_config)

    def mapped(addr):
        return ((sender_map.get("by_address") or {}).get(addr)
                or (sender_map.get("by_domain") or {}).get(addr.split("@")[-1]) or "")
    M = imaplib.IMAP4_SSL("imap.gmail.com", 993)
    M.login(user, app_pw)
    counts = {"senders_judged": 0, "labeled": 0, "mixed_judged": 0, "left": 0}
    try:
        M.select(_all_mail(M))
        uids = _search(M, UNLABELED)
        rows = _headers(M, sorted(uids, key=int, reverse=True)[:LOOK])
        by = {}
        for r in rows:
            by.setdefault(em_topic.sender_address(r["from"]), []).append(r)
        work = False
        # 1. senders already settled to one label (by the hand map or by memory): apply now.
        for addr, msgs in by.items():
            label = mapped(addr) if addr else ""
            if label and label in allowed and label.casefold() not in types and label not in _SYSTEM:
                _add(M, [m["uid"] for m in msgs], label)
                counts["labeled"] += len(msgs)
        # 2. unknown senders: one verdict each, most mail first.
        unknown = sorted((a for a in by if a and a not in mem["senders"] and not mapped(a)),
                         key=lambda a: -len(by[a]))
        for addr in unknown:
            if past() or counts["senders_judged"] >= MAX_SENDERS:
                work = True
                break
            msgs = by[addr]
            verdict = em_topic.judge_sender(addr, msgs[0]["from"], [m["subject"] for m in msgs[:SAMPLES]],
                                            cfg["taxonomy"], sorted(allowed), types, call_sender, log)
            if verdict["state"] == "failed":
                work = True
                continue
            counts["senders_judged"] += 1
            mem["senders"][addr] = {"v": verdict["state"], "label": verdict.get("label", ""),
                                    "at": now.date().isoformat()}
            if verdict["state"] == "label":
                every = _search(M, "from:%s %s" % (addr, UNLABELED))
                _add(M, every, verdict["label"])
                counts["labeled"] += len(every)
            if verdict["state"] == "mixed":
                work = True
        # 3. mixed senders: judge their unlabeled mail message by message, each message once.
        judged = set(mem["judged"])
        for addr, entry in mem["senders"].items():
            if entry.get("v") != "mixed" or addr not in by:
                continue
            for m in by[addr]:
                if m["gm"] in judged:
                    continue
                if past() or counts["mixed_judged"] >= MAX_MESSAGES:
                    work = True
                    break
                counts["mixed_judged"] += 1
                judged.add(m["gm"])
                mem["judged"].append(m["gm"])
                v = em_topic.judge({k: m[k] for k in ("from", "subject", "date", "list_id")}, cfg["taxonomy"],
                                   sender_map, sorted(allowed), call=call_message, log=log,
                                   type_labels=cfg.get("type_labels", []))
                for item in v.get("labels", []) if v.get("state") == "decided" else []:
                    _add(M, [m["uid"]], item["label"])
                    counts["labeled"] += 1
        counts["left"] = len(unknown) - counts["senders_judged"]
        mem["idle_until"] = "" if work else (now + datetime.timedelta(hours=IDLE_HOURS)).isoformat()
        save_memory(config_dir, slug, mem)
    finally:
        try:
            M.logout()
        except Exception:
            pass
    log("ACCOUNT %s: sweep senders_judged=%d labeled=%d mixed_judged=%d unknown_left=%d"
        % (slug, counts["senders_judged"], counts["labeled"], counts["mixed_judged"], counts["left"]))
    return counts
