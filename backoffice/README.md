# backoffice

Keeps a project's bug and proposal documentation up to date while you work in Claude Code. The main session reports what happened (an event); a script applies the backlog change at once, and, at the end of the turn, a background agent writes the entry's documents from the session transcript.

Bugs and proposals are two separate harnesses (agents, skills, templates). They share only code (scripts, hooks) and format (packet, report, document conventions).

## How it works

```
main session ──bug-handoff / proposal-handoff skill──> bm.py submit (packet on stdin)
                                                          │  row events: backlog.csv + backlog.html, done
                                                          │  document events: row part now, item queued
PostToolUse stamp ── adds session + transcript to the item (never through the model)
Stop dispatch ────── end of turn: "spawn these agents" (one per entry)
BM agent ─────────── bm.py packet → digest → file skills → documents → report
SubagentStop gate ── checks report + documents; commits checkpoint, last_update, item done
```

| Actor | Writes |
|---|---|
| `bm.py` | `backlog.csv`, `backlog.html`, entry folders, `closure.md`, `.backoffice.json`, `_finished/` moves, the queue |
| BM agents | the documents of their entry, nothing else |
| Main session | nothing under the docs roots (`backlog.*` denied, entry documents ask) |

## Events

Row events (script only): `picked`, `planning-started` (bugs), `implementation-started`, `feedback-opened`, `feedback-settled`, `merged`, `reopened`, `deployed`, `closed`, `rename`, `reclassify`, `sync`.

Document events (row part by the script, documents by a BM): `new`, `diagnosis-done` (bugs) / `analysis-done` (proposals), `plan-approved`, `plan-changed`, `implemented`, `amend`.

Transitions, required fields and board columns live in [kinds.json](kinds.json). `closed` ends an entry without a code change (`already-fixed`, `not-reproducible`, `duplicate`, `wont-fix`) and writes `closure.md`; it is allowed from `created`, `diagnosis` and `plan` (bugs) or `created` and `analysis` (proposals).

## Setup in a project

1. Install the plugin from the `ddhq-mkpl` marketplace. Until a project has `.claude/backoffice.json`, every hook exits silently.
2. In the project, run `/backoffice:setup` once. It detects what git can tell (main checkout, branches, tracker keys in branch names, existing backlogs), asks for the rest (platforms, sources, tracker), then:
   - writes `.claude/backoffice.json` (commit it: it is project configuration);
   - creates `<docs_root>/bugs/` and `<docs_root>/features/` with empty `backlog.csv` and `backlog.html`, or regenerates and validates an existing backlog;
   - adds the state folder (`.backoffice/`: queue, locks, logs with full session transcripts) and `.claude/settings.local.json` to `.git/info/exclude`;
   - merges into `.claude/settings.local.json` what background agents cannot ask for: `Edit` on both kind folders, the read tools of the enabled sources, and the docs root and state folder in `additionalDirectories`.

Run it again to change the configuration; rules the previous configuration produced and no longer needs are removed. `bm.py` calls need no permission rule: the guard hook allows its exact commands and nothing else.

Folders: `folders` in the config names each kind's folder (`bugs` and `features` for new projects). A config without `folders` keeps the kind names (`bugs`, `proposals`).

Requirements: Python 3.8+ as `python3`, git. Standard library only.

## Commands

```
bm.py submit                      packet on stdin (main session, through the handoff skills)
bm.py sync [--kind K] [--quiet]   dates from files, merged on git evidence, _finished/ moves, attention lines
bm.py validate [--kind K] [--entry SLUG]
setup.py detect | apply           project setup (through /backoffice:setup)
bm.py board [--kind K]
bm.py packet|digest|images|evidence|next-annex ...   BM agents only
bm_report.py <run folder> | --all   monitoring report
```

## Worktrees

The docs root resolves to the main checkout, so worktree sessions use the same tree and the same locks. Setup adds the main checkout's docs root and state folder to `additionalDirectories`, so worktree sessions may write there. Run setup itself from the main checkout when the sandbox is on.

## Monitoring

Hooks append to `<state_dir>/logs/<date>_<session>/events.jsonl` and archive BM transcripts (SubagentStop) and the main transcript (SessionEnd). `bm_report.py` summarises submits, refusals, dispatches, BM cost (turns, tools, tokens), gate and guard decisions, and whether nudges were followed.

## Layout

```
kinds.json              per kind: statuses, events, fields, board columns, agent, handoff skill
config.example.json     project configuration template
agents/                 backoffice-manager-bugs, backoffice-manager-proposals
skills/                 setup, backoffice-format (shared), bug-*/proposal-* handoff and file skills with templates
hooks/                  hooks.json and the hook scripts
scripts/                bm.py and its modules, setup.py, bm_report.py
templates/<lang>/       closure.md and labels written by bm.py
board/                  backlog.html template, CSS and scripts inlined into each board
docs/                   POC analysis, peer reviews, v1 plan, backlog
```

Out of v1: a QA stage and a headless runtime ([docs/backlog.md](docs/backlog.md)).
