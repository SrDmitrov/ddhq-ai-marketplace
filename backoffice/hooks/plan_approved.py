"""PostToolUse (ExitPlanMode, main session): when an approved plan concerns a backlog entry, suggest the plan event.

The entry is the one on the current branch, else the active entries the plan names. The event follows the entry's
status: `plan-approved` before implementation, `plan-changed` after. The nudge is also saved, and the Stop hook
repeats it if no plan event was submitted for that entry by the end of the turn (other hooks can end the turn early).
"""
import json
import subprocess
import sys

from _common import KINDS, emit, project_for, read_event

import backlog
import bmlog
import bmqueue

AFTER_PLAN = ("implementation", "qa", "merged")
SKIP = ("deployed", "closed")


def current_branch(project):
    try:
        out = subprocess.run(["git", "-C", project.checkout, "rev-parse", "--abbrev-ref", "HEAD"],
                             capture_output=True, text=True, timeout=5)
        return out.stdout.strip() if out.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def update_nudges(project, fn):
    """Run fn(nudges) on the saved nudges under a lock; fn mutates the list and returns a result."""
    path = project.state_path("nudges.json")
    with backlog.locked(project, ["nudges"]):
        try:
            with open(path, encoding="utf-8") as fh:
                saved = json.load(fh)
        except (OSError, ValueError):
            saved = []
        result = fn(saved)
        backlog.write_atomic(path, json.dumps(saved, indent=1) + "\n")
    return result


def main():
    event = read_event()
    if event.get("agent_type"):
        return
    project = project_for(event)
    if not project:
        return
    inp = event.get("tool_input") or {}
    response = event.get("tool_response") if isinstance(event.get("tool_response"), dict) else {}
    text = response.get("plan") or inp.get("plan") or ""
    plan_file = inp.get("planFilePath") or response.get("filePath") or ""
    active = [e for e in backlog.entries(project) if e["status"] not in SKIP and e["folder"]
              and "/_finished/" not in e["folder"]]
    hits = backlog.match_branch(current_branch(project), active) or backlog.match_text(text, active)
    if not hits:
        bmlog.log(project, event, "plan_approved.no_entry", plan_file=plan_file)
        return
    nudges = [{"session_id": event.get("session_id"), "entry": backlog.folder_label(e), "kind": e["type"],
               "event": "plan-changed" if e["status"] in AFTER_PLAN else "plan-approved", "plan_file": plan_file,
               "ts": bmqueue.now()} for e in hits]
    bmlog.log(project, event, "nudge.plan", nudges=nudges)

    def save(saved):
        saved[:] = [n for n in saved if n.get("session_id") != event.get("session_id")] + nudges
    update_nudges(project, save)
    emit({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": message(nudges)}})


def message(nudges):
    return " ".join("Backoffice: plan approved for %s (%s). If the plan is for that entry, submit `%s` with "
                    "plan_file=%s using the %s skill." % (n["entry"], n["kind"], n["event"], n["plan_file"],
                                                         KINDS[n["kind"]]["handoff_skill"]) for n in nudges)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
