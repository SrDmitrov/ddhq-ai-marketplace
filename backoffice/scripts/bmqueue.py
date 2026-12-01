"""Queue of document events waiting for a BM agent: one JSON list per project, in the state folder.

Item lifecycle: queued (bm.py submit) -> dispatched (Stop hook) -> started (bm.py packet) -> done (exit gate).
Finished items older than KEEP_DAYS are pruned on every write.
"""
import json
import secrets
from datetime import datetime, timedelta, timezone

import backlog

KEEP_DAYS = 14
OPEN = ("queued", "dispatched", "started", "needs")


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _path(project):
    return project.state_path("queue.json")


def load(project):
    try:
        with open(_path(project), encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return []
    return data if isinstance(data, list) else []


def _save(project, items):
    cutoff = (datetime.now(timezone.utc) - timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%dT%H:%M:%S")
    items = [i for i in items if i.get("status") in OPEN or (i.get("updated") or "") >= cutoff]
    backlog.write_atomic(_path(project), json.dumps(items, indent=1, ensure_ascii=False) + "\n")


def add(project, kind, entry, event, fields):
    """Append a queued item and return it."""
    item = {"id": secrets.token_hex(4), "kind": kind, "entry": entry, "event": event, "fields": fields,
            "status": "queued", "session_id": None, "transcript": None, "created": now(), "updated": now()}
    with backlog.locked(project, ["queue"]):
        items = load(project)
        items.append(item)
        _save(project, items)
    return item


def update(project, fn):
    """Run fn(items) under the queue lock; it mutates items in place and returns a result, which is returned."""
    with backlog.locked(project, ["queue"]):
        items = load(project)
        result = fn(items)
        _save(project, items)
    return result


def open_for_entry(project, entry):
    return [i for i in load(project) if i.get("entry") == entry and i.get("status") in OPEN]


def touch(item, status):
    item["status"] = status
    item["updated"] = now()
