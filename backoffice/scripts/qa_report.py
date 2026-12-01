"""QA report renderer: <entry>/qa/results.json + skills/qa/assets/qa_report.html -> <entry>/qa_report.html.

The template holds `__QA_TITLE__` (inside <title>) and `__QA_DATA__` (inside the qa-data JSON script tag).
Each case gets `evidence_count`, the number of files under qa/<CASE-ID>/ (not written back to results.json).
"""
import html
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import backlog  # noqa: E402

TEMPLATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "skills", "qa", "assets", "qa_report.html")
STATUSES = ("pass", "fail", "partial", "blocked", "na", "not run")
PRIORITIES = ("P0", "P1", "P2")
REQUIRED = ("title", "entries", "groups", "cases")
CASE_REQUIRED = ("id", "group", "title", "status")


class QaError(Exception):
    """results.json cannot be rendered; nothing was written."""


def load(entry_dir):
    path = os.path.join(entry_dir, "qa", "results.json")
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except OSError:
        raise QaError("no %s" % path)
    except ValueError as e:
        raise QaError("%s is not valid JSON: %s" % (path, e))
    if not isinstance(data, dict):
        raise QaError("results.json must be a JSON object")
    return data


def validate(data):
    for key in REQUIRED:
        if key not in data:
            raise QaError("results.json: missing `%s`" % key)
    for key in ("entries", "groups", "cases"):
        if not isinstance(data[key], list):
            raise QaError("results.json: `%s` must be a list" % key)
    groups = {g.get("id") for g in data["groups"] if isinstance(g, dict)}
    seen = set()
    for i, case in enumerate(data["cases"]):
        if not isinstance(case, dict):
            raise QaError("cases[%d] must be an object" % i)
        name = case.get("id") or "cases[%d]" % i
        for key in CASE_REQUIRED:
            if not case.get(key):
                raise QaError("case %s: missing `%s`" % (name, key))
        if case["id"] in seen:
            raise QaError("case %s: duplicate id" % name)
        seen.add(case["id"])
        if case["group"] not in groups:
            raise QaError("case %s: group `%s` is not in groups" % (name, case["group"]))
        if case["status"] not in STATUSES:
            raise QaError("case %s: status `%s` must be one of %s" % (name, case["status"], "|".join(STATUSES)))
        if case.get("priority") and case["priority"] not in PRIORITIES:
            raise QaError("case %s: priority `%s` must be one of %s or empty" % (name, case["priority"],
                                                                                "|".join(PRIORITIES)))


def evidence_count(entry_dir, case_id):
    return sum(len(files) for _, _, files in os.walk(os.path.join(entry_dir, "qa", case_id)))


def render(entry_dir):
    """Validate and render the report; returns the output lines (path, counts per status, artifact_url)."""
    data = load(entry_dir)
    validate(data)
    for case in data["cases"]:
        case["evidence_count"] = evidence_count(entry_dir, case["id"])
    try:
        with open(TEMPLATE, encoding="utf-8") as fh:
            page = fh.read()
    except OSError:
        raise QaError("report template missing: %s" % TEMPLATE)
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    page = page.replace("__QA_TITLE__", html.escape(str(data["title"]))).replace("__QA_DATA__", blob)
    out = os.path.join(entry_dir, "qa_report.html")
    backlog.write_atomic(out, page)
    counts = ["%s %d" % (s, n) for s in STATUSES for n in [sum(c["status"] == s for c in data["cases"])] if n]
    lines = [out, "cases: %d (%s)" % (len(data["cases"]), ", ".join(counts))]
    if data.get("artifact_url"):
        lines.append("artifact_url: %s" % data["artifact_url"])
    return lines
