#!/usr/bin/env python3
"""Readiness doctor for email-monitor: the configuration plus the runtime it needs on this machine.

It loads the companion through em_config (discovery, stamp, schema validation, defaults and the
cross-field checks), then probes what the schema cannot see: the companion's secret ignore rules,
the selected interpreter and its llmcall import, the draft settings and every DATA destination.
config_cli.py doctor reports the configuration alone; this adds the runtime. PASS or FAIL per
check; exit 0 = ready, 1 = not ready. Never prints a secret value.

Usage:
  python verify_config.py [--config-dir <dir>] [--python PATH] [--json]
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import em_config
import em_runtime
from em_lint_rules import draft_config

PASS, FAIL = "PASS", "FAIL"


def secret_ignore_ready(cfg):
    """Check effective repository ignore rules without creating secret files."""
    probes = ("secrets/__email_monitor_doctor_probe__", "__email_monitor_doctor_probe__.env",
              "__email_monitor_doctor_probe__.cred")
    try:
        result = subprocess.run(
            ["git", "-C", cfg, "-c", "core.excludesFile=" + os.devnull,
             "check-ignore", "--no-index", "--verbose", "-z", "--stdin"],
            input="\0".join(probes) + "\0", capture_output=True, text=True,
            encoding="utf-8", timeout=10, env=dict(os.environ, GIT_OPTIONAL_LOCKS="0"))
        if result.returncode != 0 or not result.stdout.endswith("\0"):
            return False
        fields = result.stdout[:-1].split("\0")
        if len(fields) != 4 * len(probes):
            return False
        matched = set()
        root = Path(cfg).resolve()
        for source, line, pattern, path in zip(*[iter(fields)] * 4):
            rule_file = (root / source).resolve()
            if (not rule_file.is_relative_to(root) or rule_file.name != ".gitignore"
                    or not line.isdigit() or not pattern or pattern.startswith("!")):
                return False
            matched.add(path)
        return matched == set(probes)
    except (OSError, UnicodeError, subprocess.SubprocessError):
        return False


def main():
    ap = argparse.ArgumentParser(description="Check that email-monitor is ready to run on this machine.")
    em_config.add_arguments(ap, ("python",))
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    results = []

    def check(name, ok, detail=""):
        results.append((name, bool(ok), detail))

    conf, root = None, None
    try:
        conf = em_config.load(a)
        root = conf.root
        check("configuration loads and validates", True, root)
    except em_config.ConfigProblem as error:
        check("configuration loads and validates", False, "%s: %s" % (type(error).__name__, error))

    if conf is not None:
        settings = conf.settings
        for name in ("taxonomy", "template_business", "template_dealer", "template_personal", "template_support"):
            present = conf.cfg.asset(name).is_file()
            results.append(("asset %s %s" % (name, "present" if present else "absent (optional)"), True, ""))
        if settings["topic_labeling"]["enabled"]:
            unconfigured = [a_["slug"] for a_ in settings["accounts"] if not a_["topic_labels"]]
            check("topic labeling inputs present (taxonomy asset and sender_map document)",
                  conf.asset_text("taxonomy") is not None and conf.sender_map is not None)
            results.append(("accounts without topic_labels: %d" % len(unconfigured), True, ""))
        check(".gitignore blocks secret path probes (secrets/* + *.env + *.cred)",
              secret_ignore_ready(root), "requires Git and effective, non-negated .gitignore rules")
        try:
            selected = em_runtime.runtime_config(settings, root)
            ready, detail = em_runtime.probe_interpreter(selected["python"])
            check("selected interpreter runtime and llmcall import", ready, detail)
        except Exception as error:
            check("runtime configuration", False, str(error))
        try:
            draft_config(settings["draft"])
            check("draft signature, language and style", True)
        except ValueError as error:
            check("draft signature, language and style", False, str(error))
        try:
            em_runtime.private_path(root)
            check("config in a Git companion outside the source tree", True)
            for name, path in em_runtime.storage_config(settings, root).items():
                check("DATA destination " + name, True, path)
        except Exception as error:
            check("DATA destinations", False, str(error))

    n_fail = sum(1 for _, ok, _ in results if not ok)
    report = {"status": "not_ready" if n_fail else "ready", "ready": not n_fail, "resolved_root": root,
              "checks": [{"name": name, "ok": ok, "detail": detail} for name, ok, detail in results],
              "daily_summary": {"enabled": bool(conf and conf.settings["daily_summary"]["enabled"]),
                                "delivery": "not_measured", "reconciliation": "manual"}}
    if a.json:
        print(json.dumps(report, ensure_ascii=False))
    else:
        for name, ok, detail in results:
            print("[%s] %s%s" % (PASS if ok else FAIL, name, " -> " + detail if detail else ""))
        print("NOT READY" if n_fail else "READY: configuration and runtime probes passed")
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())
