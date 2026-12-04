"""Validate a kind's backlog.csv and its entry folders against kinds.json and the project config.

Used by `bm.py validate`, by `bm.py submit` (before writing a row) and by the BM exit gate.
"""
import os
import re
from datetime import datetime

import backlog
from config import CLOSURE, FINISHED

REASON = re.compile(r"^\*\*Motivo:\*\*\s*`([a-z-]+)`", re.M)


def _date(value):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value or ""):
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return None


def closure_reason(folder):
    """Reason code recorded in <folder>/closure.md, or None."""
    path = os.path.join(folder, CLOSURE)
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8", errors="replace") as fh:
        found = REASON.search(fh.read())
    return found.group(1) if found else ""


def check_row(project, kind, row, where):
    """Errors of one row's values (no disk access)."""
    errors = []
    title_col = project.title_col(kind)
    level = project.level(kind)
    refs_value = row.get("jira_reference", "")
    refs = [r.strip() for r in refs_value.split(",")]
    if refs_value != project.none and not all(project.tracker_re.match(r) for r in refs):
        errors.append("%s: jira_reference must be `%s` or comma-separated tracker refs: %r"
                      % (where, project.none, refs_value))
    title = row.get(title_col, "")
    if not title:
        errors.append("%s: %s is empty" % (where, title_col))
    elif not backlog.SLUG.fullmatch(title):
        errors.append("%s: %s must be a lowercase-hyphen slug: %r" % (where, title_col, title))
    for col in ("report_date", "last_update"):
        if _date(row.get(col)) is None:
            errors.append("%s: %s must be a valid YYYY-MM-DD date: %r" % (where, col, row.get(col)))
    rd, lu = _date(row.get("report_date")), _date(row.get("last_update"))
    if rd and lu and lu < rd:
        errors.append("%s: last_update %s is before report_date %s" % (where, row["last_update"], row["report_date"]))
    statuses = project.kinds[kind]["statuses"]
    if row.get("status") not in statuses:
        errors.append("%s: status %r not in %s" % (where, row.get("status"), statuses))
    value = row.get(level["column"], "")
    if not (value in level["values"] or (level["optional"] and value == "")):
        errors.append("%s: %s %r not in %s%s" % (where, level["column"], value, level["values"],
                                                 " or empty" if level["optional"] else ""))
    for col in ("awaiting_feedback", "technical_priority"):
        if row.get(col) not in ("yes", "no"):
            errors.append("%s: %s must be yes or no: %r" % (where, col, row.get(col)))
    if row.get("pr_status", "") not in [""] + project.pr_statuses():
        errors.append("%s: pr_status must be empty or one of %s: %r"
                      % (where, ", ".join(project.pr_statuses()), row.get("pr_status")))
    platforms = (row.get("platforms") or "").split()
    allowed = project.platforms()
    if not set(platforms) <= set(allowed) or len(platforms) != len(set(platforms)):
        errors.append("%s: platforms must be empty or a space-separated subset of %s: %r"
                      % (where, " ".join(allowed), row.get("platforms")))
    branch = row.get("branch") or ""
    if branch != branch.strip() or "  " in branch or "," in branch:
        errors.append("%s: branch must be space-separated names without commas or extra spaces: %r" % (where, branch))
    return errors


def _check_folders(project, kind, row, where):
    errors = []
    title = row.get(project.title_col(kind), "")
    if not title:
        return errors
    folders = backlog.find_folders(project.root(kind), title)
    if not folders:
        return ["%s: no folder `*_%s` in %s or %s/" % (where, title, project.root(kind), FINISHED)]
    if len(folders) > 1:
        errors.append("%s: more than one folder for %s: %s"
                      % (where, title, ", ".join(os.path.relpath(f, project.root(kind)) for f in folders)))
    folder = folders[0]
    prefix = backlog.folder_prefix(project, row.get("jira_reference"))
    if os.path.basename(folder) != "%s_%s" % (prefix, title):
        errors.append("%s: folder %s does not match jira_reference %r (expected %s_%s)"
                      % (where, os.path.basename(folder), row.get("jira_reference"), prefix, title))
    if row.get("status") == "closed":
        reason = closure_reason(folder)
        if reason is None:
            errors.append("%s: status closed needs %s in the entry folder" % (where, CLOSURE))
        elif reason not in project.close_reasons():
            errors.append("%s: %s reason %r not in %s" % (where, CLOSURE, reason, project.close_reasons()))
    return errors


def check(project, kind, rows=None, entry=None):
    """Errors for a kind's backlog (empty when valid). `rows` checks in-memory rows; `entry` limits to one title."""
    errors = []
    if rows is None:
        header, rows = backlog.read(project, kind)
        if not os.path.isfile(backlog.csv_path(project, kind)):
            return ["%s: file not found" % backlog.csv_path(project, kind)]
        if header != project.header(kind):
            return ["header must be exactly: %s (found: %s)" % (",".join(project.header(kind)), ",".join(header))]
    title_col = project.title_col(kind)
    seen = {}
    for n, row in enumerate(rows, start=2):
        title = row.get(title_col, "")
        if entry and title != entry:
            continue
        where = "row %d (%s)" % (n, title or "?")
        errors += check_row(project, kind, row, where)
        errors += _check_folders(project, kind, row, where)
        if title in seen:
            errors.append("%s: duplicate %s, first seen at row %d" % (where, title_col, seen[title]))
        seen.setdefault(title, n)
    if entry:
        return errors
    titles = {r.get(title_col, "") for r in rows}
    root = project.root(kind)
    for base in (root, os.path.join(root, FINISHED)):
        if not os.path.isdir(base):
            continue
        for name in sorted(os.listdir(base)):
            if name.startswith(".") or name == FINISHED or not os.path.isdir(os.path.join(base, name)):
                continue
            if backlog.title_of(project, name) not in titles:
                errors.append("folder %s has no row in backlog.csv" % os.path.relpath(os.path.join(base, name), root))
    return errors
