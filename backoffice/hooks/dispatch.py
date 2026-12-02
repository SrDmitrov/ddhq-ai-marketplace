"""Stop (main session): at the end of the turn, hand this session's queued document events to BM agents.

Blocks the stop with the exact Agent calls to make: one agent per entry, its items in submit order. The turn's
transcript is complete by then, so the BM digest includes the conclusion that settled the phase. Plan nudges with no
plan event submitted yet are repeated here once. A continuation (stop_hook_active) still dispatches items queued
during it, but repeats no nudge, so the hook cannot loop.

Orphans (queued items the stamp hook missed, so with no session) are adopted here: with this session's transcript
when it shows the `queued <id>` line, so the submit happened here; otherwise only once stale, with no transcript,
since another session may still stamp it and the BM must not digest the wrong conversation.
"""
import sys
from datetime import datetime, timedelta, timezone

from _common import KINDS, emit, project_for, read_event
from plan_approved import message, update_nudges

import bmlog
import bmqueue

REDISPATCH_AFTER = timedelta(minutes=10)


def _stale(item):
    try:
        updated = datetime.strptime(item.get("updated", "")[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return True
    return datetime.now(timezone.utc) - updated > REDISPATCH_AFTER


def _orphan(item):
    return not item.get("session_id") and item.get("status") == "queued"


def _submitted_here(path, ids):
    """The ids whose `queued <id>` line appears in the transcript at path."""
    if not ids:
        return set()
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except (OSError, TypeError):
        return set()
    return {i for i in ids if "queued " + i in text}


def main():
    event = read_event()
    if event.get("agent_type"):
        return
    project = project_for(event)
    session = event.get("session_id")
    if not project or not session:
        return

    transcript_path = event.get("transcript_path")
    here = _submitted_here(transcript_path, {i["id"] for i in bmqueue.load(project) if _orphan(i)})

    def take(items):
        picked = []
        for item in items:
            if _orphan(item) and (item["id"] in here or _stale(item)):
                item["session_id"] = session
                item["transcript"] = transcript_path if item["id"] in here else None
            if item.get("session_id") != session:
                continue
            if item["status"] == "queued" or (item["status"] == "dispatched" and _stale(item)):
                bmqueue.touch(item, "dispatched")
                picked.append(dict(item))
        return picked
    picked = bmqueue.update(project, take)

    def pending(saved):
        mine = [n for n in saved if n.get("session_id") == session]
        saved[:] = [n for n in saved if n.get("session_id") != session]
        return mine
    nudges = update_nudges(project, pending)
    submitted = {(i["entry"], i["event"]) for i in bmqueue.load(project) if i.get("session_id") == session}
    nudges = [] if event.get("stop_hook_active") else [n for n in nudges if (n["entry"], n["event"]) not in submitted]

    calls = []
    for entry in sorted({i["entry"] for i in picked}):
        group = sorted((i for i in picked if i["entry"] == entry), key=lambda i: i["created"])
        kind = KINDS[group[0]["kind"]]
        events = [kind["events"][i["event"]] for i in group]
        model = "opus" if any(e.get("model") == "opus" for e in events) else "sonnet"
        effort = "high" if any(e.get("effort") == "high" for e in events) else "medium"
        calls.append('Agent(subagent_type: "%s", model: "%s", effort: "%s", description: "BM %s %s", '
                     'prompt: "BM HANDOFF\\nitems: %s")'
                     % (kind["agent"], model, effort, " ".join(i["event"] for i in group), entry,
                        " ".join(i["id"] for i in group)))
    parts = []
    if calls:
        parts.append("Backoffice: hand the documentation events of this turn to background agents. Make exactly "
                     "these calls, then end the turn with one short line:\n" + "\n".join(calls))
    if nudges:
        parts.append(message(nudges) + " If it is not, ignore this.")
    if not parts:
        return
    bmlog.log(project, event, "dispatch", items=[i["id"] for i in picked], nudges=[n["entry"] for n in nudges])
    emit({"decision": "block", "reason": "\n\n".join(parts)})


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
