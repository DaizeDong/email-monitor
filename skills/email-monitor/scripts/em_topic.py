#!/usr/bin/env python3
"""Topic labeling kernel: decide what a message is about, and refuse to decide
when the evidence does not support it.

Stage 3 of the pipeline lives here first because it is the load bearing gate.
A model's self reported confidence is least reliable exactly where it has the
least information. Requiring it to quote a span that actually occurs in the
input is a far harder thing to fake than a number, and it is checkable by a
string operation rather than by trusting the model about itself.
"""
import re

_WS = re.compile(r"\s+")


def normalize_span(s):
    """Fold case and collapse whitespace so quoting differences in spacing do
    not defeat an otherwise genuine citation."""
    if not s:
        return ""
    return _WS.sub(" ", str(s)).strip().lower()


def _haystack(msg):
    return normalize_span("%s %s" % (msg.get("from", ""), msg.get("subject", "")))


def evidence_holds(evidence, msg):
    """True iff `evidence` occurs literally (modulo case and whitespace) in the
    message's sender or subject."""
    needle = normalize_span(evidence)
    if not needle:
        return False
    return needle in _haystack(msg)


def verify_labels(proposed, msg):
    """Partition proposed labels into those whose evidence checks out and those
    whose does not. Dropping is silent to the mailbox but never silent to the
    log: each dropped label carries why."""
    kept, dropped = [], []
    for item in proposed or []:
        ev = item.get("evidence")
        list_mapping = (item.get("source") == "map" and item.get("evidence_header") == "list_id"
                        and bool(normalize_span(ev)) and normalize_span(ev) == normalize_span(_list_identity(msg)))
        if evidence_holds(ev, msg) or list_mapping:
            kept.append(dict(item))
        else:
            d = dict(item)
            d["drop_reason"] = ("evidence span not found in From or Subject: %r"
                                % (ev if ev else "<empty>"))
            dropped.append(d)
    return kept, dropped


_ADDR = re.compile(r"<([^>]+)>")
_BARE = re.compile(r"([\w.\-+]+@[\w.\-]+)")


def sender_address(frm):
    """Extract the bare address from a From header value."""
    if not frm:
        return ""
    m = _ADDR.search(frm) or _BARE.search(frm)
    return (m.group(1) if m else "").strip().lower()


def _list_identity(msg):
    raw = msg.get("list_id") or ""
    m = _ADDR.search(raw)
    return (m.group(1) if m else raw).strip().lower()


def pregate(msg, sender_map):
    """Resolve a message deterministically, or decline.

    Order is address, then domain, then list identity: the most specific
    statement about a sender wins. Returns None rather than an empty list when
    nothing matches, so a caller cannot confuse "mapped to nothing" with
    "not mapped".
    """
    if not sender_map:
        return None
    addr = sender_address(msg.get("from"))
    if addr:
        label = (sender_map.get("by_address") or {}).get(addr)
        if label:
            return [{"label": label, "evidence": addr, "source": "map"}]
        domain = addr.split("@")[-1]
        label = (sender_map.get("by_domain") or {}).get(domain)
        if label:
            return [{"label": label, "evidence": domain, "source": "map"}]
    lid = _list_identity(msg)
    if lid:
        label = (sender_map.get("by_list_id") or {}).get(lid)
        if label:
            return [{"label": label, "evidence": lid, "source": "map", "evidence_header": "list_id"}]
    return None


PROMPT = """You label one email by topic. Sender and subject only, never a body.

STANDARD (the only standard; do not invent labels or reinterpret these):
%(taxonomy)s

ALLOWED LABELS (copy byte for byte; anything else is discarded):
%(allowed)s
%(known)s
MESSAGE
From: %(frm)s
Subject: %(subj)s
Date: %(date)s

RULES
- Judge THIS message from ITS OWN sender and subject. Never reason "this sender
  is usually X so this one is X".
- Omission over commission: a missing label costs nothing, a wrong label is the
  defect being fixed. When the evidence is not plain, return an empty list.
- For every label you propose you MUST quote an "evidence" span copied VERBATIM
  from the From or Subject above. Not a paraphrase, not a summary. A label whose
  evidence cannot be found in the input is discarded automatically.

Reply with JSON only:
{"labels": [{"label": "<one of the allowed labels>", "evidence": "<verbatim span>"}]}
An empty list is a valid and often correct answer.
"""


