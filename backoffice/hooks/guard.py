"""PreToolUse (Write|Edit|Bash, Skill, mcp__*): keep each actor inside its lane.

- backoffice-manager agents: Write/Edit only inside the entry folders of the items they started with `bm.py packet`;
  Bash only for the BM subcommands of bm.py; MCP only for the tools setup enabled (`agent_tools`). Fails closed.
- Main session and other agents: backlog.csv and the queue are written by bm.py only (deny writes, reads pass);
  entry documents belong to the BM (ask); `<entry>/qa/...` (QA evidence and results.json) is free. Fails open.
- Exact bm.py calls (BM subcommands for agents; submit with a quoted heredoc, sync, validate, qa-report, queue for
  the main session) are allowed here, so projects need no Bash permission rule for them. `queue requeue|drop` is the
  user's override of stuck BM work: always asked, so only the user can approve it, never an agent or another session.
- Main-session skills (MAIN_SKILLS): denied to every subagent. Their output files (MAIN_FILES, directly in an entry
  folder) are free for the main session, asked for other agents, denied to backoffice-manager agents.
"""
import os
import re
import sys

from _common import PLUGIN_ROOT, bm_kind, emit, pre_tool, project_for, read_event

import backlog
import bmlog
import bmqueue
from config import ARCHIVES, CHECKPOINT, CLOSURE

BM_PY = r"^\s*(?:/usr/bin/)?python3?\s+[\"']?%s/scripts/bm\.py[\"']?\s+" % re.escape(PLUGIN_ROOT)
BM_BASH = re.compile(BM_PY + r"(packet|digest|images|evidence|next-annex|next-feedback|validate)\b([^;&|<>`$()\n]*)$")
MAIN_BASH = re.compile(BM_PY + r"(?:(?:sync|validate|qa-report)\b[^;&|<>`$()\n]*|queue(?:\s+list)?\s*)$")
OVERRIDE = re.compile(BM_PY + r"queue\s+(requeue|drop)\b[^;&|<>`$()\n]*$")
SUBMIT = re.compile(BM_PY + r"submit\s+<<\s*'([A-Za-z_]+)'\s*$")
MAIN_SKILLS = {"backoffice:jira-ticket"}
MAIN_FILES = {"jira-ticket.md"}
_SEG = r"[^;&|\n]*"  # rest of one simple command


def _write_re(name):
    """Shell writes that target the file `name` (a regex): redirect into it, in-place edit, tee into it, mv/rm of it,
    cp onto it. Reads (cat, head, `2>/dev/null`, cp/tee of it elsewhere) pass."""
    target = r"[\"']?[^\s;&|<>\"']*" + name + r"\b"
    return re.compile(
        r">>?\|?\s*" + target
        + r"|\b(?:sed|perl)\b" + _SEG + r"(?:\s-[A-Za-z]*i|--in-place)" + _SEG + name
        + r"|\b(?:sed|perl)\b" + _SEG + name + _SEG + r"(?:\s-[A-Za-z]*i|--in-place)"
        + r"|\b(?:tee|mv|rm|truncate)\s" + _SEG + name
        + r"|\bcp\s" + _SEG + name + r"[\"']?\s*(?:$|[;&|\n])")


CSV_WRITE = _write_re(r"backlog\.csv")
QUEUE_WRITE = _write_re(r"queue\.json")
QUEUE_REFUSAL = ("The BM queue is written by bm.py only. To see it run `bm.py queue`; a stuck item is the user's call: "
                 "tell them, and on their order run `bm.py queue requeue|drop <ids>`.")


def _inside(path, folder):
    return path == folder or path.startswith(folder + os.sep)


def _real(project, path):
    base = os.environ.get("CLAUDE_PROJECT_DIR") or project.checkout
    return os.path.realpath(os.path.join(base, path))


def bm_rules(event, kind, project):
    if project is None:
        return pre_tool("deny", "backoffice: no .claude/backoffice.json found for this project")
    tool, inp = event.get("tool_name"), event.get("tool_input") or {}
    agent_id = event.get("agent_id") or ""
    if (tool or "").startswith("mcp__"):
        if tool in project.agent_tools():
            return pre_tool("allow", "MCP tool enabled for the backoffice agents")
        return pre_tool("deny", "%s is not enabled for the backoffice agents (`agent_tools` in .claude/backoffice.json, "
                                "set by /backoffice:setup). Take the source from the digest or the transcript; "
                                "if it is in neither, record it as a gap." % tool)
    if tool == "Bash":
        found = BM_BASH.match(inp.get("command") or "")
        if not found:
            return pre_tool("deny", "backoffice-manager agents run only `python3 \"%s/scripts/bm.py\" "
                                    "packet|digest|images|evidence|next-annex|next-feedback|validate ...`, one command per call, "
                                    "with no pipes or redirections. Use Read, Glob and Grep to inspect files."
                            % PLUGIN_ROOT)
        if found.group(1) == "packet":
            ids = set(found.group(2).split())

            def bind(items):
                for item in items:
                    if item["id"] in ids:
                        item["agent_id"] = agent_id
            bmqueue.update(project, bind)
        return pre_tool("allow", "backoffice-manager command")
    path = _real(project, inp.get("file_path") or "")
    folders = []
    for item in bmqueue.load(project):
        if item.get("agent_id") == agent_id and item.get("status") in bmqueue.OPEN:
            found = backlog.locate(project, item["entry"])
            if found:
                folders.append(os.path.realpath(found[1]))
    if not folders:
        return pre_tool("deny", "Start your items first: run `bm.py packet <item ids from your prompt>`.")
    name = os.path.basename(path)
    if name in (CHECKPOINT, CLOSURE) or "/." in path:
        return pre_tool("deny", "%s is written by bm.py, not by agents." % name)
    if name in MAIN_FILES:
        return pre_tool("deny", "%s is written by a main-session skill, not by agents." % name)
    if any(_inside(path, f) for f in folders):
        return None
    return pre_tool("deny", "This agent may write only inside %s. An entry renamed while you work moves its "
                            "folder: write in the new one." % ", ".join(folders))


