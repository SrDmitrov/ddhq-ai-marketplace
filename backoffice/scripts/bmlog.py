"""Monitoring log: one run folder per main session under <state_dir>/logs/.

<run>/events.jsonl     append-only hook events
<run>/bm/<agent>.jsonl BM transcripts, copied at SubagentStop
<run>/main.jsonl       main transcript, copied at SessionEnd

Every function swallows its own errors: logging never changes a hook's behaviour.
"""
import glob
import json
import os
import shutil
from datetime import datetime, timezone

EVENTS = "events.jsonl"


def cap(value, limit=4000):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    return text if len(text) <= limit else text[:limit] + "...[truncated %d chars]" % (len(text) - limit)


def logs_root(project):
    return os.path.join(project.state, "logs")


def run_dir(project, session, create=True):
    try:
        if not session:
            return None
        base = logs_root(project)
        found = sorted(glob.glob(os.path.join(glob.escape(base), "*_" + glob.escape(session[:8]))))
        if found:
            return found[0]
        if not create:
            return None
        path = os.path.join(base, "%s_%s" % (datetime.now().strftime("%Y-%m-%d"), session[:8]))
        os.makedirs(path, exist_ok=True)
        return path
    except Exception:
        return None


def log(project, event, kind, create=True, **data):
    """Append {ts, kind, session_id, agent_id, agent_type, **data} to the session's events.jsonl."""
    try:
        run = run_dir(project, event.get("session_id"), create)
        if not run:
            return
        record = {"ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z", "kind": kind,
                  "session_id": event.get("session_id"), "agent_id": event.get("agent_id"),
                  "agent_type": event.get("agent_type")}
        record.update(data)
        with open(os.path.join(run, EVENTS), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
    except Exception:
        pass


def archive(project, event, src, dest_name):
    try:
        run = run_dir(project, event.get("session_id"), create=False)
        if run and src and os.path.isfile(src):
            dest = os.path.join(run, dest_name)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            shutil.copyfile(src, dest)
    except Exception:
        pass


def read_events(run):
    out = []
    try:
        with open(os.path.join(run, EVENTS), encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if isinstance(rec, dict):
                    out.append(rec)
    except OSError:
        pass
    return out
