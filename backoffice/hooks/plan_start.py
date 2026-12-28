"""PreToolUse (EnterPlanMode) and UserPromptSubmit in plan mode (main session): when planning starts for a backlog
entry still before its plan, remind the session that the diagnosis (bugs) or analysis (proposals) comes first and
needs the user's confirmation. Context only, never a denial. Once per entry and session.

The entry is the one on the current branch, else the entries this session's submits or the prompt name.
"""
import sys

from _common import KINDS, current_branch, emit, project_for, read_event

import backlog
import bmlog

BEFORE_PLAN = {"bugs": ("created", "diagnosis", "plan"), "proposals": ("created", "analysis")}
PHASE = {"bugs": ("diagnosis", "root cause, evidence, severity", "diagnosis-done"),
         "proposals": ("analysis", "scope, approach, impact, priority", "analysis-done")}
NUDGE = "nudge.plan_start"


def reminder(entry):
    kind = entry["type"]
    phase, parts, event = PHASE[kind]
    text = ("Backoffice: planning starts for %s (%s, `%s`). The %s comes first: present it to the user (%s) and get "
            "their confirmation, then submit `%s` with the %s skill if not done yet."
            % (backlog.folder_label(entry), kind, entry["status"], phase, parts, event, KINDS[kind]["handoff_skill"]))
    if kind == "bugs":
        text += " Submit `planning-started` only when the user asked to plan."
    text += " A %s submitted before the user confirmed it: tell the user" % phase
    return text + (", and on their word submit `back-to-diagnosis`." if entry["status"] == "plan" else ".")


def main():
    event = read_event()
    if event.get("agent_type"):
        return
    name = event.get("hook_event_name")
    if name == "UserPromptSubmit" and event.get("permission_mode") != "plan":
        return
    project = project_for(event)
    if not project:
        return
    active = [e for e in backlog.entries(project) if e["status"] in BEFORE_PLAN.get(e["type"], ())
              and e["folder"] and not backlog.archived(e["folder"])]
    if not active:
        return
    run = bmlog.run_dir(project, event.get("session_id"), create=False)
    records = bmlog.read_events(run) if run else []
    said = "\n".join(r.get("output") or "" for r in records if r.get("kind") == "submit")
    hits = backlog.match_branch(current_branch(project), active) or \
        backlog.match_text(said + "\n" + (event.get("prompt") or ""), active)
    done = {e for r in records if r.get("kind") == NUDGE for e in r.get("entries", [])}
    hits = [e for e in hits if backlog.folder_label(e) not in done]
    if not hits:
        return
    bmlog.log(project, event, NUDGE, entries=[backlog.folder_label(e) for e in hits])
    text = " ".join(reminder(e) for e in hits) + " Design the plan's QA with `%s`." % project.qa_skill()
    emit({"hookSpecificOutput": {"hookEventName": name, "additionalContext": text}})


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