def _main_command(command):
    """True for a plain bm.py sync/validate/qa-report, or a submit whose quoted heredoc is the whole rest of the call."""
    if MAIN_BASH.match(command):
        return True
    lines = command.rstrip().split("\n")
    found = SUBMIT.match(lines[0])
    return bool(found and len(lines) > 1 and lines[-1].strip() == found.group(1)
                and all(line.strip() != found.group(1) for line in lines[1:-1]))


def main_rules(event, project):
    if project is None:
        return None
    tool, inp = event.get("tool_name"), event.get("tool_input") or {}
    if tool == "Bash":
        command = inp.get("command") or ""
        if _main_command(command):
            return pre_tool("allow", "backoffice bm.py command")
        if OVERRIDE.match(command):
            return pre_tool("ask", "Backoffice override of BM work: approve only if you asked for it.")
        if "bm.py" not in command and (("bmqueue" in command and re.search(r"\bpython", command))
                                    or QUEUE_WRITE.search(command)):
            return pre_tool("deny", QUEUE_REFUSAL)
        if "backlog.csv" in command and "bm.py" not in command and CSV_WRITE.search(command):
            return pre_tool("deny", "Writing backlog.csv is reserved to bm.py: submit the event with the backoffice "
                                    "bug-handoff or proposal-handoff skill. Reading it is allowed: use the Read tool "
                                    "or a command that does not write to it.")
        return None
    path = _real(project, inp.get("file_path") or "")
    if path == os.path.realpath(project.state_path("queue.json")):
        return pre_tool("deny", QUEUE_REFUSAL)
    for kind in project.kinds:
        root = os.path.realpath(project.root(kind))
        if not _inside(path, root) or path == root:
            continue
        rel = os.path.relpath(path, root)
        if rel == "backlog.csv":
            return pre_tool("deny", "%s/%s is generated by bm.py: submit the event with the backoffice %s skill."
                            % (kind, rel, "bug-handoff" if kind == "bugs" else "proposal-handoff"))
        parts = rel.split(os.sep)
        if parts[0] in ARCHIVES:  # _finished/<entry>/... and _closed/<entry>/... are entry folders too
            parts = parts[1:]
        main_file = len(parts) == 2 and parts[1] in MAIN_FILES and not event.get("agent_type")
        if parts[1:2] == ["qa"] or main_file:
            return None
        if os.sep in rel:
            return pre_tool("ask", "Entry documents are written by the backoffice manager. Approve only if the "
                                   "user asked for this edit; otherwise submit an event (e.g. `amend`).")
    return None


def main():
    event = read_event()
    if event.get("tool_name") == "Skill":
        if event.get("agent_type") and (event.get("tool_input") or {}).get("skill") in MAIN_SKILLS:
            emit(pre_tool("deny", "This skill runs in the main session only."))
        return
    kind = bm_kind(event.get("agent_type"))
    if not kind and (event.get("tool_name") or "").startswith("mcp__"):
        return  # MCP calls are checked for BM agents only
    project = project_for(event)
    if kind:
        try:
            decision = bm_rules(event, kind, project)
        except Exception as e:  # fail closed for agents
            decision = pre_tool("deny", "backoffice guard error: %s" % e)
    else:
        try:
            decision = main_rules(event, project)
        except Exception:
            decision = None
    if decision:
        if project and decision["hookSpecificOutput"]["permissionDecision"] != "allow":
            out = decision["hookSpecificOutput"]
            bmlog.log(project, event, "guard." + out["permissionDecision"], tool=event.get("tool_name"),
                      target=bmlog.cap((event.get("tool_input") or {}).get("file_path")
                                       or (event.get("tool_input") or {}).get("command") or "", 300),
                      reason=out["permissionDecisionReason"])
        emit(decision)


if __name__ == "__main__":
    main()
    sys.exit(0)
