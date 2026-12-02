"""SubagentStop (backoffice-manager agents): check the report and the documents, then commit the agent's items.

The report is read from the agent's transcript (its last handback, else its last text), never from
last_assistant_message alone, which is empty when the agent reports through a tool.
A report with a `Needs:` line passes without committing: the main session answers and the same agent finishes.
"""
import os
import re
import sys

from _common import KINDS, PLUGIN_ROOT, bm_kind, emit, project_for, read_event

import backlog
import bm
import bmlog
import bmqueue
import transcript

NEEDS = re.compile(r"^\s*Needs:", re.M)


def main():
    event = read_event()
    kind = bm_kind(event.get("agent_type"))
    if not kind:
        return
    project = project_for(event)
    if not project:
        return
    agent_id = event.get("agent_id")
    mine = [i for i in bmqueue.load(project) if i.get("agent_id") == agent_id]
    items = [i for i in mine if i.get("status") in bmqueue.OPEN]
    path = event.get("agent_transcript_path") or ""
    report = (transcript.last_report(path) if os.path.isfile(path) else "") or \
        (event.get("last_assistant_message") or "").strip()

    problems = []
    if not mine:
        problems.append("You have not started your items. Run `python3 \"%s/scripts/bm.py\" packet <item ids "
                        "from your prompt>` and follow your procedure." % PLUGIN_ROOT)
    header = "BM %s: " % kind
    if not report.startswith(header):
        problems.append("Your report must start with `%s<events> · <entry folder>` (see the report format)." % header)
    needs = bool(NEEDS.search(report))
    if items and not needs:
        for item in items:
            found = backlog.locate(project, item["entry"])
            docs = KINDS[item["kind"]]["events"][item["event"]].get("docs") or []
            missing = [d for d in docs if not found or not os.path.isfile(os.path.join(found[1], d))]
            if missing:
                problems.append("Event %s expects %s in %s. Write it, or report the missing fact as `Needs:`."
                                % (item["event"], ", ".join(missing), item["entry"]))
    ids = [i["id"] for i in items]
    if problems:
        if event.get("stop_hook_active"):
            def give_up(queue_items):
                for item in queue_items:
                    if item["id"] in ids:
                        item["gave_up"] = True
            bmqueue.update(project, give_up)
            bmlog.log(project, event, "gate.giveup", items=ids, problems=problems)
        else:
            bmlog.log(project, event, "gate.block", items=ids, problems=problems)
            emit({"decision": "block", "reason": "\n".join(problems)})
        return
    if needs:
        def park(queue_items):
            for item in queue_items:
                if item["id"] in ids:
                    bmqueue.touch(item, "needs")
        bmqueue.update(project, park)
        bmlog.log(project, event, "gate.needs", items=ids)
        return
    if items:
        bmlog.log(project, event, "gate.commit", items=ids, lines=bm.commit(project, items))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
