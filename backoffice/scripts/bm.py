#!/usr/bin/env python3
"""backoffice CLI: the only writer of backlog.csv, entry folders, closure.md and the event queue.

Main session:
  bm.py submit            read a BM HANDOFF packet on stdin, apply its row part, queue its document part
  bm.py sync [--quiet] [--kind K]   refresh last_update and pr_status, move finished folders, flag merges that skip QA
  bm.py qa-report ENTRY   validate ENTRY/qa/results.json and render ENTRY/qa_report.html
  bm.py validate [--kind K] [--entry TITLE]
  bm.py queue             list open BM work, with stuck items flagged
  bm.py queue requeue IDS | drop IDS [--note TEXT]   user override (the guard asks the user)
BM agent (queued items, one entry per agent):
  bm.py packet IDS | digest IDS | images IDS [--only 3,4] | evidence ID SRC STAGE/NAME | next-annex ID PLATFORM
  bm.py next-feedback ID PLATFORM

Exit 0 on success, 1 on a refused packet or validation errors, 2 on a configuration error.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import backlog  # noqa: E402
import bmqueue  # noqa: E402
import check_backlog  # noqa: E402
import pull_request  # noqa: E402
import qa_report  # noqa: E402
import transcript  # noqa: E402
from config import CHECKPOINT, CLOSED, CLOSURE, FINISHED, ConfigError, Project  # noqa: E402

FIELDS = ("kind", "entry", "new", "event", "refs", "severity", "priority", "report_date", "branch", "platforms",
          "reason", "note", "to", "with", "docs", "plan_file", "pr", "sources", "facts")
MULTILINE = ("facts", "note")
DOC_FIELDS = ("plan_file", "pr", "sources", "facts")
NONE_VALUES = ("", "none", "-")
IMAGE_EXT = (".png", ".jpg", ".jpeg")
QA_MERGED = {"implementation": "without QA: run QA, then submit merged",
             "qa": "while in QA: submit merged when QA is done"}
PR_HINTS = {"rc": "(changes requested): address them; submit plan-changed if they change the plan",
            "declined": "(closed without a merge): ask the user what happens to the entry"}


class Refused(Exception):
    """The packet or command cannot be applied; nothing was written."""


def today():
    return date.today().isoformat()


# ---------- packet ----------

def parse_packet(text):
    lines = (text or "").strip("\n").splitlines()
    if not lines or lines[0].strip() != "BM HANDOFF":
        raise Refused("the packet must start with the line `BM HANDOFF`")
    data, key = {}, None
    for line in lines[1:]:
        found = re.match(r"^([a-z_]+):[ \t]?(.*)$", line)
        if found and found.group(1) in FIELDS:
            key = found.group(1)
            if key in data:
                raise Refused("field `%s` appears twice" % key)
            data[key] = found.group(2)
        elif key in MULTILINE:
            data[key] += "\n" + line
        elif line.strip():
            raise Refused("unknown packet line: %r (fields: %s)" % (line, ", ".join(FIELDS)))
    return {k: v.strip() for k, v in data.items()}


# ---------- git (read-only) ----------

def git(project, *args):
    try:
        out = subprocess.run(["git", "-C", project.checkout] + list(args), capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout if out.returncode == 0 else None


def branch_exists(project, branch):
    remote = project.cfg["branches"].get("remote")
    refs = ["refs/heads/%s" % branch] + (["refs/remotes/%s/%s" % (remote, branch)] if remote else [])
    return any(git(project, "rev-parse", "--verify", "--quiet", ref) is not None for ref in refs)


def merged_into(project, which):
    """Branch names (without remote prefix) merged into the integration or release branch."""
    ref = project.branch_ref(which)
    remote = project.cfg["branches"].get("remote")
    out = git(project, "branch", "-r" if remote else "--list", "--merged", ref) or ""
    names = set()
    for line in out.splitlines():
        name = line.strip().lstrip("* ").split(" -> ")[0]
        if remote and name.startswith(remote + "/"):
            name = name[len(remote) + 1:]
        names.add(name)
    return names


def merged_by_log(project, which, branch):
    out = git(project, "log", project.branch_ref(which), "--oneline", "--fixed-strings", "--grep", branch)
    return bool(out and out.strip())


# ---------- helpers ----------

class Change:
    """Collects report lines for one command."""

    def __init__(self):
        self.lines = []

    def set(self, row, col, value, label=""):
        old = row.get(col, "")
        if old != value:
            row[col] = value
            self.lines.append("- %sbacklog: %s %s → %s" % (label + ": " if label else "", col, old or "''",
                                                         value or "''"))

    def note(self, text):
        self.lines.append("- " + text)


def platforms_value(project, raw):
    if raw.lower() in NONE_VALUES:
        return ""
    picked = [p for p in re.split(r"[\s,]+", raw) if p]
    allowed = project.platforms()
    unknown = [p for p in picked if p not in allowed]
    if unknown:
        raise Refused("unknown platforms %s (allowed: %s)" % (", ".join(unknown), ", ".join(allowed)))
    return " ".join(p for p in allowed if p in picked)


def feedback_platforms(project, raw):
    """The `with` field: the other platforms of a feedback round, in configuration order."""
    picked = [p for p in re.split(r"[\s,]+", raw) if p]
    allowed = project.platform_names()[1:]
    unknown = [p for p in picked if p not in allowed]
    if unknown or not picked:
        raise Refused("`with` names the other platforms of the exchange: one or more of %s" % ", ".join(allowed))
    return ", ".join(p for p in allowed if p in picked)


def refs_value(project, raw):
    refs = [r.strip() for r in raw.split(",") if r.strip()]
    if not refs or refs == [project.none]:
        return project.none
    bad = [r for r in refs if not project.tracker_re.match(r)]
    if bad:
        raise Refused("tracker refs %s do not match %s" % (", ".join(bad), project.cfg["tracker"]["key_regex"]))
    return ", ".join(refs)


def check_fields(ev, packet, row_level_empty=False):
    allowed = set(ev.get("fields", {}))
    if ev["type"] == "doc":
        allowed |= set(DOC_FIELDS)
    extra = sorted(set(packet) - allowed)
    if extra:
        raise Refused("fields not used by this event: %s" % ", ".join(extra))
    for name, rule in ev.get("fields", {}).items():
        if (rule == "required" or (rule == "required_if_empty" and row_level_empty)) and not packet.get(name):
            raise Refused("this event needs the field `%s`" % ("<level>" if name == "level" else name))


def validate_row(project, kind, row):
    errors = check_backlog.check_row(project, kind, row, "row %s" % row.get(project.title_col(kind)))
    if errors:
        raise Refused("the row would be invalid:\n" + "\n".join(errors))


def rewrite_links(project, old, new):
    """Replace whole-token occurrences of `old` with `new` in every .md file under the docs root."""
    pattern = re.compile(r"(?<![A-Za-z0-9_-])%s(?![A-Za-z0-9_-])" % re.escape(old))
    changed = 0
    for base, dirs, files in os.walk(project.docs):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for name in files:
            if not name.endswith(".md"):
                continue
            path = os.path.join(base, name)
            with open(path, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
            new_text = pattern.sub(new, text)
            if new_text != text:
                backlog.write_atomic(path, new_text)
                changed += 1
    return changed


def newest_mtime(folder):
    newest = 0.0
    for base, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for name in files:
            if name.startswith(".") or name == CHECKPOINT:
                continue
            newest = max(newest, os.path.getmtime(os.path.join(base, name)))
    return datetime.fromtimestamp(newest).date().isoformat() if newest else None


def older_than(day, hours):
    try:
        return datetime.strptime(day, "%Y-%m-%d") + timedelta(hours=hours) <= datetime.now()
    except ValueError:
        return False


# ---------- submit ----------

def submit(project, text):
    packet = parse_packet(text)
    kind = packet.pop("kind", "")
    if kind not in project.kinds:
        raise Refused("field `kind` must be one of: %s" % ", ".join(project.kinds))
    event = packet.pop("event", "") or ("new" if "new" in packet else "")
    ev = project.event(kind, event)
    if not ev:
        raise Refused("unknown %s event %r (events: %s)" % (kind, event, ", ".join(project.kinds[kind]["events"])))
    if ev["type"] == "sync":
        if packet:
            raise Refused("sync takes no other field")
        return sync(project, [kind])

    level_kind = kind
    if event == "reclassify":
        level_kind = packet.get("to", "")
        if level_kind not in project.kinds or level_kind == kind:
            raise Refused("field `to` must be the other kind")
    level_col = project.level(level_kind)["column"]
    for other in {project.level(k)["column"] for k in project.kinds} - {level_col}:
        if other in packet:
            raise Refused("this event uses `%s:`, not `%s:`" % (level_col, other))
    if level_col in packet:
        packet["level"] = packet.pop(level_col)

    if event == "new":
        name = packet.pop("new", "")
        if packet.pop("entry", None):
            raise Refused("event new takes `new: <ref>_<slug>`, not `entry:`")
        return submit_new(project, kind, ev, name, packet)
    name = packet.pop("entry", "")
    if packet.pop("new", None):
        raise Refused("`new:` is only for event new")
    if not name:
        raise Refused("field `entry` (folder name) is required")
    found = backlog.locate(project, name)
    if not found or found[0] != kind:
        raise Refused("no %s entry folder named %s" % (kind, name))
    if event == "rename":
        return submit_rename(project, kind, ev, name, found[1], packet)
    if event == "reclassify":
        return submit_reclassify(project, kind, ev, name, found[1], packet)
    return submit_event(project, kind, event, ev, name, found[1], packet)


def _load_row(project, kind, name):
    _, rows = backlog.read(project, kind)
    i = backlog.find_row(project, kind, rows, backlog.title_of(project, name))
    if i is None:
        raise Refused("%s has no row in %s/backlog.csv" % (name, kind))
    return rows, i


def submit_event(project, kind, event, ev, name, folder, packet):
    out = Change()
    pr_state = None
    if packet.get("pr"):
        if pull_request.parse_url(packet["pr"]) != packet["pr"]:
            raise Refused("`pr` must be a GitHub or Bitbucket pull request URL")
        try:
            pr_state = pull_request.status(packet["pr"])
        except pull_request.PrError as e:
            out.note("PR status not read (%s): pr_status stays until a sync reads it" % e)
    with backlog.locked(project, [kind]):
        rows, i = _load_row(project, kind, name)
        row = dict(rows[i])
        level_col = project.level(kind)["column"]
        check_fields(ev, packet, row_level_empty=not row.get(level_col))
        current = row["status"]
        if "from" in ev and current not in ev["from"]:
            raise Refused("%s is not allowed from status %s (allowed from: %s)"
                          % (event, current, ", ".join(ev["from"])))
        if event == "amend":
            docs = [d for d in re.split(r"[\s,]+", packet.get("docs", "")) if d]
            missing = [d for d in docs if not os.path.isfile(os.path.join(folder, d))]
            if missing:
                raise Refused("documents not in %s: %s" % (name, ", ".join(missing)))
            packet["docs"] = " ".join(docs)
        if "with" in packet:
            packet["with"] = feedback_platforms(project, packet["with"])
        status = ev.get("status_from", {}).get(current, ev.get("status", current))
        if "level" in packet:
            out.set(row, level_col, packet["level"])
        if "platforms" in packet:
            out.set(row, "platforms", platforms_value(project, packet["platforms"]))
        if "branch" in packet:
            branch = packet["branch"]
            if branch_exists(project, branch):
                out.set(row, "branch", branch)
                if event in ("plan-approved", "implementation-started"):
                    status = "implementation"
            elif event == "implementation-started":
                raise Refused("branch %s does not exist locally or on the remote" % branch)
            else:
                out.note("branch %s not found: status stays %s; submit implementation-started once it exists"
                         % (branch, status))
        for col, value in ev.get("set", {}).items():
            out.set(row, col, value)
        if pr_state:
            out.set(row, "pr_status", pr_state)
        out.set(row, "status", status)
        if event == "closed":
            reasons = project.close_reasons()
            if packet["reason"] not in reasons:
                raise Refused("reason must be one of: %s" % ", ".join(reasons))
        out.set(row, "last_update", today())
        validate_row(project, kind, row)
        if event == "closed":
            write_closure(project, folder, current, packet["reason"], packet.get("note", ""))
            out.note("%s/%s written (%s)" % (name, CLOSURE, packet["reason"]))
        rows[i] = row
        backlog.write(project, kind, rows)
    head = "%s · %s · %s" % (kind, name, event)
    if ev["type"] == "doc":
        item = bmqueue.add(project, kind, name, event, {k: v for k, v in packet.items() if k in DOC_FIELDS + ("docs", "with")})
        out.note("queued %s: the BM writes the documents at the end of the turn" % item["id"])
    return [head] + (out.lines or ["- no row change"])


def write_closure(project, folder, from_status, reason, note):
    with open(project.template(CLOSURE), encoding="utf-8") as fh:
        template = fh.read()
    with open(project.template("labels.json"), encoding="utf-8") as fh:
        labels = json.load(fh)
    text = template.format(date=today(), from_status=from_status, reason=reason,
                           reason_label=labels["close_reasons"].get(reason, reason),
                           note=note.strip() or labels["no_note"])
    backlog.write_atomic(os.path.join(folder, CLOSURE), text)


def submit_new(project, kind, ev, name, packet):
    check_fields(ev, packet, row_level_empty=True)
    if "_" not in name:
        raise Refused("`new:` must be <ref>_<slug> (e.g. %s_some-title)" % project.none)
    title = backlog.title_of(project, name)
    prefix = name[: len(name) - len(title) - 1]
    if not backlog.SLUG.fullmatch(title or ""):
        raise Refused("slug %r must be lowercase words joined by hyphens" % title)
    refs = refs_value(project, packet.get("refs") or prefix)
    if backlog.folder_prefix(project, refs) != prefix:
        raise Refused("folder prefix %s does not match refs %r (expected %s)"
                      % (prefix, refs, backlog.folder_prefix(project, refs)))
    report_date = packet.get("report_date") or today()
    out = Change()
    with backlog.locked(project, list(project.kinds)):
        for other in project.kinds:
            _, other_rows = backlog.read(project, other)
            if backlog.find_row(project, other, other_rows, title) is not None or \
                    backlog.find_folders(project.root(other), title):
                raise Refused("an entry with slug %s already exists in %s" % (title, other))
        _, rows = backlog.read(project, kind)
        row = {"jira_reference": refs, "report_date": report_date, "last_update": today(),
               project.title_col(kind): title, "branch": "", project.level(kind)["column"]: packet.get("level", ""),
               "status": "created", "awaiting_feedback": "no", "technical_priority": "no", "platforms": ""}
        validate_row(project, kind, row)
        folder = os.path.join(project.root(kind), name)
        os.makedirs(folder)
        rows.append(row)
        backlog.write(project, kind, rows)
    out.note("folder %s/%s created" % (kind, name))
    out.note("backlog: row added (status created, %s %s)" % (project.level(kind)["column"], row[project.level(kind)["column"]] or "''"))
    item = bmqueue.add(project, kind, name, "new", {k: v for k, v in packet.items() if k in DOC_FIELDS})
    out.note("queued %s: the BM writes the documents at the end of the turn" % item["id"])
    return ["%s · %s · new" % (kind, name)] + out.lines


def _refuse_if_busy(project, name):
    busy = bmqueue.open_for_entry(project, name)
    if busy:
        waiting = [i for i in busy if i.get("status") == "needs"]
        raise Refused("%s has open BM work (%s); retry after it finishes.%s If it is stuck, the user can requeue or "
                      "drop it: `bm.py queue`"
                      % (name, ", ".join("%s %s%s" % (i["id"], i["event"], " waiting on its Needs:" if i in waiting
                                                     else "") for i in busy),
                         " Answer a Needs: with SendMessage to the agent that asked; a new event does not close it."
                         if waiting else ""))


def submit_rename(project, kind, ev, name, folder, packet):
    check_fields(ev, packet)
    refs = refs_value(project, packet["refs"])
    title = backlog.title_of(project, name)
    new_name = "%s_%s" % (backlog.folder_prefix(project, refs), title)
    if new_name == name:
        raise Refused("%s already matches refs %s" % (name, refs))
    out = Change()
    with backlog.locked(project, [kind]):
        rows, i = _load_row(project, kind, name)
        row = dict(rows[i])
        target = os.path.join(os.path.dirname(folder), new_name)
        if os.path.exists(target):
            raise Refused("%s already exists" % target)
        out.set(row, "jira_reference", refs)
        out.set(row, "last_update", today())
        validate_row(project, kind, row)
        os.rename(folder, target)
        renamed = _rename_screenshots(target, _stem(project, name), _stem(project, new_name))
        rows[i] = row
        backlog.write(project, kind, rows)

        def follow(items):
            moved = [i for i in items if i.get("entry") == name and i.get("status") in bmqueue.OPEN]
            for item in moved:
                item["entry"] = new_name
            return len(moved)
        moved = bmqueue.update(project, follow)
    out.note("folder %s → %s" % (name, new_name))
    if moved:
        out.note("%d open BM item(s) now point to %s" % (moved, new_name))
    out.note("links updated in %d documents" % rewrite_links(project, name, new_name))
    if renamed:
        for old, new in renamed:
            rewrite_links(project, old, new)
        out.note("%d screenshot(s) renamed to %s_..." % (len(renamed), _stem(project, new_name)))
    return ["%s · %s · rename" % (kind, new_name)] + out.lines


def _stem(project, entry):
    """Screenshot name prefix of an entry: `<refs>_<title>`, or `<title>` while it has no tracker reference."""
    return backlog.title_of(project, entry) if entry.startswith(project.none + "_") else entry


def _rename_screenshots(folder, old, new):
    """Rename the images under evidences/ named `<old stem>_...` to `<new stem>_...`; return [(old, new)] file names."""
    done = []
    for base, dirs, files in os.walk(os.path.join(folder, "evidences")):
        for name in files:
            if name.startswith(old + "_") and name.lower().endswith(IMAGE_EXT):
                new_name = new + name[len(old):]
                if not os.path.exists(os.path.join(base, new_name)):
                    os.rename(os.path.join(base, name), os.path.join(base, new_name))
                    done.append((name, new_name))
    return done


def submit_reclassify(project, kind, ev, name, folder, packet):
    """Move a `created` entry to the other kind; the other kind's BM then rewrites description.md as for `new`."""
    to = packet.pop("to")
    check_fields(dict(ev, fields={k: v for k, v in ev["fields"].items() if k != "to"}), packet)
    if backlog.archived(folder):
        raise Refused("%s is in %s/; reclassify only active entries" % (name, os.path.basename(os.path.dirname(folder))))
    _refuse_if_busy(project, name)
    title = backlog.title_of(project, name)
    out = Change()
    with backlog.locked(project, [kind, to]):
        rows, i = _load_row(project, kind, name)
        row = rows[i]
        if row["status"] not in ev["from"]:
            raise Refused("reclassify is allowed only from %s; the entry is %s" % (", ".join(ev["from"]), row["status"]))
        _, to_rows = backlog.read(project, to)
        if backlog.find_row(project, to, to_rows, title) is not None or backlog.find_folders(project.root(to), title):
            raise Refused("%s already has an entry %s" % (to, title))
        status = row["status"]
        new_row = {"jira_reference": row["jira_reference"], "report_date": row["report_date"],
                   "last_update": today(), project.title_col(to): title, "branch": row["branch"],
                   project.level(to)["column"]: packet.get("level", ""), "status": status,
                   "awaiting_feedback": row["awaiting_feedback"], "technical_priority": row["technical_priority"],
                   "platforms": row["platforms"], "pr_status": row.get("pr_status", "")}
        validate_row(project, to, new_row)
        target = os.path.join(project.root(to), name)
        os.makedirs(project.root(to), exist_ok=True)
        os.rename(folder, target)
        del rows[i]
        backlog.write(project, kind, rows)
        to_rows.append(new_row)
        backlog.write(project, to, to_rows)
    out.note("folder moved to %s/%s; row moved to %s/backlog.csv (status %s → %s)"
             % (to, name, to, row["status"], status))
    changed = rewrite_links(project, "%s/%s" % (kind, name), "%s/%s" % (to, name))
    out.note("links updated in %d documents" % changed)
    item = bmqueue.add(project, to, name, "reclassify", {k: v for k, v in packet.items() if k in DOC_FIELDS})
    out.note("queued %s: the %s BM rewrites description.md at the end of the turn" % (item["id"], to))
    return ["%s → %s · %s · reclassify" % (kind, to, name)] + out.lines


