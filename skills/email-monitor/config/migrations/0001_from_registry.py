"""0 -> 1: the legacy registry and rule files become the documents and assets of config.schema.json.

tree maps companion paths to parsed JSON (or text for .md and .txt). Every key the schema has no
place for, including the `_note` style comments the legacy files carried, is copied with its JSON
pointer into docs/retired-config.json, so the owner loses nothing and the documents carry no
comments. The result writes every field, defaults included, so the owner's files show the whole
structure. Holds no real values.
"""
import os
import sys

RETIRED = "docs/retired-config.json"
TEMPLATES = ("business", "dealer", "personal", "support")
ACCOUNT_RENAMES = {"cred_path": "credential_ref", "display_zh": "display_name"}
SECTIONS = {
    "classifier": ("mode", "owner", "max_parallel"),
    "archive": ("enabled",),
    "daily_summary": ("enabled", "local_time"),
    "topic_labeling": ("enabled",),
    "quality_review": ("enabled",),
    "runtime": ("python", "local_only"),
    "storage": ("state_dir", "log", "db"),
}


def _escape(key):
    return str(key).replace("~", "~0").replace("/", "~1")


class Retired:
    def __init__(self):
        self.items = {}

    def add(self, source, pointer, value):
        self.items.setdefault(source, {})[pointer] = value

    def take(self, source, obj, keep, pointer=""):
        """obj restricted to `keep`; every other key is retired under pointer."""
        out = {}
        for key, value in (obj or {}).items():
            if key in keep:
                out[key] = value
            else:
                self.add(source, "%s/%s" % (pointer, _escape(key)), value)
        return out

    def notes(self, source, obj, pointer=""):
        """obj without its `_`-prefixed comment keys, which are retired."""
        return self.take(source, obj, [k for k in (obj or {}) if not str(k).startswith("_")], pointer)


def _skill():
    scripts = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "scripts")
    sys.path.insert(0, os.path.abspath(scripts))
    import skill_config
    return skill_config.Skill(__file__)


def migrate(tree, ctx):
    out = dict(tree)
    retired = Retired()
    registry = out.pop("registry.json", None) or {}
    labels = out.pop("rules/labels.json", None) or {}
    type_labels = labels.get("_type_labels")
    labels = retired.notes("rules/labels.json", {k: v for k, v in labels.items() if k != "_type_labels"})
    registry = retired.notes("registry.json", registry)
    settings = {}

    accounts = []
    for index, account in enumerate(registry.pop("accounts", []) or []):
        where = "/accounts/%d" % index
        account = retired.notes("registry.json", account, where)
        keep = ("slug", "user", "role", "cred_path", "display_zh", "monitored_folders", "label_scheme", "max_batch")
        account = retired.take("registry.json", account, keep, where)
        item = {ACCOUNT_RENAMES.get(k, k): v for k, v in account.items()}
        slug = item.get("slug")
        if slug in labels:
            item["topic_labels"] = labels.pop(slug)
        accounts.append(item)
    for slug, value in labels.items():
        retired.add("rules/labels.json", "/" + _escape(slug), value)
    settings["accounts"] = accounts

    for section, keep in SECTIONS.items():
        block = retired.notes("registry.json", registry.pop(section, None) or {}, "/" + section)
        settings[section] = retired.take("registry.json", block, keep, "/" + section)
    if type_labels is not None:
        settings["topic_labeling"]["type_labels"] = type_labels
    draft = retired.notes("registry.json", registry.pop("draft", None) or {}, "/draft")
    draft = retired.take("registry.json", draft, ("signature", "language", "style"), "/draft")
    if isinstance(draft.get("style"), dict):
        draft["style"] = retired.take("registry.json", draft["style"],
                                      ("max_lines", "max_sentences", "allow_markdown"), "/draft/style")
    settings["draft"] = draft
    for key, value in registry.items():
        retired.add("registry.json", "/" + _escape(key), value)

    rules = retired.notes("rules/merged.json", out.pop("rules/merged.json", None) or {})
    rules = retired.take("rules/merged.json", rules, ("vip", "permanent_noise", "sender_priority_overrides",
                                                      "discord_push_levels", "l1_threshold_default", "thresholds"))
    sender_map = None
    if "rules/sender_map.json" in out:
        sender_map = retired.notes("rules/sender_map.json", out.pop("rules/sender_map.json") or {})
        sender_map = retired.take("rules/sender_map.json", sender_map, ("by_address", "by_domain", "by_list_id"))

    skill = _skill()
    docs = {"settings": settings, "rules": rules}
    if sender_map is not None:
        docs["sender_map"] = sender_map
    for doc, value in docs.items():
        skill.fill(skill.schema["properties"][doc], value)
        out[skill.doc_pattern(doc)] = value

    if "rules/taxonomy.md" in out:
        out["config/taxonomy.md"] = out.pop("rules/taxonomy.md")
    for name in TEMPLATES:
        source = "templates/%s.txt" % name
        if source in out:
            out["config/templates/%s.txt" % name] = out.pop(source)
    if retired.items:
        out[RETIRED] = retired.items
    return out
