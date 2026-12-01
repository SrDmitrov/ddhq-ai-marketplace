"""SessionStart (startup only): silent sync. Refreshes last_update from file dates and moves finished folders.
Prints nothing; status changes and attention lines are left to an explicit `sync` event."""
import sys

from _common import project_for, read_event

import bm


def main():
    event = read_event()
    if event.get("source") not in (None, "startup"):
        return
    project = project_for(event)
    if project:
        bm.sync(project, list(project.kinds), quiet=True)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