# ---------- sync ----------

def _read_pr(url):
    try:
        return pull_request.status(url), None
    except pull_request.PrError as e:
        return None, str(e)
    except Exception as e:  # one PR's unexpected failure must never abort sync
        return None, "%s: %s" % (type(e).__name__, e)


def pr_refresh(project, kinds):
    """Read the PR of every unfinished entry whose pull-request.md links one not yet merged or declined, and write
    changes to pr_status. Returns (change lines, attention lines). The entry status is never changed."""
    targets = []
    for entry in backlog.entries(project, kinds):
        folder = entry["folder"]
        if not folder or backlog.archived(folder) or \
                entry["row"].get("pr_status") in pull_request.FINAL:
            continue
        url = pull_request.url_of(folder)
        if url:
            targets.append((entry, url))
    if not targets:
        return [], []
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(_read_pr, [url for _, url in targets]))
    out, attention = Change(), []
    for kind in kinds:
        mine = [(e, r) for (e, _), r in zip(targets, results) if e["type"] == kind]
        if not mine:
            continue
        with backlog.locked(project, [kind]):
            _, rows = backlog.read(project, kind)
            changed = False
            for entry, (value, error) in mine:
                label = backlog.folder_label(entry)
                if error:
                    attention.append("- attention: %s: PR status not read: %s" % (label, error))
                    continue
                i = backlog.find_row(project, kind, rows, entry["title"])
                if i is None or rows[i].get("pr_status", "") == value:
                    continue
                out.set(rows[i], "pr_status", value, label)
                changed = True
                hint = QA_MERGED.get(rows[i]["status"]) if value == "merged" else PR_HINTS.get(value)
                if hint:
                    attention.append("- attention: %s: PR %s %s" % (label, value, hint))
            if changed:
                backlog.write(project, kind, rows)
    return out.lines, attention


