"""Monitoring (never prints, never blocks). PostToolUse Skill|Agent|SendMessage|AskUserQuestion in the main session,
SubagentStart/SubagentStop of backoffice-manager agents, SessionEnd."""
import json
import os
import re
import sys

from _common import KINDS, bm_kind, project_for, read_event

import bmlog
import transcript

AGENTS = {k["agent"] for k in KINDS.values()}
AGENT_ID = re.compile(r"agentId\W+([A-Za-z0-9]+)")
NEEDS = re.compile(r"^\s*Needs:", re.M)


def _bm_ids(project, event):
    run = bmlog.run_dir(project, event.get("session_id"), create=False)
    return {r.get("bm_id") or r.get("agent_id") for r in (bmlog.read_events(run) if run else [])
            if r.get("kind") in ("spawn", "bm.start")}


def post_tool(project, event):
    if event.get("agent_type"):
        return
    tool, inp = event.get("tool_name"), event.get("tool_input") or {}
    if tool == "Skill":
        name = inp.get("skill") or ""
        if name.endswith(("bug-handoff", "proposal-handoff")):
            bmlog.log(project, event, "skill.handoff", skill=name)
        elif name.split(":")[-1].startswith(("bug-", "proposal-", "backoffice-format")):
            bmlog.log(project, event, "skill.bm_only_misuse", skill=name)
    elif tool == "Agent" and inp.get("subagent_type") in AGENTS:
        response = event.get("tool_response")
        text = response if isinstance(response, str) else json.dumps(response, default=str)
        found = AGENT_ID.search(text or "")
        bmlog.log(project, event, "spawn", subagent_type=inp.get("subagent_type"), model=inp.get("model"),
                  effort=inp.get("effort"), prompt=bmlog.cap(inp.get("prompt") or "", 500),
                  bm_id=found.group(1) if found else None)
    elif tool == "SendMessage" and inp.get("to") in _bm_ids(project, event):
        bmlog.log(project, event, "send_message", create=False, to=inp.get("to"),
                  message=bmlog.cap(inp.get("message") or "", 2000))
    elif tool == "AskUserQuestion":
        bmlog.log(project, event, "ask_user", create=False, questions=bmlog.cap(inp.get("questions"), 2000))


def subagent(project, event):
    if not bm_kind(event.get("agent_type")):
        return
    if event.get("hook_event_name") == "SubagentStart":
        bmlog.log(project, event, "bm.start")
        return
    path = event.get("agent_transcript_path") or ""
    report = transcript.last_report(path) if os.path.isfile(path) else ""
    bmlog.log(project, event, "bm.stop", report=bmlog.cap(report, 4000), needs=bool(NEEDS.search(report)),
              stop_hook_active=event.get("stop_hook_active"))
    if path.endswith(".jsonl"):
        bmlog.archive(project, event, path, "bm/%s.jsonl" % event.get("agent_id"))


def main():
    event = read_event()
    project = project_for(event)
    if not project:
        return
    name = event.get("hook_event_name")
    if name == "PostToolUse":
        post_tool(project, event)
    elif name in ("SubagentStart", "SubagentStop"):
        subagent(project, event)
    elif name == "SessionEnd":
        bmlog.archive(project, event, event.get("transcript_path"), "main.jsonl")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
