"""UserPromptSubmit (main session): when the prompt names an entry still in `created`, suggest the `picked` event.
Once per entry and session."""
import sys

from _common import KINDS, emit, project_for, read_event

import backlog
import bmlog

SKIP = ("<agent-message", "<task-notification>", "<command-name>", "<local-command")


def main():
    event = read_event()
    prompt = event.get("prompt") or ""
    if event.get("agent_type") or prompt.lstrip().startswith(SKIP):
        return
    project = project_for(event)
    if not project:
        return
    hits = backlog.match_text(prompt, backlog.entries(project), statuses=["created"])
    if not hits:
        return
    run = bmlog.run_dir(project, event.get("session_id"), create=False)
    done = {e for r in (bmlog.read_events(run) if run else []) if r.get("kind") == "nudge.picked"
            for e in r.get("entries", [])}
    hits = [e for e in hits if backlog.folder_label(e) not in done]
    if not hits:
        return
    bmlog.log(project, event, "nudge.picked", entries=[backlog.folder_label(e) for e in hits])
    emit({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": " ".join(
        "Backoffice: %s (%s) is still `created`. If the user is picking it up, submit `picked` with the %s skill."
        % (backlog.folder_label(e), e["type"], KINDS[e["type"]]["handoff_skill"]) for e in hits)}})


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
