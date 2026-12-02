"""Stop (main session): at the end of the turn, hand the queued document events to BM agents.

Blocks the stop with the exact Agent calls to make: one agent per entry, its items in submit order. The queue belongs
to no session: this session launches its own items now (its turn is over, so the BM digest includes the conclusion
that settled the phase) and another session's items once that session's transcript has been idle for IDLE_AFTER (its
turn is over too). The BM always digests the item's source transcript, whichever session launches it. Plan nudges
with no plan event submitted yet are repeated here once. A continuation (stop_hook_active) still dispatches items
queued during it, but repeats no nudge, so the hook cannot loop.

Items the stamp hook missed (no source transcript) get one: the project transcript that shows their `queued <id>`
line. Until one is found they are not launched; past bmqueue.ORPHAN_AFTER they count as stuck, for the user to
requeue (facts only) or drop.
"""
import os
import sys
import time
from datetime import timedelta

from _common import KINDS, emit, project_for, read_event
from plan_approved import message, update_nudges

import bmlog
import bmqueue

IDLE_AFTER = timedelta(minutes=10)


def _orphan(item):
    return item.get("status") == "queued" and not item.get("transcript") and not item.get("facts_only")


def _find_sources(folder, orphans):
    """{id: transcript path} for orphans whose `queued <id>` line appears in a transcript of this project folder."""
    if not orphans or not folder:
        return {}
    try:
        paths = [os.path.join(folder, n) for n in os.listdir(folder) if n.endswith(".jsonl")]
    except OSError:
        return {}
    oldest = time.time() - max(bmqueue.age(i) for i in orphans).total_seconds() - 60
    found = {}
    for path in paths:
        try:
            if os.path.getmtime(path) < oldest:
                continue
            with open(path, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError:
            continue
        for item in orphans:
            if item["id"] not in found and "queued " + item["id"] in text:
                found[item["id"]] = path
    return found


def _idle(path):
    try:
        return time.time() - os.path.getmtime(path) > IDLE_AFTER.total_seconds()
    except OSError:
        return True


def _ready(item, session):
    status = item.get("status")
    if status == "dispatched":
        if bmqueue.age(item) <= bmqueue.REDISPATCH_AFTER or item.get("attempts", 0) >= bmqueue.MAX_ATTEMPTS:
            return False
    elif status != "queued":
        return False
    if item.get("facts_only"):
        return True
    if not item.get("transcript"):
        return False
    return item.get("session_id") == session or _idle(item["transcript"])


def main():
    event = read_event()
    if event.get("agent_type"):
        return
    project = project_for(event)
    session = event.get("session_id")
    if not project or not session:
        return

    sources = _find_sources(os.path.dirname(event.get("transcript_path") or ""),
                            [i for i in bmqueue.load(project) if _orphan(i)])

    def take(items):
        picked = []
        for item in items:
            if item["id"] in sources and _orphan(item):
                item["transcript"] = sources[item["id"]]
                item["session_id"] = os.path.basename(sources[item["id"]])[:-len(".jsonl")]
            if not _ready(item, session):
                continue
            bmqueue.touch(item, "dispatched")
            item["attempts"] = item.get("attempts", 0) + 1
            item["dispatched_by"] = session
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
        text = ("Backoffice: hand the queued documentation events to background agents. Make exactly these calls, "
                "then end the turn with one short line:\n" + "\n".join(calls))
        if any(i.get("session_id") != session for i in picked):
            text += ("\nSome items come from another session's finished turn: launch them too. Their agents read that "
                     "session's conversation, not this one.")
        parts.append(text)
    if nudges:
        parts.append(message(nudges) + " If it is not, ignore this.")
    if not parts:
        return
    bmlog.log(project, event, "dispatch", items=[i["id"] for i in picked], nudges=[n["entry"] for n in nudges],
              foreign=[i["id"] for i in picked if i.get("session_id") != session])
    emit({"decision": "block", "reason": "\n\n".join(parts)})


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