def sync(project, kinds, quiet=False):
    """Refresh last_update, move finished folders; report attention lines (merge status is never set from git).
    Not quiet: also refresh pr_status."""
    out = Change()
    attention = []
    if not quiet:
        out.lines, attention = pr_refresh(project, kinds)
    hours = project.cfg["finish_after_hours"]
    stale = project.cfg["stale_after_days"]
    integration = merged_into(project, "integration")
    release = merged_into(project, "release")
    for kind in kinds:
        with backlog.locked(project, [kind]):
            _, rows = backlog.read(project, kind)
            level_col = project.level(kind)["column"]
            for row in rows:
                title = row.get(project.title_col(kind), "")
                folder = backlog.find_folder(project.root(kind), title)
                label = os.path.basename(folder) if folder else title
                branches = (row.get("branch") or "").split()
                if folder:
                    newest = newest_mtime(folder)
                    if newest and newest > row["last_update"]:
                        out.set(row, "last_update", newest, label)
                in_int = bool(branches) and all(b in integration or merged_by_log(project, "integration", b)
                                                for b in branches)
                in_rel = bool(branches) and all(b in release or merged_by_log(project, "release", b) for b in branches)
                closed = row["status"] == "closed"
                has_closure = bool(folder) and os.path.isfile(os.path.join(folder, CLOSURE))
                archive = CLOSED if closed else FINISHED
                finished = bool(folder) and os.path.basename(os.path.dirname(folder)) == archive
                ready = (row["status"] == "deployed" and in_int and in_rel) or (closed and has_closure)
                moving = folder and not finished and ready and older_than(row["last_update"], hours)
                if moving:
                    target = os.path.join(project.root(kind), archive, os.path.basename(folder))
                    if os.path.exists(target):
                        attention.append("- attention: %s: already in %s/, not moved" % (label, archive))
                    else:
                        os.makedirs(os.path.dirname(target), exist_ok=True)
                        os.rename(folder, target)
                        out.lines.append("- %s: moved to %s/" % (label, archive))
                if quiet or finished:
                    continue
                if row["status"] == "deployed" and folder and not moving:
                    why = ("no branch recorded" if not branches
                           else "not merged into %s" % project.branch_ref("integration") if not in_int
                           else "not merged into %s" % project.branch_ref("release") if not in_rel
                           else "waits finish_after_hours (%sh) from last_update %s" % (hours, row["last_update"]))
                    attention.append("- attention: %s: deployed, not in %s/: %s" % (label, FINISHED, why))
                if closed and folder and not moving:
                    why = ("no %s" % CLOSURE if not has_closure
                           else "waits finish_after_hours (%sh) from last_update %s" % (hours, row["last_update"]))
                    attention.append("- attention: %s: closed, not in %s/: %s" % (label, CLOSED, why))
                if row["awaiting_feedback"] == "yes":
                    attention.append("- attention: %s: awaiting feedback" % label)
                if row["status"] == "created" and row["technical_priority"] == "yes":
                    attention.append("- attention: %s: technical priority, not picked" % label)
                if row["status"] == "created" and row.get(level_col) in ("critical", "high"):
                    attention.append("- attention: %s: new, %s %s" % (label, level_col, row[level_col]))
                if in_int and row["status"] in QA_MERGED:
                    attention.append("- attention: %s: merged into %s %s" % (label, project.branch_ref("integration"),
                                                                           QA_MERGED[row["status"]]))
                if row["status"] in project.kinds[kind]["active"] and older_than(row["last_update"], stale * 24):
                    attention.append("- attention: %s: stale in %s since %s" % (label, row["status"], row["last_update"]))
                if row["status"] == "merged":
                    attention.append("- attention: %s: %s" % (label, "merged into %s: deployed candidate"
                                                              % project.branch_ref("release") if in_rel
                                                              else "waiting for a release"))
            backlog.write(project, kind, rows)
    if quiet:
        return out.lines
    for item in bmqueue.load(project):
        why = item.get("kind") in kinds and bmqueue.stuck(item)
        if why:
            attention.append("- attention: %s: BM item %s (%s) stuck: %s; the user decides: `bm.py queue requeue|drop`"
                             % (item["entry"], item["id"], item["event"], why))
    return ["sync · %s" % ", ".join(kinds)] + (out.lines or ["- no change"]) + attention


