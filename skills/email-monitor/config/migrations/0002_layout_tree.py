"""1 -> 2: the companion follows layout.json.

tree maps companion paths to parsed JSON. Mailbox state files move from data/state/<slug>.state.json
to data/mailboxes/<slug>.json, the summary and catch-up journals to data/summary.json and
data/catchup.json, and quality review findings to data/quality-reviews/ under lowercase names.
Contents are unchanged. settings /storage keeps only db: the state directory and the log now have
their places in the layout. Holds no real values.
"""
import posixpath

STATE = "data/state/"
REVIEWS = "data/quality-review/"
JOURNALS = {"summary.state.json": "data/summary.json", "catchup.state.json": "data/catchup.json"}


def migrate(tree, ctx):
    out = {}
    for rel, value in tree.items():
        name = posixpath.basename(rel)
        if rel.startswith(STATE) and name.endswith(".state.json"):
            rel = JOURNALS.get(name) or "data/mailboxes/" + name[:-len(".state.json")].lower() + ".json"
        elif rel.startswith(REVIEWS) and name.endswith(".json"):
            rel = "data/quality-reviews/" + name.lower()
        if rel in out:
            raise ValueError("two sources map to %s; rename one by hand, then rerun" % rel)
        out[rel] = value
    storage = (out.get("config/settings.json") or {}).get("storage")
    if isinstance(storage, dict):
        for key in ("state_dir", "log"):
            storage.pop(key, None)
    return out
