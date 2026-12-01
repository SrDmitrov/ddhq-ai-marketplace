"""Data behind the live board (board_server.py): backlog rows per kind, entry files, a change stamp."""
import os

import backlog
from config import FINISHED

TEXT = {".md", ".txt", ".log", ".json", ".csv", ".xml", ".yaml", ".yml", ".html", ".py", ".kt", ".sql", ".diff"}
IMAGE = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}


def payload(project):
    """Everything the page needs: project name, platforms, and per kind its board settings and rows."""
    kinds = {}
    for kind, k in project.kinds.items():
        root = project.root(kind)
        rows = []
        hidden = set(k["board"].get("hidden", []))
        for row in backlog.read(project, kind)[1]:
            if row.get("status") in hidden:
                continue
            folder = backlog.find_folder(root, row.get(k["title_column"], ""))
            rows.append(dict(row, folder=os.path.relpath(folder, root) if folder else ""))
        kinds[kind] = {"title": k["board"]["title"], "titleField": k["title_column"],
                       "rankField": k["level"]["column"], "ranks": k["level"]["values"],
                       "columns": k["board"]["columns"], "rows": rows}
    return {"project": project.cfg.get("project") or "", "platforms": project.platforms(), "kinds": kinds,
            "stamp": stamp(project)}


def stamp(project):
    """Changes when any file under the kind roots changes (rows, documents, moves to _finished/)."""
    latest, count = 0, 0
    for kind in project.kinds:
        for base, dirs, files in os.walk(project.root(kind)):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for name in files + dirs:
                try:
                    latest = max(latest, os.stat(os.path.join(base, name)).st_mtime_ns)
                except OSError:
                    continue
                count += 1
    return "%d-%d" % (latest, count)


def entry_path(project, kind, folder, rel=""):
    """Absolute path of `rel` inside an entry folder of `kind`, or None when it leaves the folder or is missing."""
    if kind not in project.kinds or not folder:
        return None
    root = os.path.realpath(project.root(kind))
    entry = os.path.realpath(os.path.join(root, folder))
    if os.path.dirname(entry) not in (root, os.path.join(root, FINISHED)):
        return None
    path = os.path.realpath(os.path.join(entry, rel))
    if path != entry and not path.startswith(entry + os.sep):
        return None
    return path if os.path.exists(path) else None


def entry_files(path):
    """Files of an entry folder, documents first: [{path, type}] with type md, image, text or other."""
    out = []
    for base, dirs, files in os.walk(path):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for name in sorted(files):
            if name.startswith("."):
                continue
            rel = os.path.relpath(os.path.join(base, name), path)
            ext = os.path.splitext(name)[1].lower()
            kind = "md" if ext == ".md" else "image" if ext in IMAGE else "text" if ext in TEXT else "other"
            out.append({"path": rel.replace(os.sep, "/"), "type": kind})
    order = {"description.md": 0, "diagnosis.md": 1, "analysis.md": 1, "plan.md": 2, "closure.md": 9}
    out.sort(key=lambda f: ("/" in f["path"], f["type"] != "md", order.get(f["path"], 5), f["path"]))
    return out