# ---------- BM side: queued items ----------

def _group(project, ids):
    """Queue items for the given ids, all of one entry, in submit order."""
    by_id = {i["id"]: i for i in bmqueue.load(project)}
    missing = [x for x in ids if x not in by_id]
    if missing:
        raise Refused("unknown queue items: %s" % ", ".join(missing))
    group = sorted((by_id[x] for x in ids), key=lambda i: i["created"])
    if len({i["entry"] for i in group}) != 1:
        raise Refused("items belong to different entries; one agent works on one entry")
    return group


def _folder(project, item):
    found = backlog.locate(project, item["entry"])
    if not found:
        raise Refused("entry folder %s not found" % item["entry"])
    return found[1]


def _files(folder):
    out = []
    for base, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        out += [os.path.relpath(os.path.join(base, f), folder) for f in sorted(files) if not f.startswith(".")]
    return out


def _window(project, group, folder):
    """(transcript path, since) for the group: the newest stamped transcript, from the entry checkpoint on."""
    transcripts = [i["transcript"] for i in group if i.get("transcript")]
    if not transcripts:
        return None, None
    path = transcripts[-1]
    since = None
    try:
        with open(os.path.join(folder, CHECKPOINT), encoding="utf-8") as fh:
            checkpoint = json.load(fh)
        if checkpoint.get("transcript") == path:
            since = checkpoint.get("last_timestamp")
    except (OSError, ValueError):
        pass
    return path, since


