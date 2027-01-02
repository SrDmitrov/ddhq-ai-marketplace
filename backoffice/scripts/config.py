"""Plugin and project configuration: kinds.json (plugin) and .claude/backoffice.json (project).

The docs root always resolves to the main checkout, so worktree sessions and the main session share one tree.
"""
import json
import os
import re
import subprocess

PLUGIN_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_NAME = os.path.join(".claude", "backoffice.json")
FINISHED = "_finished"  # deployed entries
CLOSED = "_closed"  # closed entries (closure.md)
ARCHIVES = (FINISHED, CLOSED)
CHECKPOINT = ".backoffice.json"
CLOSURE = "closure.md"

DEFAULTS = {
    "project": "",
    "language": "es",
    "docs_root": "docs",
    "state_dir": ".backoffice",
    "tracker": {"name": "Jira", "key_regex": r"^[A-Z][A-Z0-9]*-\d+$", "none": "no_jira"},
    "branches": {"integration": "development", "release": "master", "remote": "origin"},
    "environments": {"production": "PRO", "development": "DEV"},
    "home_platform": "",
    "platforms": {},
    "agent_tools": [],
    "screenshots_dir": "screenshots",
    "finish_after_hours": 48,
    "stale_after_days": 7,
    "board_port": 0,
}
# `sources` (until 0.10.0) named fixed connectors; agent_tools replaced it. Old configurations still grant these.
LEGACY_SOURCES = {
    "jira": ["mcp__claude_ai_Atlassian_MCP__getAccessibleAtlassianResources",
             "mcp__claude_ai_Atlassian_MCP__getJiraIssue"],
    "m365": ["mcp__claude_ai_Microsoft_365__outlook_email_search",
             "mcp__claude_ai_Microsoft_365__read_resource"],
}


class ConfigError(Exception):
    pass


def _git(args, cwd):
    try:
        out = subprocess.run(["git"] + args, cwd=cwd, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() if out.returncode == 0 else None


def main_checkout(start):
    """Main checkout of the repository that contains `start` (worktrees resolve to it), or `start` outside git."""
    common = _git(["rev-parse", "--path-format=absolute", "--git-common-dir"], start)
    if common and os.path.basename(common) == ".git":
        return os.path.dirname(common)
    top = _git(["rev-parse", "--show-toplevel"], start)
    return top or os.path.abspath(start)


def start_dir(event=None):
    """Where to look for the project: CLAUDE_PROJECT_DIR, else the hook event's cwd, else the process cwd."""
    return os.environ.get("CLAUDE_PROJECT_DIR") or (event or {}).get("cwd") or os.getcwd()


def _merge(base, extra):
    out = dict(base)
    for key, value in (extra or {}).items():
        out[key] = _merge(base[key], value) if isinstance(value, dict) and isinstance(base.get(key), dict) else value
    return out


class Project:
    """Resolved configuration of one project."""

    def __init__(self, start=None, event=None, fast=False):
        """fast (hooks): look only in `start` and, for a linked worktree, its main checkout, so hooks stay cheap in
        projects that do not use the plugin. Otherwise (CLI) also try the git top level of `start`."""
        start = start or start_dir(event)
        path = os.path.join(start, CONFIG_NAME)
        if not os.path.isfile(path):
            if fast and not os.path.isfile(os.path.join(start, ".git")):
                raise ConfigError("no %s in %s" % (CONFIG_NAME, start))
            bases = [main_checkout(start)]
            if not fast:
                bases.insert(0, _git(["rev-parse", "--show-toplevel"], start) or start)
            path = next((os.path.join(b, CONFIG_NAME) for b in bases if os.path.isfile(os.path.join(b, CONFIG_NAME))),
                        None)
            if not path:
                raise ConfigError("no %s in %s or its repository" % (CONFIG_NAME, start))
        self.checkout = main_checkout(os.path.dirname(os.path.dirname(path)))
        with open(path, encoding="utf-8") as fh:
            self.cfg = _merge(DEFAULTS, json.load(fh))
        with open(os.path.join(PLUGIN_ROOT, "kinds.json"), encoding="utf-8") as fh:
            self.kinds_all = json.load(fh)
        self.kinds = {k: v for k, v in self.kinds_all.items() if isinstance(v, dict) and "events" in v}
        self.config_path = path
        self.docs = os.path.join(self.checkout, self.cfg["docs_root"])
        self.state = os.path.join(self.checkout, self.cfg["state_dir"])
        self.tracker_re = re.compile(self.cfg["tracker"]["key_regex"])
        self.none = self.cfg["tracker"]["none"]

    # Paths
    def root(self, kind):
        return os.path.join(self.docs, (self.cfg.get("folders") or {}).get(kind, kind))

    def state_path(self, *parts):
        path = os.path.join(self.state, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    def screenshot_dirs(self, cwds=()):
        """The `screenshots_dir` folders to collect screenshots from: under the main checkout and under the checkout
        of each given session cwd (a worktree session saves into its own)."""
        bases = [self.checkout] + [_git(["rev-parse", "--show-toplevel"], c) or c for c in cwds if c and os.path.isdir(c)]
        dirs = [os.path.realpath(os.path.join(b, self.cfg["screenshots_dir"])) for b in bases]
        return [d for i, d in enumerate(dirs) if d not in dirs[:i]]

    def template(self, name):
        return os.path.join(PLUGIN_ROOT, "templates", self.cfg["language"], name)

    def board_url(self):
        """Address of the live board, or None when setup assigned no `board_port`."""
        port = self.cfg.get("board_port")
        return "http://127.0.0.1:%d/" % int(port) if port else None

    # Kind data
    def header(self, kind):
        k = self.kinds[kind]
        return ["jira_reference", "report_date", "last_update", k["title_column"], "branch", k["level"]["column"],
                "status", "awaiting_feedback", "technical_priority", "platforms", "pr_status"]

    def title_col(self, kind):
        return self.kinds[kind]["title_column"]

    def level(self, kind):
        return self.kinds[kind]["level"]

    def event(self, kind, name):
        return self.kinds[kind]["events"].get(name)

    def platforms(self):
        return list(self.cfg["platforms"])

    def platform_names(self):
        """The platform names plans and feedback rounds use: the home platform first, then the configured ones."""
        names = [self.cfg["home_platform"]] + [n for v in self.cfg["platforms"].values() for n in v]
        return [n for i, n in enumerate(names) if n and n not in names[:i]]

    def agent_tools(self):
        """The MCP tools the BM agents may call (exact names): `agent_tools`, plus those of a legacy `sources` list."""
        tools = list(self.cfg["agent_tools"]) + [t for s in self.cfg.get("sources") or [] for t in LEGACY_SOURCES.get(s, [])]
        return [t for i, t in enumerate(tools) if t not in tools[:i]]

    def qa_skill(self):
        """The skill that designs and runs this repository's QA."""
        return "backoffice:qa-backend" if self.cfg["home_platform"] == "backend" else "backoffice:qa-frontend"

    def close_reasons(self):
        return self.kinds_all["close_reasons"]

    def pr_statuses(self):
        return self.kinds_all["pr_statuses"]

    def branch_ref(self, which):
        b = self.cfg["branches"]
        return "%s/%s" % (b["remote"], b[which]) if b.get("remote") else b[which]
