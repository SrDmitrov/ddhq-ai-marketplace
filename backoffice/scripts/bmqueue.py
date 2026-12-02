"""Queue of document events waiting for a BM agent: one JSON list per project, in the state folder.

The queue belongs to no session. An item records its source (session_id, transcript: the conversation that submitted
it, which the BM digests), never an owner: any session's Stop hook may launch it once the source turn is over.

Item lifecycle: queued (bm.py submit) -> dispatched (Stop hook) -> started (bm.py packet) -> done (exit gate).
`bm.py queue requeue|drop` (user-approved override) puts an item back to queued or closes it as dropped.
Finished items older than KEEP_DAYS are pruned on every write.
"""
import json
import secrets
from datetime import datetime, timedelta, timezone

import backlog

KEEP_DAYS = 14
OPEN = ("queued", "dispatched", "started", "needs")
REDISPATCH_AFTER = timedelta(minutes=10)  # a dispatched item not started by then is dispatched again
MAX_ATTEMPTS = 3                          # dispatches before an item counts as stuck
ORPHAN_AFTER = timedelta(minutes=10)      # a queued item still without a source conversation is stuck
STARTED_AFTER = timedelta(hours=1)        # a started item not finished by then is stuck
NEEDS_AFTER = timedelta(hours=4)          # a Needs: question unanswered by then is stuck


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


def age(item):
    """Time since the item's last change (a large value when the timestamp is unreadable)."""
    try:
        updated = datetime.strptime(item.get("updated", "")[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return timedelta(days=365)
    return datetime.now(timezone.utc) - updated


def stuck(item):
    """Why an open item can no longer finish without the user (a short reason), or None."""
    status, since = item.get("status"), age(item)
    if status == "queued" and not item.get("transcript") and not item.get("facts_only") and since > ORPHAN_AFTER:
        return "no source conversation found"
    if status == "dispatched" and item.get("attempts", 0) >= MAX_ATTEMPTS and since > REDISPATCH_AFTER:
        return "dispatched %d times, never started" % item["attempts"]
    if status == "started" and item.get("gave_up"):
        return "its agent stopped without finishing"
    if status == "started" and since > STARTED_AFTER:
        return "started, not finished after %s" % short(since)
    if status == "needs" and since > NEEDS_AFTER:
        return "Needs: question unanswered for %s" % short(since)
    return None


def short(delta):
    minutes = int(delta.total_seconds() // 60)
    return "%dm" % minutes if minutes < 120 else "%dh" % (minutes // 60) if minutes < 2880 else "%dd" % (minutes // 1440)