def _workdir(project, ids):
    """Per-item scratch folder for digests and images, inside the git-excluded state folder."""
    path = os.path.join(project.state, "work", "bm-%s" % ids[0])
    os.makedirs(path, exist_ok=True)
    return path


def cmd_packet(project, ids):
    group = _group(project, ids)
    closed = [i for i in group if i["status"] not in bmqueue.OPEN]
    if closed:
        raise Refused("items already closed: %s; do not work on them"
                      % ", ".join("%s %s" % (i["id"], i["status"]) for i in closed))

    def start(items):
        for item in items:
            if item["id"] in ids and item["status"] in bmqueue.OPEN:
                bmqueue.touch(item, "started")
    bmqueue.update(project, start)
    first = group[0]
    kind = first["kind"]
    folder = _folder(project, first)
    _, rows = backlog.read(project, kind)
    i = backlog.find_row(project, kind, rows, backlog.title_of(project, first["entry"]))
    row = rows[i] if i is not None else {}
    level_col = project.level(kind)["column"]
    lines = ["entry: %s (%s)" % (first["entry"], kind),
             "folder: %s" % folder,
             "row: status %s · %s %s · platforms %s · branch %s"
             % (row.get("status", "?"), level_col, row.get(level_col) or "''", row.get("platforms") or "''",
                row.get("branch") or "''"),
             "home platform: %s" % project.cfg["home_platform"],
             "files: %s" % (", ".join(_files(folder)) or "none")]
    for item in group:
        ev = project.event(kind, item["event"])
        lines.append("event %s (item %s) · documents: %s"
                     % (item["event"], item["id"], ", ".join(ev.get("docs") or []) or "as the event needs"))
        for key in ("with", "plan_file", "pr", "sources", "docs", "facts"):
            value = item["fields"].get(key)
            if value:
                lines.append("  %s: %s" % (key, value.replace("\n", "\n    ")))
    transcript_path, since = _window(project, group, folder)
    shots = _screenshots(project, group, since)
    lines.append("screenshots: %s" % ("; ".join(shots) + " (file those the session took for this entry)" if shots
                                      else "none new"))
    lines.append("transcript: %s" % ("run `digest` (from %s)" % (since or "session start") if transcript_path
                                     else "none; work from the facts and sources only"))
    return lines


