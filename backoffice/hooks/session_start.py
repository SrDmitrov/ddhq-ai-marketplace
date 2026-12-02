"""SessionStart: shows the user the live board address and any stuck BM work (startup and resume) and, on startup
only, runs a silent sync that refreshes last_update from file dates and moves finished folders. Status changes and
attention lines are left to an explicit `sync` event."""
import sys

from _common import emit, project_for, read_event

import bm
import bmqueue


def main():
    event = read_event()
    source = event.get("source")
    if source not in (None, "startup", "resume"):
        return
    project = project_for(event)
    if not project:
        return
    if source != "resume":
        bm.sync(project, list(project.kinds), quiet=True)
    lines = []
    url = project.board_url()
    if url:
        lines.append("Backlog board: %s" % url)
    stuck = [i for i in bmqueue.load(project) if bmqueue.stuck(i)]
    if stuck:
        lines.append("Backoffice: %d stuck BM item(s) (%s). Ask Claude to show `bm.py queue`; requeue or drop them "
                     "on your order." % (len(stuck), ", ".join("%s %s" % (i["entry"], i["event"]) for i in stuck)))
    if lines:
        emit({"systemMessage": "\n".join(lines)})


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
