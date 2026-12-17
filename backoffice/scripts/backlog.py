"""Backlog CSV access: file locks, atomic writes, entry lookup and free-text matching."""
import contextlib
import csv
import fcntl
import glob
import os
import re
import tempfile
import time

from config import ARCHIVES

LOCK_TIMEOUT = 20
SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")


@contextlib.contextmanager
def locked(project, names):
    """Hold an exclusive lock per name (sorted, so two writers never deadlock). Raises TimeoutError."""
    handles = []
    try:
        for name in sorted(set(names)):
            fh = open(project.state_path("locks", name + ".lock"), "w")
            deadline = time.time() + LOCK_TIMEOUT
            while True:
                try:
                    fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.time() > deadline:
                        fh.close()
                        raise TimeoutError("%s is locked by another writer" % name)
                    time.sleep(0.1)
            handles.append(fh)
        yield
    finally:
        for fh in reversed(handles):
            fcntl.flock(fh, fcntl.LOCK_UN)
            fh.close()


def write_atomic(path, text):
    """Write through a temporary file in the same folder and rename it over `path`."""
    folder = os.path.dirname(path) or "."
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".tmp-", suffix=os.path.basename(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


# Columns added after v1, with the value old rows get.
ADDED_COLUMNS = {"technical_priority": "no", "pr_status": ""}


def csv_path(project, kind):
    return os.path.join(project.root(kind), "backlog.csv")


def read(project, kind):
    """(header, rows) of a kind's backlog.csv; rows are dicts. A missing file gives the expected header and no rows."""
    path = csv_path(project, kind)
    if not os.path.isfile(path):
        return project.header(kind), []
    with open(path, newline="", encoding="utf-8") as fh:
        records = [r for r in csv.reader(fh) if r]
    if not records:
        return project.header(kind), []
    header = records[0]
    rows = [dict(zip(header, r + [""] * (len(header) - len(r)))) for r in records[1:]]
    added = [c for c in ADDED_COLUMNS if c not in header]
    if added and [c for c in project.header(kind) if c not in added] == header:
        # Older CSV: fill the columns added since with their defaults; the next write persists them.
        for row in rows:
            row.update({c: ADDED_COLUMNS[c] for c in added})
        header = project.header(kind)
    return header, rows


def write(project, kind, rows):
    """Write rows with the kind's header, atomically. Call only while holding the kind's lock."""
    header = project.header(kind)
    lines = []

    class _Sink:
        def write(self, s):
            lines.append(s)

    writer = csv.writer(_Sink(), lineterminator="\n")
    writer.writerow(header)
    clean = [{col: row.get(col, "") for col in header} for row in rows]
    for row in clean:
        writer.writerow([row[col] for col in header])
    os.makedirs(project.root(kind), exist_ok=True)
    write_atomic(csv_path(project, kind), "".join(lines))


def split_refs(project, value):
    return [r.strip() for r in (value or "").split(",") if r.strip() and r.strip() != project.none]


def folder_prefix(project, refs_value):
    """Folder prefix for a jira_reference value: the placeholder, one ref, or EPSE-203-205 for several refs."""
    refs = split_refs(project, refs_value)
    if not refs:
        return project.none
    if len(refs) == 1:
        return refs[0]
    keys = {r.rsplit("-", 1)[0] for r in refs}
    if len(keys) == 1:
        return keys.pop() + "-" + "-".join(r.rsplit("-", 1)[1] for r in refs)
    return "-".join(refs)


def title_of(project, folder_name):
    """Slug part of an entry folder name (`no_jira_x` and `EPSE-1_x` both give `x`)."""
    if folder_name.startswith(project.none + "_"):
        return folder_name[len(project.none) + 1:]
    return folder_name.split("_", 1)[1] if "_" in folder_name else ""


def bases(root):
    """Directories that hold entry folders: the kind root and its archives (_finished/, _closed/)."""
    return [root] + [os.path.join(root, a) for a in ARCHIVES]


def archived(folder):
    """True when an entry folder sits in an archive (_finished/ or _closed/)."""
    return bool(folder) and os.path.basename(os.path.dirname(folder)) in ARCHIVES


def find_folders(root, title):
    """Every folder `*_<title>` in root and its archives (slugs have no underscore, so the match is exact)."""
    hits = []
    for base in bases(root):
        for path in sorted(glob.glob(os.path.join(glob.escape(base), "*_" + glob.escape(title)))):
            if os.path.isdir(path):
                hits.append(path)
    return hits


def find_folder(root, title):
    hits = find_folders(root, title)
    return hits[0] if hits else None


def locate(project, folder_name):
    """(kind, path) of an entry folder by name, searching every kind root and its archives. None if absent."""
    for kind in project.kinds:
        for base in bases(project.root(kind)):
            path = os.path.join(base, folder_name)
            if os.path.isdir(path):
                return kind, path
    return None


def find_row(project, kind, rows, title):
    for i, row in enumerate(rows):
        if row.get(project.title_col(kind)) == title:
            return i
    return None


def entries(project, kinds=None):
    """All backlog entries of the given kinds as dicts (type, root, title, refs, branches, status, row, folder)."""
    out = []
    for kind in kinds or project.kinds:
        root = project.root(kind)
        _, rows = read(project, kind)
        for row in rows:
            title = row.get(project.title_col(kind), "")
            if not title:
                continue
            out.append({
                "type": kind,
                "root": root,
                "title": title,
                "refs": split_refs(project, row.get("jira_reference")),
                "branches": (row.get("branch") or "").split(),
                "status": row.get("status", ""),
                "row": row,
                "folder": find_folder(root, title),
            })
    return out


def _token(value, extra=""):
    return r"(?<![A-Za-z0-9%s-])%s(?![A-Za-z0-9%s-])" % (extra, re.escape(value), extra)


def matches_text(entry, text):
    """True when text names the entry: a tracker ref (word boundaries), its slug (whole token) or a branch."""
    for ref in entry["refs"]:
        if re.search(r"\b%s\b" % re.escape(ref), text, re.I):
            return True
    if re.search(_token(entry["title"]), text, re.I):
        return True
    return any(re.search(_token(b, "/."), text) for b in entry["branches"])


def match_text(text, all_entries, statuses=None):
    """Entries named by free text, optionally restricted to some statuses."""
    return [e for e in all_entries
            if (statuses is None or e["status"] in statuses) and matches_text(e, text or "")]


def match_branch(branch, all_entries):
    return [e for e in all_entries if branch and branch in e["branches"]]


def folder_label(entry):
    return os.path.basename(entry["folder"]) if entry["folder"] else "%s (no folder)" % entry["title"]