def build_prompt(msg, taxonomy, allowed_labels, known_source=None):
    known = ""
    if known_source:
        known = ("\nALREADY SETTLED, do not question it and do not repeat it: this message's source "
                 "label is %s. You are only deciding the labels listed below.\n" % known_source)
    return PROMPT % {
        "taxonomy": taxonomy or "(no taxonomy configured)",
        "allowed": "\n".join("- %s" % l for l in allowed_labels),
        "known": known,
        "frm": msg.get("from", ""),
        "subj": msg.get("subject", ""),
        "date": msg.get("date", ""),
    }


def _verdict(state, labels=None, dropped=None, reason=""):
    return {"state": state, "labels": labels or [], "dropped": dropped or [],
            "reason": reason}


# Labels that answer "what KIND of mail is this", as opposed to "who sent it".
# A sender-keyed rule can never settle these, so they always reach the model.
TYPE_LABELS = ("Receipt", "Promo")


def judge(msg, taxonomy, sender_map, allowed_labels, call=None, log=None,
          type_labels=TYPE_LABELS):
    """Decide a message's topic labels, or decline.

    The pre-gate contributes SOURCE labels only ("who sent this"). TYPE labels
    ("is this proof money already moved") are a property of the individual
    message, so a sender-keyed rule can never settle them: they always reach
    the model, even on a pre-gate hit. When the source is already known, the
    model is asked the smaller question of type labels only.

    Three states, because "the call broke" and "the model judged but did not
    clear the bar" need different responses from the operator even though both
    write nothing to the mailbox. A settled source label survives either way:
    "the source is settled but the model is unreachable" must not discard what
    the map already established.
    """
    mapped = pregate(msg, sender_map)
    source_kept, dropped = ([], [])
    type_names = {label.casefold() for label in type_labels}
    if mapped:
        allowed_set = set(allowed_labels)
        in_taxonomy, out_of_taxonomy = [], []
        for item in mapped:
            if item["label"].casefold() in type_names:
                d = dict(item)
                d["drop_reason"] = "TYPE labels require message judgment, not a sender rule"
                out_of_taxonomy.append(d)
            elif item["label"] in allowed_set:
                in_taxonomy.append(item)
            else:
                d = dict(item)
                d["drop_reason"] = "label not in the set this message was judged against"
                out_of_taxonomy.append(d)
        source_kept, ev_dropped = verify_labels(in_taxonomy, msg)
        dropped = out_of_taxonomy + ev_dropped

    known = source_kept[0]["label"] if source_kept else None
    askable = [l for l in allowed_labels if l.casefold() in type_names] if known else list(allowed_labels)

    # Nothing left for the model to decide: the source is settled and this account
    # has no type labels enabled.
    if known and not askable:
        return _verdict("decided", source_kept, dropped, "sender map")

    if call is None:
        # A settled source label is still a real answer; a missing transport must not
        # discard what the map already established.
        if source_kept:
            return _verdict("decided", source_kept, dropped, "sender map, no transport for type labels")
        return _verdict("failed", reason="no transport supplied")

    try:
        reply = call(prompt=build_prompt(msg, taxonomy, askable, known_source=known))
    except Exception as exc:                     # transport is allowed to fail
        if log:
            log("topic judge transport failed: %s" % exc)
        if source_kept:
            return _verdict("decided", source_kept, dropped,
                            "sender map; type labels unavailable: %s" % exc)
        return _verdict("failed", reason="transport error: %s" % exc)

    if not isinstance(reply, dict) or not isinstance(reply.get("labels"), list):
        if source_kept:
            return _verdict("decided", source_kept, dropped,
                            "sender map; type labels unavailable: unparseable reply")
        return _verdict("failed", reason="unparseable model reply")

    allowed = set(askable)
    proposed = []
    for item in reply["labels"]:
        if not isinstance(item, dict):
            continue
        label = item.get("label")
        if label not in allowed:
            dropped.append({"label": label, "evidence": item.get("evidence"), "source": "model",
                            "drop_reason": "label not in the set this message was judged against"})
            continue
        if any(k["label"] == label for k in source_kept):
            continue                      # the map already settled it
        proposed.append({"label": label, "evidence": item.get("evidence"), "source": "model"})

    model_kept, ev_dropped = verify_labels(proposed, msg)
    dropped.extend(ev_dropped)
    labels = source_kept + model_kept
    if labels:
        return _verdict("decided", labels, dropped,
                        "sender map + model" if source_kept and model_kept
                        else ("sender map" if source_kept else "model"))
    return _verdict("unsure", [], dropped, "no proposed label survived verification")


