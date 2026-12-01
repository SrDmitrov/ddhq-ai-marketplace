"""SessionStart: shows the user the live board address (startup and resume) and, on startup only, runs a silent
sync that refreshes last_update from file dates and moves finished folders. Status changes and attention lines are
left to an explicit `sync` event."""
import sys

from _common import emit, project_for, read_event

import bm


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
    url = project.board_url()
    if url:
        emit({"systemMessage": "Backlog board: %s" % url})


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
