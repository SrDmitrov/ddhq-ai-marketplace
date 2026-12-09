"""Skill gate: an agent must load the how-to-use-adbmm skill before its first adbmm tool call.

PostToolUse Skill: when the skill is loaded, write a marker for this agent.
PreToolUse mcp__plugin_adbmm_adbmm__.*: deny the call if this agent has no marker.

An agent is the main session or one subagent (session_id + agent_id), so every worker
subagent loads the skill itself. Any error lets the call through (fail open).
"""

import json
import os
import sys
import tempfile
import time

SKILLS = {"adbmm:how-to-use-adbmm", "how-to-use-adbmm"}
MAX_AGE_S = 7 * 86400
DENY_REASON = (
    "Load the adbmm:how-to-use-adbmm skill with the Skill tool before any adbmm tool call, "
    "then retry this call. Every agent (main session or subagent) loads it once."
)


def marker_dir():
    base = os.environ.get("CLAUDE_PLUGIN_DATA") or os.path.join(tempfile.gettempdir(), "adbmm")
    return os.path.join(base, "skill-gate")


def marker_path(event):
    agent = event.get("agent_id") or "main"
    name = "%s__%s" % (event.get("session_id") or "unknown", agent)
    return os.path.join(marker_dir(), "".join(c if c.isalnum() or c in "-_" else "_" for c in name))


def prune(directory):
    cutoff = time.time() - MAX_AGE_S
    for name in os.listdir(directory):
        path = os.path.join(directory, name)
        if os.path.getmtime(path) < cutoff:
            os.remove(path)


def handle(event):
    """Return the hook's stdout payload (dict) or None."""
    event_name = event.get("hook_event_name")
    if event_name == "PostToolUse" and event.get("tool_name") == "Skill":
        if (event.get("tool_input") or {}).get("skill") in SKILLS:
            path = marker_path(event)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            prune(os.path.dirname(path))
            with open(path, "w"):
                pass
        return None
    if event_name == "PreToolUse" and os.path.exists(marker_path(event)):
        return None
    if event_name == "PreToolUse":
        return {"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": DENY_REASON,
        }}
    return None


def main():
    try:
        out = handle(json.load(sys.stdin))
    except Exception:
        return
    if out:
        print(json.dumps(out))


if __name__ == "__main__":
    main()
