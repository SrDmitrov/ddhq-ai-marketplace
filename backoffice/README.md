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

1. Install the plugin from the `ddhq-mkpl` marketplace.
2. Copy [config.example.json](config.example.json) to `<repo>/.claude/backoffice.json` and adapt it: project name, docs root, tracker regex and placeholder, integration and release branches, platforms (CSV value → plan file names), enabled sources.
3. Keep the state folder out of git: add `/.backoffice/` (or your `state_dir`) to `.gitignore` or `.git/info/exclude`. It holds the queue, locks and monitoring logs, which include full session transcripts.
4. Allow what background agents cannot ask for, in `.claude/settings.json`:
   ```json
   "permissions": {"allow": [
     "Bash(python3 *bm.py *)",
     "Write(docs/bugs/**)", "Edit(docs/bugs/**)", "Write(docs/proposals/**)", "Edit(docs/proposals/**)",
     "mcp__claude_ai_Atlassian_MCP__getAccessibleAtlassianResources", "mcp__claude_ai_Atlassian_MCP__getJiraIssue",
     "mcp__claude_ai_Microsoft_365__outlook_email_search", "mcp__claude_ai_Microsoft_365__read_resource"
   ]}
   ```
   The hooks keep each actor in its lane on top of these rules.
5. Existing backlog: `python3 <plugin>/scripts/bm.py validate` lists what does not match; `bm.py board` regenerates both boards.

Requirements: Python 3.8+ as `python3`, git. Standard library only.

## Commands

```
bm.py submit                      packet on stdin (main session, through the handoff skills)
bm.py sync [--kind K] [--quiet]   dates from files, merged on git evidence, _finished/ moves, attention lines
bm.py validate [--kind K] [--entry SLUG]
bm.py board [--kind K]
bm.py packet|digest|images|evidence|next-annex ...   BM agents only
bm_report.py <run folder> | --all   monitoring report
```

## Worktrees

The docs root resolves to the main checkout, so worktree sessions use the same tree and the same locks. Claude Code's worktree isolation may still refuse a BM's Write outside the worktree; add the main checkout's docs path to `permissions.additionalDirectories` if it does.

## Monitoring

Hooks append to `<state_dir>/logs/<date>_<session>/events.jsonl` and archive BM transcripts (SubagentStop) and the main transcript (SessionEnd). `bm_report.py` summarises submits, refusals, dispatches, BM cost (turns, tools, tokens), gate and guard decisions, and whether nudges were followed.

## Layout

```
kinds.json              per kind: statuses, events, fields, board columns, agent, handoff skill
config.example.json     project configuration template
agents/                 backoffice-manager-bugs, backoffice-manager-proposals
skills/                 backoffice-format (shared), bug-*/proposal-* handoff and file skills with templates
hooks/                  hooks.json and the hook scripts
scripts/                bm.py and its modules, bm_report.py
templates/<lang>/       closure.md and labels written by bm.py
board/                  backlog.html template, CSS and scripts inlined into each board
docs/                   POC analysis, peer reviews, v1 plan, backlog
```

Out of v1: a QA stage and a headless runtime ([docs/backlog.md](docs/backlog.md)).
