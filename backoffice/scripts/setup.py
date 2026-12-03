#!/usr/bin/env python3
"""One-time project setup for the backoffice plugin (run through the `setup` skill).

  setup.py detect   print the proposed configuration as JSON, from git and an existing config or docs tree
  setup.py apply    read the final configuration (JSON) on stdin, then:
                    write .claude/backoffice.json (with the board port: kept once assigned, otherwise a random
                    free one in 8701-8799), create the kind folders and empty backlogs (or regenerate the
                    boards and validate an existing backlog), git-exclude the state and screenshot folders and settings.local.json,
                    and merge the background agents' permissions into .claude/settings.local.json

Everything lands in the main checkout, so a run from a worktree sets up the same tree the hooks use.
A re-run replaces the rules the previous configuration produced. bm.py calls need no rule: the plugin's guard hook
allows its exact commands.
Exit codes: 0 ok, 1 refused, 2 the settings file could not be written (the changes to make are printed instead).
"""
import collections
import csv
import json
import os
import random
import re
import socket
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import backlog  # noqa: E402
import check_backlog  # noqa: E402
from config import (CONFIG_NAME, DEFAULTS, LEGACY_SOURCES, PLUGIN_ROOT, ConfigError, Project, _git, _merge,  # noqa: E402
                    main_checkout)

MCP_TOOL = re.compile(r"^mcp__[A-Za-z0-9_.-]+__[A-Za-z0-9_.-]+$")
INTEGRATION = ("development", "develop", "dev")
RELEASE = ("master", "main", "production")
PROPOSAL_FOLDERS = ("features", "proposals")
SETTINGS_NAME = os.path.join(".claude", "settings.local.json")
BOARD_PORTS = range(8701, 8800)


class Refused(Exception):
    pass


def _load_json(path, what):
    """A JSON object from `path`, {} when the file is missing; Refused when it is not a JSON object."""
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except ValueError as e:
        raise Refused("%s is not valid JSON (%s); fix it and run setup again" % (path, e))
    if not isinstance(data, dict):
        raise Refused("%s must hold a JSON object (%s)" % (path, what))
    return data


def _load_settings(path):
    settings = _load_json(path, "Claude Code settings")
    perms = settings.get("permissions", {})
    if not isinstance(perms, dict) or not all(isinstance(perms.get(k, []), list)
                                              for k in ("allow", "additionalDirectories")):
        raise Refused("%s: permissions.allow and permissions.additionalDirectories must be lists" % path)
    return settings


# ---------- detect ----------

def _branch(checkout, remote, names):
    for name in names:
        for ref in (["refs/remotes/%s/%s" % (remote, name)] if remote else []) + ["refs/heads/%s" % name]:
            if _git(["show-ref", "--verify", "--quiet", ref], checkout) is not None:
                return name
    return None


