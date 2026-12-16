"""Shared helpers for the backoffice hooks."""
import json
import os
import subprocess
import sys

PLUGIN_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(PLUGIN_ROOT, "scripts"))

from config import ConfigError, Project  # noqa: E402

import backlog  # noqa: E402

with open(os.path.join(PLUGIN_ROOT, "kinds.json"), encoding="utf-8") as _fh:
    KINDS = {k: v for k, v in json.load(_fh).items() if isinstance(v, dict) and "events" in v}


def read_event():
    return json.load(sys.stdin)


def project_for(event):
    """The project's configuration, or None when the project does not use the plugin."""
    try:
        return Project(event=event, fast=True)
    except (ConfigError, OSError, ValueError):
        return None


def bm_kind(agent_type):
    """Kind handled by a backoffice-manager agent type, or None for the main session and other agents."""
    for kind, data in KINDS.items():
        if agent_type and agent_type == data["agent"]:
            return kind
    return None


def emit(obj):
    print(json.dumps(obj, ensure_ascii=False))


def pre_tool(decision, reason):
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": decision,
                                   "permissionDecisionReason": reason}}


PLAN_SKIP = ("deployed", "closed")


def current_branch(project):
    try:
        out = subprocess.run(["git", "-C", project.checkout, "rev-parse", "--abbrev-ref", "HEAD"],
                             capture_output=True, text=True, timeout=5)
        return out.stdout.strip() if out.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def plan_entries(project, text):
    """Active entries a plan concerns: the one on the current branch, else those the plan text names."""
    active = [e for e in backlog.entries(project) if e["status"] not in PLAN_SKIP and e["folder"]
              and not backlog.archived(e["folder"])]
    return backlog.match_branch(current_branch(project), active) or backlog.match_text(text, active)
