"""Cross-field checks of the effective configuration, run by the loader after schema validation.

Each existed before the schema in verify_config.py or em_runtime.py; they read the frozen view and
return messages that name fields, never values.
"""
import re

RESERVED = re.compile(r"(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?", re.I)


def check_view(view):
    settings = view.get("settings") or {}
    problems = []
    seen = set()
    for account in settings.get("accounts") or ():
        slug = account.get("slug") or ""
        if slug in (".", "..") or RESERVED.fullmatch(slug):
            problems.append("config/settings.json /accounts/*/slug: not a portable state file name")
        elif slug.casefold() in seen:
            problems.append("config/settings.json /accounts/*/slug: two accounts share one state file name")
        seen.add(slug.casefold())
    runtime = settings.get("runtime") or {}
    classifier = settings.get("classifier") or {}
    topic = settings.get("topic_labeling") or {}
    if runtime.get("local_only") and (classifier.get("mode") == "agent" or topic.get("enabled")):
        problems.append("config/settings.json /runtime/local_only: installed llmcall offers no enforceable local "
                        "transport proof; set /classifier/mode heuristic and /topic_labeling/enabled false")
    type_names = {label.casefold() for label in topic.get("type_labels") or ()}
    sender_map = view.get("sender_map") or {}
    for bucket in ("by_address", "by_domain", "by_list_id"):
        if any(label.casefold() in type_names for label in (sender_map.get(bucket) or {}).values()):
            problems.append("config/sender_map.json /%s/*: a TYPE label needs judgment of each message and "
                            "cannot be settled by sender" % bucket)
    return problems
