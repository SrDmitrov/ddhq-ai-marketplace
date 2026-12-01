#!/usr/bin/env python3
"""Report on the backoffice flow from the monitoring logs.

  bm_report.py <run folder>   write <run>/report.md and print it
  bm_report.py --all          one summary line per run under <state_dir>/logs/
"""
import argparse
import json
import os
import sys
from collections import Counter
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bmlog  # noqa: E402
from config import ConfigError, Project  # noqa: E402


def _ts(value):
    try:
        return datetime.strptime(value[:19], "%Y-%m-%dT%H:%M:%S")
    except (TypeError, ValueError):
        return None


def transcript_stats(path):
    """Turns, tool calls, input and output tokens of an archived agent transcript."""
    stats = Counter()
    seen = set()
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                msg = rec.get("message") or {}
                if rec.get("type") != "assistant" or msg.get("id") in seen:
                    continue
                seen.add(msg.get("id"))
                usage = msg.get("usage") or {}
                stats["turns"] += 1
                stats["input"] += sum(usage.get(k) or 0 for k in ("input_tokens", "cache_read_input_tokens",
                                                                  "cache_creation_input_tokens"))
                stats["output"] += usage.get("output_tokens") or 0
                stats["tools"] += sum(1 for b in msg.get("content") or [] if isinstance(b, dict)
                                      and b.get("type") == "tool_use")
    except OSError:
        pass
    return stats


def analyse(run):
    events = bmlog.read_events(run)
    kinds = Counter(e["kind"] for e in events)
    submits = [e for e in events if e["kind"] == "submit"]
    refused = [e for e in submits if e.get("refused")]
    agents = {}
    for e in events:
        aid = e.get("bm_id") if e["kind"] == "spawn" else e.get("agent_id")
        if not aid or not (e["kind"] == "spawn" or e["kind"].startswith(("bm.", "gate.")) or
                           (e["kind"].startswith("guard.") and e.get("agent_type"))):
            continue
        a = agents.setdefault(aid, {"kind": "", "start": None, "stop": None, "events": Counter(), "needs": 0,
                                    "prompt": ""})
        a["events"][e["kind"]] += 1
        if e["kind"] == "spawn":
            a["prompt"] = e.get("prompt", "")
        if e["kind"] == "bm.start":
            a["start"] = a["start"] or _ts(e["ts"])
            a["kind"] = e.get("agent_type") or ""
        if e["kind"] == "bm.stop":
            a["stop"] = _ts(e["ts"])
            a["needs"] += 1 if e.get("needs") else 0
    nudged = [n["entry"] for e in events if e["kind"] == "nudge.plan" for n in e.get("nudges", [])] + \
        [x for e in events if e["kind"] == "nudge.picked" for x in e.get("entries", [])]
    followed = sum(1 for entry in set(nudged) if any(entry in (e.get("output") or "") for e in submits))
    return events, kinds, submits, refused, agents, nudged, followed


def summary(run):
    _, kinds, submits, refused, agents, nudged, followed = analyse(run)
    return ("%s: submits %d (refused %d), dispatches %d, BM runs %d, gate commit %d / block %d / giveup %d / "
            "needs %d, guard deny %d / ask %d, nudges %d (followed %d)"
            % (os.path.basename(run), len(submits), len(refused), kinds["dispatch"], len(agents),
               kinds["gate.commit"], kinds["gate.block"], kinds["gate.giveup"], kinds["gate.needs"],
               kinds["guard.deny"], kinds["guard.ask"], len(set(nudged)), followed))


def report(run):
    events, kinds, submits, refused, agents, nudged, followed = analyse(run)
    lines = ["# Backoffice run %s" % os.path.basename(run), "", "Summary: " + summary(run).split(": ", 1)[1], ""]
    lines += ["## BM runs", "", "| agent | items | duration | turns | tools | input tok | output tok | gate | "
              "guard deny | needs |", "|---|---|---|---|---|---|---|---|---|---|"]
    for aid, a in agents.items():
        stats = transcript_stats(os.path.join(run, "bm", "%s.jsonl" % aid))
        duration = "%ds" % (a["stop"] - a["start"]).total_seconds() if a["start"] and a["stop"] else "?"
        gate = "/".join("%s %d" % (k.split(".")[1], n) for k, n in a["events"].items() if k.startswith("gate."))
        lines.append("| %s | %s | %s | %d | %d | %d | %d | %s | %d | %d |"
                     % (aid, a["prompt"].split("items:")[-1].strip() or "?", duration, stats["turns"],
                        stats["tools"], stats["input"], stats["output"], gate or "-", a["events"]["guard.deny"],
                        a["needs"]))
    if refused:
        lines += ["", "## Refused submits", ""] + ["- %s" % e.get("output", "").splitlines()[0] for e in refused]
    asks = [e for e in events if e["kind"] in ("guard.ask", "guard.deny") and not e.get("agent_type")]
    if asks:
        lines += ["", "## Main-session writes stopped by the guard", ""] + \
            ["- %s %s: %s" % (e["kind"].split(".")[1], e.get("tool"), e.get("target")) for e in asks]
    misuse = [e for e in events if e["kind"] == "skill.bm_only_misuse"]
    if misuse:
        lines += ["", "## BM-only skills used by the main session", ""] + ["- %s" % e.get("skill") for e in misuse]
    lines += ["", "## Nudges", "", "%d nudged entries, %d followed by a submit." % (len(set(nudged)), followed)]
    text = "\n".join(lines) + "\n"
    with open(os.path.join(run, "report.md"), "w", encoding="utf-8") as fh:
        fh.write(text)
    return text


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("run", nargs="?")
    ap.add_argument("--all", action="store_true")
    args = ap.parse_args()
    if args.all:
        try:
            root = bmlog.logs_root(Project())
        except ConfigError as e:
            print("config error: %s" % e, file=sys.stderr)
            return 2
        runs = sorted(os.path.join(root, d) for d in os.listdir(root)) if os.path.isdir(root) else []
        print("\n".join(summary(r) for r in runs) or "no runs")
        return 0
    if not args.run or not os.path.isdir(args.run):
        ap.error("give a run folder or --all")
    print(report(args.run))
    return 0


if __name__ == "__main__":
    sys.exit(main())