def _backlog_rows(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return max(sum(1 for r in csv.reader(fh) if r) - 1, 0)


def detect(cwd):
    checkout = main_checkout(cwd)
    existing = _load_json(os.path.join(checkout, CONFIG_NAME), "backoffice configuration")
    cfg = _merge(DEFAULTS, existing)
    unknown = []
    legacy = cfg.pop("sources", None)
    if legacy is not None:
        tools = cfg["agent_tools"] + [t for s in legacy for t in LEGACY_SOURCES.get(s, [])]
        cfg["agent_tools"] = [t for i, t in enumerate(tools) if t not in tools[:i]]
        unknown.append("agent_tools")
    if not existing:
        cfg["project"] = os.path.basename(checkout)
        remotes = (_git(["remote"], checkout) or "").split()
        remote = "origin" if "origin" in remotes else (remotes[0] if remotes else "")
        head = _git(["symbolic-ref", "--short", "refs/remotes/%s/HEAD" % remote], checkout) if remote else None
        release = _branch(checkout, remote, RELEASE) or (head.split("/", 1)[1] if head and "/" in head else None)
        integration = _branch(checkout, remote, INTEGRATION) or release
        cfg["branches"] = {"integration": integration or "", "release": release or "", "remote": remote}
        if not release:
            unknown.append("branches")
        unknown += ["home_platform", "platforms", "agent_tools"]
    if "screenshots_dir" not in existing:
        unknown.append("screenshots_dir")
    if "folders" not in existing:
        docs = os.path.join(checkout, cfg["docs_root"])
        found = [f for f in PROPOSAL_FOLDERS if os.path.isdir(os.path.join(docs, f))]
        cfg["folders"] = {"bugs": "bugs", "proposals": found[0] if found else "features"}
    refs = _git(["for-each-ref", "--format=%(refname:short)", "refs/heads", "refs/remotes"], checkout) or ""
    keys = collections.Counter(m.group(1) for m in re.finditer(r"\b([A-Z][A-Z0-9]+)-\d+\b", refs))
    docs = os.path.join(checkout, cfg["docs_root"])
    backlogs = {}
    for kind, folder in cfg["folders"].items():
        csv_file = os.path.join(docs, folder, "backlog.csv")
        if os.path.isfile(csv_file):
            backlogs[kind] = _backlog_rows(csv_file)
    print(json.dumps({
        "checkout": checkout,
        "config_exists": bool(existing),
        "config": cfg,
        "unknown": unknown,
        "tracker_keys_in_branches": [k for k, _ in keys.most_common(5)],
        "existing_backlogs": backlogs,
        "languages": sorted(os.listdir(os.path.join(PLUGIN_ROOT, "templates"))),
    }, indent=2, ensure_ascii=False))
    return 0


# ---------- apply ----------

def _listening(port):
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def _board_port(cfg, old):
    """The project's board port: the configured one, else the previous configuration's, else a random free one in
    BOARD_PORTS. Assigned once, so the board URL of a project never changes."""
    for value in (cfg.get("board_port"), old.get("board_port")):
        if value:
            if not isinstance(value, int) or isinstance(value, bool) or not 1024 <= value <= 65535:
                raise Refused("board_port must be a port number between 1024 and 65535")
            return value
    free = [p for p in BOARD_PORTS if not _listening(p)]
    return random.choice(free or list(BOARD_PORTS))


def _check(cfg):
    folders = cfg.get("folders")
    folder_re = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
    if not isinstance(folders, dict):
        raise Refused('folders must map each kind to a folder name, e.g. {"bugs": "bugs", "proposals": "features"}')
    for kind in ("bugs", "proposals"):
        if not isinstance(folders.get(kind), str) or not folder_re.match(folders[kind]):
            raise Refused("folders.%s must be one plain folder name" % kind)
    if folders["bugs"] == folders["proposals"]:
        raise Refused("bugs and proposals need different folders")
    paths = {}
    for key in ("docs_root", "state_dir", "screenshots_dir"):
        value = cfg[key]
        if not isinstance(value, str) or not value or os.path.isabs(value) or ".." in value.split("/"):
            raise Refused("%s must be a path inside the repository" % key)
        paths[key] = os.path.normpath(value)
    docs, state = paths["docs_root"], paths["state_dir"]
    if docs == state or state.startswith(docs + os.sep) or docs.startswith(state + os.sep):
        raise Refused("state_dir is git-excluded, so it must not overlap docs_root")
    shots = paths["screenshots_dir"]
    if shots == docs or shots.startswith(docs + os.sep) or docs.startswith(shots + os.sep):
        raise Refused("screenshots_dir holds screenshots until a BM files them, so it must not overlap docs_root")
    if not cfg["branches"].get("integration") or not cfg["branches"].get("release"):
        raise Refused("branches.integration and branches.release are required")
    try:
        re.compile(cfg["tracker"]["key_regex"])
    except (re.error, TypeError) as e:
        raise Refused("tracker.key_regex: %s" % e)
    if not os.path.isdir(os.path.join(PLUGIN_ROOT, "templates", str(cfg["language"]))):
        raise Refused("language %r has no templates" % cfg["language"])
    if "sources" in cfg:
        raise Refused("sources was replaced by agent_tools: list the MCP tool names instead")
    tools = cfg["agent_tools"]
    if not isinstance(tools, list) or not all(isinstance(t, str) and MCP_TOOL.match(t) for t in tools):
        raise Refused('agent_tools must list exact MCP tool names, e.g. ["mcp__atlassian__getJiraIssue"]')
    if not isinstance(cfg["platforms"], dict) or any(not isinstance(v, list) for v in cfg["platforms"].values()):
        raise Refused("platforms maps a CSV value to a list of plan names")


def _exclude(checkout, state_dir, screenshots_dir):
    """Keep the state folder, the screenshot folder and the personal settings file out of git."""
    common = _git(["rev-parse", "--path-format=absolute", "--git-common-dir"], checkout)
    if not common:
        return ["not a git repository: keep %s/ and %s out of version control yourself" % (state_dir, SETTINGS_NAME)]
    path = os.path.join(common, "info", "exclude")
    text = open(path, encoding="utf-8").read() if os.path.isfile(path) else ""
    wanted = ["/%s/" % d.strip("/") for d in (state_dir, screenshots_dir)]
    if _git(["check-ignore", "-q", SETTINGS_NAME], checkout) is None:
        wanted.append("/" + SETTINGS_NAME)
    new = [line for line in wanted if line not in text.splitlines()]
    if not new:
        return []
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(("" if not text or text.endswith("\n") else "\n") + "\n".join(new) + "\n")
    return ["%s added to .git/info/exclude" % ", ".join(new)]


def _grants(project):
    """(allow rules, additional directories) the background agents need. Edit rules also cover Write."""
    rules = ["Edit(/%s/**)" % project.root(kind) for kind in project.kinds] + project.agent_tools()
    return rules, [project.docs, project.state]


def _settings(path, settings, project, previous):
    """Merge this configuration's grants into `settings`, dropping those only the previous configuration needed.
    Returns the list of changes."""
    rules, dirs = _grants(project)
    old_rules, old_dirs = _grants(previous) if previous else ([], [])
    perms = settings.setdefault("permissions", {})
    changes = []
    for key, want, drop in (("allow", rules, old_rules), ("additionalDirectories", dirs, old_dirs)):
        current = perms.setdefault(key, [])
        for value in [v for v in current if v in drop and v not in want]:
            current.remove(value)
            changes.append("removed %s: %s" % (key, value))
        for value in [v for v in want if v not in current]:
            current.append(value)
            changes.append("added %s: %s" % (key, value))
    return changes


def apply(cwd, text):
    try:
        cfg = json.loads(text)
    except ValueError as e:
        raise Refused("configuration is not valid JSON: %s" % e)
    if not isinstance(cfg, dict):
        raise Refused("configuration must be a JSON object")
    cfg = _merge(DEFAULTS, cfg)
    _check(cfg)
    checkout = main_checkout(cwd)
    path = os.path.join(checkout, CONFIG_NAME)
    spath = os.path.join(checkout, SETTINGS_NAME)
    # Read and check everything before the first write.
    previous = None
    old = _load_json(path, "backoffice configuration")
    cfg["board_port"] = _board_port(cfg, old)
    if old:
        try:
            previous = Project(start=checkout)
        except (ConfigError, ValueError, re.error):
            previous = None
    settings = _load_settings(spath)

    lines = []
    os.makedirs(os.path.dirname(path), exist_ok=True)
    backlog.write_atomic(path, json.dumps(cfg, indent=2, ensure_ascii=False) + "\n")
    lines.append("%s written; board at http://127.0.0.1:%d/" % (CONFIG_NAME, cfg["board_port"]))
    project = Project(start=checkout)
    for kind in project.kinds:
        rel = os.path.relpath(project.root(kind), checkout)
        with backlog.locked(project, [kind]):
            if os.path.isfile(backlog.csv_path(project, kind)):
                rows = backlog.read(project, kind)[1]
                lines.append("%s: existing backlog, %d rows" % (rel, len(rows)))
            else:
                backlog.write(project, kind, [])
                lines.append("%s: backlog.csv created" % rel)
        lines += ["  needs fixing: %s" % e for e in check_backlog.check(project, kind)]
        old = previous.root(kind) if previous else None
        if old and old != project.root(kind) and os.path.isdir(old) and os.listdir(old):
            lines.append("  warning: the previous folder %s still holds files; move them by hand if they belong "
                         "to %s" % (os.path.relpath(old, checkout), rel))
    lines += _exclude(checkout, cfg["state_dir"], cfg["screenshots_dir"])
    changes = _settings(spath, settings, project, previous)
    if not changes:
        lines.append("%s already has the permissions" % SETTINGS_NAME)
        print("\n".join(lines))
        return 0
    try:
        os.makedirs(os.path.dirname(spath), exist_ok=True)
        backlog.write_atomic(spath, json.dumps(settings, indent=2, ensure_ascii=False) + "\n")
    except OSError as e:
        lines.append("%s NOT written (%s). Make these changes in %s under \"permissions\" with Edit:"
                     % (SETTINGS_NAME, e.strerror, spath))
        print("\n".join(lines + ["  " + c for c in changes]))
        return 2
    lines.append("%s:" % SETTINGS_NAME)
    print("\n".join(lines + ["  " + c for c in changes]))
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv not in (["detect"], ["apply"]):
        print(__doc__.strip(), file=sys.stderr)
        return 1
    cwd = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    try:
        return detect(cwd) if argv[0] == "detect" else apply(cwd, sys.stdin.read())
    except (Refused, ConfigError, TimeoutError) as e:
        print("refused: %s" % e)
        return 1
    except OSError as e:
        print("refused: cannot write %s (%s). From a worktree with the sandbox on, run setup from the main "
              "checkout." % (e.filename or "a file", e.strerror))
        return 1


if __name__ == "__main__":
    sys.exit(main())