def _screenshots(project, group, since):
    """Images in the screenshot folders changed since the window start (all of them without one), oldest first."""
    start = None
    if since:
        try:
            start = datetime.fromisoformat(since.replace("Z", "+00:00")).timestamp()
        except ValueError:
            pass
    found = []
    for folder in project.screenshot_dirs([i.get("cwd") for i in group]):
        if os.path.isdir(folder):
            for name in os.listdir(folder):
                path = os.path.join(folder, name)
                if name.lower().endswith(IMAGE_EXT) and os.path.isfile(path) and \
                        (start is None or os.path.getmtime(path) >= start):
                    found.append((os.path.getmtime(path), path))
    return [p for _, p in sorted(found)]


def cmd_digest(project, ids):
    group = _group(project, ids)
    folder = _folder(project, group[0])
    path, since = _window(project, group, folder)
    if not path:
        raise Refused("no transcript recorded for these items; work from the facts and sources only")
    text, last_ts, omitted = transcript.digest(path, since=since)
    target = os.path.join(_workdir(project, ids), "digest.md")
    with open(target, "w", encoding="utf-8") as fh:
        fh.write(text)

    def remember(items):
        for item in items:
            if item["id"] in ids:
                item["digest"] = {"transcript": path, "last_timestamp": last_ts}
    bmqueue.update(project, remember)
    return ["digest: %s (%d KB, from %s%s)" % (target, len(text) // 1024 + 1, since or "session start",
                                              ", %d KB of older content omitted" % (omitted // 1024) if omitted else "")]


def cmd_images(project, ids, wanted):
    group = _group(project, ids)
    path, since = _window(project, group, _folder(project, group[0]))
    if not path:
        raise Refused("no transcript recorded for these items")
    found = transcript.images(path, os.path.join(_workdir(project, ids), "imgs"), since=since, wanted=wanted)
    return ["%d\t%s\t%s\t%d" % f for f in found] or ["no pasted images in the window"]


def cmd_evidence(project, item_id, src, name, replace):
    """Copy a file into evidences/<stage>/; a file from a screenshot folder is moved, so it is filed only once."""
    item = _group(project, [item_id])[0]
    folder = _folder(project, item)
    stages = project.kinds[item["kind"]]["evidence_stages"]
    stage, _, base = name.partition("/")
    if stage not in stages or not base:
        raise Refused("evidence name %r: give <stage>/<file>, stage one of %s (the stage of the document that links it)"
                      % (name, ", ".join(stages)))
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", base):
        raise Refused("evidence name %r: use letters, digits, dots, hyphens and underscores" % base)
    stem = _stem(project, item["entry"])
    if base.lower().endswith(IMAGE_EXT) and not base.startswith(stem + "_"):
        raise Refused("image name %r: name it %s_<screen>[_<state>]%s" % (base, stem, os.path.splitext(base)[1]))
    if not os.path.isfile(src):
        raise Refused("no file %s" % src)
    target = os.path.join(folder, "evidences", stage, base)
    if os.path.exists(target) and not replace:
        raise Refused("evidences/%s exists; pass --replace to overwrite it" % name)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    real = os.path.realpath(src)
    shot = any(os.path.dirname(real) == d for d in project.screenshot_dirs([item.get("cwd")]))
    (shutil.move if shot else shutil.copyfile)(src, target)
    return ["evidences/%s%s" % (name, " (moved from %s)" % src if shot else "")]


def cmd_next_annex(project, item_id, platform):
    folder = _folder(project, _group(project, [item_id])[0])
    names = project.platform_names()
    if platform != "main" and platform not in names:
        raise Refused("platform must be main or one of: %s" % ", ".join(names))
    stem = "plan-annex" if platform == "main" else "plan-%s-annex" % platform
    taken = [int(m.group(1)) for f in os.listdir(folder) for m in [re.fullmatch(re.escape(stem) + r"-(\d+)\.md", f)]
             if m]
    return ["%s-%d.md" % (stem, max(taken, default=0) + 1)]


def cmd_next_feedback(project, item_id, platform):
    """Next round file for `platform`: feedback/<date the item was submitted>/<platform>_<N>.md, N counted per
    platform across the whole entry."""
    item = _group(project, [item_id])[0]
    folder = _folder(project, item)
    names = project.platform_names()[1:]
    if platform not in names:
        raise Refused("platform must be one of: %s" % ", ".join(names))
    root = os.path.join(folder, "feedback")
    taken = [int(m.group(1)) for _, _, files in os.walk(root) for f in files
             for m in [re.fullmatch(re.escape(platform) + r"_(\d+)\.md", f)] if m]
    day = datetime.fromisoformat(item["created"].replace("Z", "+00:00")).astimezone().date().isoformat()
    return ["feedback/%s/%s_%d.md" % (day, platform, max(taken, default=0) + 1)]


def cmd_qa_report(project, entry):
    found = backlog.locate(project, entry)
    if not found:
        raise Refused("entry folder %s not found" % entry)
    try:
        return qa_report.render(found[1])
    except qa_report.QaError as e:
        raise Refused(e)


def commit(project, items):
    """Close finished items: entry checkpoint, last_update today, items done. Used by the exit gate."""
    lines = []
    for entry in sorted({i["entry"] for i in items}):
        group = [i for i in items if i["entry"] == entry]
        kind = group[0]["kind"]
        found = backlog.locate(project, entry)
        if not found:
            continue
        digests = [i["digest"] for i in group if i.get("digest")]
        if digests:
            backlog.write_atomic(os.path.join(found[1], CHECKPOINT), json.dumps(digests[-1]) + "\n")
        with backlog.locked(project, [kind]):
            _, rows = backlog.read(project, kind)
            i = backlog.find_row(project, kind, rows, backlog.title_of(project, entry))
            if i is not None and rows[i]["last_update"] != today():
                rows[i]["last_update"] = today()
                backlog.write(project, kind, rows)
        lines.append("%s: %s committed" % (entry, ", ".join(i["event"] for i in group)))
    done = {i["id"] for i in items}

    def close(queue_items):
        for item in queue_items:
            if item["id"] in done:
                bmqueue.touch(item, "done")
    bmqueue.update(project, close)
    return lines


# ---------- queue (main session) ----------

def cmd_queue(project, action, ids, note):
    """List open items, or apply the user's override: requeue (dispatch again) or drop (close without work)."""
    if action == "list":
        if ids:
            raise Refused("`queue` takes item ids only with requeue or drop")
        lines = []
        for item in bmqueue.load(project):
            if item.get("status") not in bmqueue.OPEN:
                continue
            why = bmqueue.stuck(item)
            source = (item.get("session_id") or "")[:8] or "none"
            lines.append("%s · %s/%s · %s · %s %s ago · source %s%s%s"
                         % (item["id"], item["kind"], item["entry"], item["event"], item["status"],
                            bmqueue.short(bmqueue.age(item)), source, " (facts only)" if item.get("facts_only") else "",
                            " · STUCK: " + why if why else ""))
        return lines or ["no open BM work"]
    if not ids:
        raise Refused("queue %s needs item ids" % action)

    def override(items):
        by_id = {i["id"]: i for i in items}
        missing = [x for x in ids if x not in by_id]
        if missing:
            raise Refused("unknown queue items: %s" % ", ".join(missing))
        closed = [x for x in ids if by_id[x].get("status") not in bmqueue.OPEN]
        if closed:
            raise Refused("items already closed: %s" % ", ".join("%s %s" % (x, by_id[x]["status"]) for x in closed))
        lines = []
        for x in ids:
            item = by_id[x]
            for key in ("agent_id", "gave_up", "attempts"):
                item.pop(key, None)
            if action == "drop":
                item["note"] = note
                bmqueue.touch(item, "dropped")
                lines.append("dropped %s (%s %s)" % (x, item["entry"], item["event"]))
            else:
                item["facts_only"] = not item.get("transcript")
                bmqueue.touch(item, "queued")
                lines.append("requeued %s (%s %s): dispatched at the end of a turn%s"
                             % (x, item["entry"], item["event"],
                                ", from the facts only (no source conversation)" if item["facts_only"] else ""))
        return lines
    return bmqueue.update(project, override)


# ---------- CLI ----------

def main(argv=None):
    ap = argparse.ArgumentParser(prog="bm.py", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("submit", help="apply a BM HANDOFF packet read from stdin")
    sub.add_parser("packet", help="BM: show the queued items and start them").add_argument("ids", nargs="+")
    sub.add_parser("digest", help="BM: write the transcript digest for the items").add_argument("ids", nargs="+")
    p_img = sub.add_parser("images", help="BM: extract pasted images for the items")
    p_img.add_argument("ids", nargs="+")
    p_img.add_argument("--only", default="", help="comma-separated paste numbers")
    p_ev = sub.add_parser("evidence", help="BM: copy a file into evidences/<stage>/ (moved from a screenshot folder)")
    p_ev.add_argument("item")
    p_ev.add_argument("src")
    p_ev.add_argument("name", help="<stage>/<file name>")
    p_ev.add_argument("--replace", action="store_true")
    p_an = sub.add_parser("next-annex", help="BM: next free annex file name")
    p_an.add_argument("item")
    p_an.add_argument("platform", help="main or a platform plan name")
    p_fb = sub.add_parser("next-feedback", help="BM: next free feedback round file name")
    p_fb.add_argument("item")
    p_fb.add_argument("platform", help="the other platform of the exchange")
    sub.add_parser("qa-report", help="render <entry>/qa_report.html from <entry>/qa/results.json").add_argument("entry")
    p_q = sub.add_parser("queue", help="list open BM work; requeue or drop items (user override)")
    p_q.add_argument("action", nargs="?", default="list", choices=("list", "requeue", "drop"))
    p_q.add_argument("ids", nargs="*")
    p_q.add_argument("--note", default="", help="why the items are dropped")
    p_sync = sub.add_parser("sync", help="refresh dates, merges and _finished/, _closed/ moves")
    p_sync.add_argument("--kind", default="all")
    p_sync.add_argument("--quiet", action="store_true", help="dates and moves only, no output")
    p_val = sub.add_parser("validate", help="validate backlog.csv and entry folders")
    p_val.add_argument("--kind", default="all")
    p_val.add_argument("--entry", help="limit to one entry title (slug)")
    args = ap.parse_args(argv)
    try:
        project = Project()
        kinds = list(project.kinds) if getattr(args, "kind", "all") == "all" else [args.kind]
        if any(k not in project.kinds for k in kinds):
            raise Refused("unknown kind %s" % args.kind)
        if args.cmd == "submit":
            lines = submit(project, sys.stdin.read())
        elif args.cmd == "packet":
            lines = cmd_packet(project, args.ids)
        elif args.cmd == "digest":
            lines = cmd_digest(project, args.ids)
        elif args.cmd == "images":
            lines = cmd_images(project, args.ids, {int(n) for n in args.only.split(",") if n.strip().isdigit()})
        elif args.cmd == "evidence":
            lines = cmd_evidence(project, args.item, args.src, args.name, args.replace)
        elif args.cmd == "next-annex":
            lines = cmd_next_annex(project, args.item, args.platform)
        elif args.cmd == "next-feedback":
            lines = cmd_next_feedback(project, args.item, args.platform)
        elif args.cmd == "qa-report":
            lines = cmd_qa_report(project, args.entry)
        elif args.cmd == "queue":
            lines = cmd_queue(project, args.action, args.ids, args.note)
        elif args.cmd == "sync":
            lines = sync(project, kinds, quiet=args.quiet)
            if args.quiet:
                return 0
        else:
            errors = []
            for kind in kinds:
                errors += ["%s: %s" % (kind, e) for e in check_backlog.check(project, kind, entry=args.entry)]
            print("\n".join(errors) if errors else "valid")
            return 1 if errors else 0
    except ConfigError as e:
        print("config error: %s" % e, file=sys.stderr)
        return 2
    except (Refused, TimeoutError) as e:
        print("refused: %s" % e)
        return 1
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
