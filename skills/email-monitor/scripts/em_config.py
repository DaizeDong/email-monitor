"""email-monitor's view of its configuration: skill_config.py loads and validates, this adapts.

    conf = em_config.load(args)        # args from a parser that called add_arguments()
    conf.root, conf.settings, conf.rules, conf.topic(slug, log)

`load` resolves the companion (--config-dir, EMAIL_MONITOR_CONFIG, an EMAIL_MONITOR_DATA_DIR ending
in data, the proven sibling email-monitor-config), refuses a stamp from another schema, validates
the documents against config.schema.json, applies --python and --db, fills defaults
and runs em_config_checks. Nothing falls back to this repository or the home directory.
"""
import argparse
import os

import skill_config as sc

ConfigProblem = sc.ConfigProblem
EXIT_SCHEDULED = sc.EXIT_SCHEDULED
OVERRIDES = ("python", "db")


class Loaded:
    def __init__(self, cfg):
        self.cfg = cfg
        self.root = str(cfg.root)
        self.settings = sc.thaw(cfg.get("settings"))
        # An unset style limit means "the profile's own cap", which the linter reads as absence.
        style = self.settings["draft"]["style"]
        self.settings["draft"]["style"] = {k: v for k, v in style.items() if v is not None}
        self.rules = sc.thaw(cfg.get("rules"))
        self.sender_map = sc.thaw(cfg.get("sender_map")) if cfg.get("sender_map") is not None else None

    def asset_text(self, asset_id):
        path = self.cfg.asset(asset_id)
        try:
            return path.read_text(encoding="utf-8-sig")
        except FileNotFoundError:
            return None

    def credential_resolver(self):
        """The companion's credential-resolver hook, or None when the owner supplies none."""
        path = self.cfg.asset("credential_resolver")
        return str(path) if path.is_file() else None

    def account(self, slug):
        return next((a for a in self.settings["accounts"] if a["slug"] == slug), None)


def add_arguments(ap, overrides=OVERRIDES):
    """--config-dir, the legacy --config, and the declared flags this entry point accepts."""
    ap.add_argument("--config-dir", default=argparse.SUPPRESS, help="the private companion root")
    ap.add_argument("--config", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    flags = {"python": "--python", "db": "--db"}
    for dest in overrides:
        ap.add_argument(flags[dest], dest=dest, default=argparse.SUPPRESS,
                        help="override settings %s for this run" % {"python": "/runtime/python"}.get(dest, "/storage/" + dest))


def config_dir(args):
    """The explicit root: --config-dir, or a legacy --config naming the root or a file in it."""
    explicit = getattr(args, "config_dir", None)
    legacy = getattr(args, "config", None)
    if explicit or not legacy:
        return explicit
    legacy = os.path.abspath(os.path.expanduser(legacy))
    return legacy if os.path.isdir(legacy) else os.path.dirname(legacy)


def load(args=None, *, root=None):
    cli = {k: v for k, v in vars(args or argparse.Namespace()).items() if k in OVERRIDES and v is not None}
    return Loaded(sc.load_config(__file__, cli=cli, config_dir=root or config_dir(args)))
