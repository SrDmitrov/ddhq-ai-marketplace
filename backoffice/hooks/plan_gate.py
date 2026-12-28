"""PreToolUse (ExitPlanMode, main session): deny a plan for a backlog entry that has no QA section.

The entry is matched as in plan_approved (current branch, else the active entries the plan names). Only plans before
implementation are checked; a `plan-changed` plan passes. Any heading that contains the word QA passes, including an
explicit opt-out (`## QA` followed by `none: <why>`).
"""
import re
import sys

from _common import emit, plan_entries, pre_tool, project_for, read_event

import backlog
import bmlog

AFTER_PLAN = ("implementation", "qa", "merged")
QA_HEADING = re.compile(r"^#{1,6}\s.*\bQA\b", re.M)


def plan_text(inp):
    text = inp.get("plan") or ""
    if text or not inp.get("planFilePath"):
        return text
    try:
        with open(inp["planFilePath"], encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return ""


def main():
    event = read_event()
    if event.get("agent_type"):
        return
    project = project_for(event)
    if not project:
        return
    text = plan_text(event.get("tool_input") or {})
    if not text or QA_HEADING.search(text):
        return
    hits = [e for e in plan_entries(project, text) if e["status"] not in AFTER_PLAN]
    if not hits:
        return
    names = ", ".join(backlog.folder_label(e) for e in hits)
    bmlog.log(project, event, "plan_gate.deny", entries=names)
    emit(pre_tool("deny", "Backoffice: this plan is for %s and has no QA section. Ask the user which QA they want "
                          "(full: QA with report; light: in-session checks recorded in qa/results.json; "
                          "none), then add a `## QA` section, designed with the %s skill: the type, when QA starts, "
                          "and the cases (flow, platform, expected result, who runs each: agent or user; in a backend "
                          "repository also frontend:<platform>). For no QA write `## QA` and `none: <why>`. If the "
                          "plan is not for that entry, add `## QA` with `none: not a backlog entry`."
                          % (names, project.qa_skill())))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
