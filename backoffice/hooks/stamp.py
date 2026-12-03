"""PostToolUse (Bash): log `bm.py submit`, `sync` and `queue` results, and give the items a submit just queued their
session, transcript and cwd (the cwd locates a worktree session's screenshots). The transcript path never passes through the model, so plugins that mask session ids
cannot break it.

Stamping keys on the `queued <id>` lines of the output, not on the command text: a submit run through a shell
variable (`python3 $BM submit`) or a loop must still be stamped. Only items still without a session are touched.
"""
import json
import re
import sys

from _common import project_for, read_event

import bmlog
import bmqueue

QUEUED = re.compile(r"\bqueued ([0-9a-f]{8})\b")
COMMAND = re.compile(r"bm\.py[\"']?\s+(submit|sync|queue)\b")


def main():
    event = read_event()
    response = event.get("tool_response")
    text = response.get("stdout", "") if isinstance(response, dict) else str(response or "")
    ids = set(QUEUED.findall(text))
    found = COMMAND.search((event.get("tool_input") or {}).get("command") or "")
    if not found and not ids:
        return
    project = project_for(event)
    if not project:
        return
    bmlog.log(project, event, found.group(1) if found else "submit", output=bmlog.cap(text, 3000),
              refused=text.startswith("refused"), queued=sorted(ids))
    if not ids:
        return

    def stamp(items):
        for item in items:
            if item["id"] in ids and not item.get("session_id"):
                item["session_id"] = event.get("session_id")
                item["transcript"] = event.get("transcript_path")
                item["cwd"] = event.get("cwd")
    bmqueue.update(project, stamp)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