SENDER_PROMPT = """You decide what ONE email sender is, for topic labeling. From and subjects only, never a body.

STANDARD (the only standard; do not invent labels or reinterpret these):
%(taxonomy)s

ALLOWED LABELS (copy byte for byte; anything else is discarded):
%(allowed)s

SENDER: %(sender)s   (From: %(frm)s)
SUBJECTS of its mail (up to %(n)d):
%(subjects)s

Reply JSON only: {"verdict": "label" | "none" | "mixed", "label": "<one allowed label, or empty>"}
- label: ONE allowed label fits every message this sender sends, judged by who the sender is
  (the standard's source rule, marketing included). Prefer the specific sub-label to a parent.
- mixed: the same address serves several topics, so each message must be judged on its own.
- none: no allowed label fits, or the evidence is thin. A missing label costs nothing; a wrong one is the defect.
"""


def judge_sender(sender, frm, subjects, taxonomy, allowed_labels, type_labels, call, log=None):
    """One verdict for a whole sender: label, mixed, none, or failed (the call itself broke).

    The evidence for a label is the address, exactly as for a map hit, so it needs no quoted span.
    Parent and type labels are never settled by sender: they come back as none.
    """
    prompt = SENDER_PROMPT % {
        "taxonomy": taxonomy or "(no taxonomy configured)",
        "allowed": "\n".join("- %s" % l for l in allowed_labels), "sender": sender, "frm": frm,
        "n": len(subjects), "subjects": "\n".join("- %s" % s for s in subjects)}
    try:
        reply = call(prompt=prompt)
    except Exception as exc:
        if log:
            log("sender judge transport failed: %s" % exc)
        return {"state": "failed"}
    if not isinstance(reply, dict) or reply.get("verdict") not in ("label", "none", "mixed"):
        return {"state": "failed"}
    if reply["verdict"] == "label":
        label = reply.get("label")
        if (label in allowed_labels and "/" in label and label.casefold() not in
                {t.casefold() for t in type_labels}):
            return {"state": "label", "label": label}
        return {"state": "none"}
    return {"state": reply["verdict"]}


import json
import os

import em_runtime


def load_config(account_slug, log=None, config_dir=None):
    """Return the topic config for one account, or None if this machine has not
    been initialised for topic labeling. Resolver errors propagate.

    `type_labels` is OPTIONAL in `labels.json`, under the reserved top-level key
    `_type_labels` (never an account slug in practice). When absent, this falls
    back to the module default `TYPE_LABELS`, which is a public hardcoded guess
    at the private standard's spelling. If that guess does not land in this
    account's own allowed set, the type/source split R8 exists for is inert for
    it and the model is never asked the type question -- so this is logged
    rather than left to fail silently the way it did before R8.
    """
    config_dir = config_dir or em_runtime.companion_dir()
    if not config_dir:
        return None
    base = os.path.join(config_dir, "rules")
    tax_p = os.path.join(base, "taxonomy.md")
    map_p = os.path.join(base, "sender_map.json")
    lab_p = os.path.join(base, "labels.json")
    if not (os.path.isfile(tax_p) and os.path.isfile(map_p) and os.path.isfile(lab_p)):
        return None
    try:
        taxonomy = open(tax_p, encoding="utf-8").read()
        sender_map = json.load(open(map_p, encoding="utf-8"))
        labels = json.load(open(lab_p, encoding="utf-8"))
    except Exception:
        return None
    allowed = labels.get(account_slug)
    if not allowed:
        return None
    # What the sweep has learned about this account's senders. The hand-written map always wins.
    try:
        learned = json.load(open(os.path.join(base, "sender_learned.json"), encoding="utf-8"))
        learned = {a: v["label"] for a, v in (((learned.get("accounts") or {}).get(account_slug) or {})
                                              .get("senders") or {}).items()
                   if v.get("v") == "label" and v.get("label") in allowed}
    except (OSError, ValueError, KeyError, AttributeError):
        learned = {}
    sender_map = {**sender_map, "by_address": {**learned, **(sender_map.get("by_address") or {})}}
    type_labels = labels.get("_type_labels")
    if type_labels is None:
        type_labels = list(TYPE_LABELS)
        if log and not any(t in allowed for t in type_labels):
            log("ACCOUNT %s: type_labels falls back to the module default %r, but none of "
                "those labels are in this account's allowed_labels -- the type/source split "
                "is inert for it" % (account_slug, type_labels))
    return {"taxonomy": taxonomy, "sender_map": sender_map, "allowed_labels": allowed,
            "type_labels": type_labels}
