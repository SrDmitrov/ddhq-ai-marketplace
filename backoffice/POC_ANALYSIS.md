# Backoffice-manager POC: analysis

Retrospective of the backoffice-manager (BM) proof of concept that ran in the elpibe backend repository (`el-pibe-back`). It is the input for the `backoffice` plugin, which will replace the POC.

## Scope and method

- Period: 2026-11-23 and 2026-11-24, the first two days with the harness live.
- Data: 23 BM runs spawned from 8 main sessions, on 6 entries (bugs EPSE-222, EPSE-224, EPSE-227, EPSE-199; proposals EPSE-216, EPSE-223).
- Sources:
  - The POC monitoring archive (`logs/backoffice/<date>_<session>/`: `events.jsonl`, `bm/*.jsonl`, `main.jsonl`) and `bm_report.py --all`.
  - Live BM transcripts (`~/.claude/projects/<project>/<session>/subagents/agent-*.jsonl` and `.meta.json`).
  - Main-session transcripts, for detection, packets, relays and `Needs:` handling.
  - The harness itself: `.claude/agents/backoffice-manager-*.md`, `.claude/skills/{backoffice-handoff,bug-*,proposal-*}`, `.claude/hooks/backoffice_*.py`, `.claude/backoffice/scripts/*`.
- Counts come from scripted scans of tool calls and `usage` blocks. Pattern counts overlap: one command can match several patterns.

### POC harness in one paragraph

The main session detects an event (a new report, a diagnosis settled, a plan approved, ...), loads the `backoffice-handoff` skill and spawns a background `backoffice-manager-bugs` or `backoffice-manager-proposals` agent with a `BM HANDOFF` packet (entry, event, transcript path, plan file, sources, facts). The BM digests the main transcript since the entry's checkpoint, fetches external sources (Jira, Outlook), invokes the file skill for the event (`bug-description`, `bug-diagnosis`, `bug-plan`, ...), applies the backlog row change (`bug-backlog`/`proposal-backlog`), validates `backlog.csv`, writes the checkpoint and hands back a report. Hooks nudge the main session (`picked`, `plan-approved`), warn on main-session edits of entry files, guard BM writes outside its root, gate the BM's exit and log everything for monitoring.

## Goals

The plugin should improve the POC along four goals:

1. **Efficiency.** Keep doc quality, spend fewer tokens and turns, and gain precision and consistency.
2. **Fire only when needed.** Behave like the janitor of a big office: come late, when the office is quiet, do the work without drawing attention, and leave. One run per document, and each document maps to a clearly defined phase of fixing a bug or implementing a proposal.
3. **Tight harness.** The documentation workflow is "A, B, C". There is little room for improvisation. BMs use the tools they are given, neither more nor less.
4. **Scripts for repetitive work.** Turn repeated, mechanical processing into scripts, so agents stop spending turns handling the same kind of information the same way.

## What worked

- **Document quality.** `description.md`, `diagnosis.md`, `analysis.md`, `plan.md` and `solution_report.md` follow their templates, read as clean Spanish, link evidence and redact contact data. The caveman style injected into BMs did not leak into any file.
- **Source handling.** BMs cross-checked emails against the packet and reported `source ...: confirmed | differs`. On tool failures they stopped and reported instead of retrying.
- **Self-detection.** The main session recognised every event itself: 20 of 23 spawns had no hook nudge before them.
- **`ExitPlanMode` as a trigger.** It is the only deterministic, hook-observable boundary, and it fired cleanly every time.
- **Monitoring.** The event log plus transcript archive made this analysis possible without reconstructing anything by hand.

## Defects found

Ordered by impact. Each one feeds one or more goals below.

| # | Defect | Evidence | Goals |
|---|---|---|---|
| D1 | The exit gate is inert. BMs report through `SubagentHandback`, so `last_assistant_message` is empty and the header check fails on every run. The handback has already ended the run when the block fires, so neither the agent nor the main session acts on it, including real "backlog.csv invalid" blocks. `bm_report.py` reads the same field and marks every header INVALID. | 37 gate blocks in 23 runs; 23/23 header failures. | 3 |
| D2 | The gate validates the whole backlog, not the BM's own row. Parallel BMs block each other mid-write; a pre-existing error on one entry turns into a `Needs:` in an unrelated run. | 4 BMs wrote `docs/bugs/backlog.csv` concurrently at 12:18 on 11-23; the EPSE-224 `implemented` run asked for EPSE-199 row values. | 1, 3 |
| D3 | BMs write through Bash (`cat >`, heredocs, `sed -i`, `mv`, `mkdir`, `printf >`), bypassing the `Write\|Edit` guard and the monitor's file tracking. The bugs BM moved a folder out of `docs/proposals`, outside its root. | 26 Bash writes in 23 runs; `bm_report` shows "files written: none" for runs that created files. | 3 |
| D4 | Untraceable backlog change. The EPSE-199 row is missing from `docs/bugs/backlog.csv` (`check_backlog.py` exits 1). No Write or Edit call in any transcript removed it. | Direct consequence of D3 and of manual edits outside the harness. | 3 |
| D5 | The `masker` plugin redacts session UUIDs in transcript paths (`9325…[REDACTED:36]…bdb9.jsonl`). Packets carry broken paths; BMs fall back to `ls -t` and pick the newest session, which is wrong when sessions run in parallel. | EPSE-224's checkpoint points to session `1a95a969`, but its plan was made in `1ead4188`; one run also tried `f2344df3`, another entry's session. The later `implemented` digest found "no new session content". 4 Write refusals for "masked secret". | 1, 3, 4 |
| D6 | Worktrees block BM writes. A background BM inherits the main session's worktree isolation and cannot write the main checkout's `docs/`, not even through a symlink. | EPSE-222 and EPSE-224 `plan-approved` failed twice each; about 50 minutes to unblock by exiting the worktree by hand. | 2, 3 |
| D7 | BMs reject answers relayed by the main session. The design is `Needs:` → AskUserQuestion → SendMessage, but the BM prompt never says a relayed answer is the user's decision. | EPSE-199: the BM refused `deployed` three times ("did not come from a user turn"). The refusal was right on substance, wrong on reason: EPSE-199 was fixed outside the workflow, so `deployed` would have recorded a PRO release that never happened (see D8). | 3 |
| D8 | The event model lacks a terminal "closed / no-code-fix" state, a proposal↔bug reclassification and an amendment event. | EPSE-199 stuck in `plan` and on the board; EPSE-222 reclassified through an ad-hoc `mv` plus a `sync remove` that broke "never delete a row"; EPSE-222 `diagnosis-done` fired three times. A main-session handoff (2026-11-23) asks for a terminal `closed` status: the bug ends without a code change (already fixed elsewhere, not reproducible, duplicate, won't fix); no merge or PRO deployment required; excluded from `docs/bugs/backlog.html`; moved to `_finished/` under the `deployed` rule with the row kept. It touches `bug-backlog` (status list, event table, move rule), `check_backlog.py` (`STATUS` set) and the board generator. | 2, 3 |
| D9 | Jira is unreachable through the Atlassian MCP (404 or "Insufficient scope"), yet Jira sources force the run onto sonnet and add calls. | 12 Atlassian calls, 0 useful. | 1 |
| D10 | The `plan_approved` nudge matches entries that the plan text merely mentions. | One plan approval nudged EPSE-209, EPSE-201 and EPSE-198. | 2 |
| D11 | Inherited plugin hooks misfire inside BMs: the basics git blocker blocks `transcript_digest.py` and any command containing `-f`; a terminal-integration hook errors on every tool call. | 6 git-blocker errors in BM runs. | 1, 3 |

## Goal 1: efficiency

### Fixed cost per run

Every BM run starts with about 41.5k tokens of context. Measured on the first turn of a `picked` run:

| Context block | Size (chars) | Needed by a BM |
|---|---|---|
| Skill listing (every user and plugin skill) | 30.7k | no |
| CLAUDE.md files + `.claude/rules/*` | 13.1k | barely |
| Sandbox instructions | 8.8k | no |
| Caveman SubagentStart injections (two) | 10.7k | no, and harmful |
| Preloaded `bug-backlog` skill | 6.9k | yes |
| Packet | 0.3–4k | yes |

System prompt and tool schemas (built-ins plus 10 Atlassian and M365 MCP tools) add the rest. Fresh agents use a 5-minute cache, so each spawn rebuilds this context: about 950k of the 2.1M cache-creation tokens in the period are this overhead alone.

### Cost is driven by turns, not by work

- Totals: 313 tool calls, about 282k output tokens, 12.8M cache-read and 2.1M cache-create tokens.
- Median 12 tool calls per run (min 4, max 35); median 9.5 calls before the first document write.
- The 5 longest runs account for about 49% of cache reads. EPSE-224 `plan-approved` alone took 29 turns and 2.3M cache-read tokens, mostly worktree retries and resumes (D6).

### Model and effort

`haiku/high` on plan events is the most expensive setting in output: plan runs averaged about 32k output tokens (up to 56k), against about 6k for `sonnet/medium` runs. "Cheap model at high effort" does not pay off for long transcriptions.

### The same content is handled three times

1. The main session (Opus) reasons the diagnosis or plan out in the conversation.
2. It rewrites it into the packet's `facts` ("Summary for transcription"). Packets in session `932580d0` total 22k chars.
3. The BM still digests the transcript (digests of 12–118 KB, often re-read in pieces: 34 digest reads in 11 runs).

The handoff skill says `facts` carries only what the transcript cannot show. In practice the packet is the main source and the digest is redundant, or the other way around. One of the two has to go.

### Main-session overhead

About 170k chars (about 45k tokens) entered main-session contexts across the 8 sessions: BM reports 89k, packets 34k, handoff skill bodies 32k, SendMessages 17k. That text stays in an Opus context and is re-read on every later turn. Relays also interrupted the user: three round trips for EPSE-199, about 50 minutes for the worktree block.

### Consistency

- Reports mix absolute and relative paths, sometimes write `Needs: none`, sometimes omit it, and add ad-hoc fields (`conflict:`, `Not verified:`).
- Backlog transitions differ by run: two `plan-approved` runs jumped `diagnosis → implementation` because `planning-started` never fired; EPSE-199 sat in `plan`.

## Goal 2: fire only when needed

### Where the runs went

| Run type | Runs | Detail |
|---|---|---|
| First write of a phase document | 11 | description ×4, diagnosis/analysis ×4, plan ×2, report ×1 |
| Backlog status only | 6 | `picked` ×4, `sync` ×2 |
| Amend or rewrite | 6 | EPSE-222 diagnosis ×2 more, EPSE-216 `plan-changed` ×3, reclassification ×1 |
| Failed | 1 | worktree block (D6) |

On top of the 23 spawns, the main session resumed BMs 9 times with SendMessage: 32 activations in about two working days, 13 spawns in 57 minutes in one session. About half of the runs did not create a phase document.

### Events fire on the model's judgment, not on boundaries

- EPSE-224 and EPSE-227 `diagnosis-done` fired at 12:38 while the main session was still querying production data; both BMs were resumed at 12:40 and 12:43 with more facts.
- EPSE-222's diagnosis was handed off at 12:51 and amended at 13:10 and 13:14.

The office was still crowded when the janitor came in, so it had to come back.

### Natural boundaries

| Document | Phase closes when | Observable by a hook today |
|---|---|---|
| `description.md` | The intake is done: the report is read and the entry is classified. | no (judgment) |
| `diagnosis.md` / `analysis.md` | Planning starts or the plan is approved; the diagnosis cannot change after that without an amendment. | yes, `ExitPlanMode` |
| `plan.md`, `plan-<platform>.md` | The plan is approved. | yes, `ExitPlanMode` |
| `plan-<platform>-annex-N.md` | Platform feedback is settled. | no (judgment) |
| `solution_report.md` / `implementation_report.md` | The implementation is committed or the PR is opened. | partly; git writes run through the user's `!` prefix and bypass tool hooks |
| (none: status) | `picked`, `merged`, `deployed`, `sync` | mostly; the change is one CSV cell |

`ExitPlanMode` closes two phases at once: diagnosis or analysis becomes final and the plan starts. Today it only produces the plan, and the diagnosis was written earlier, at a guess.

### Lifecycle tail never recorded

`planning-started`, `feedback-opened`, `feedback-settled`, `merged`, `reopened` and `deployed` fired 0 times. No folder moved to `_finished/`. The backlog drifts: six legacy rows have a fix branch but still say `diagnosis`, and two rows merged into `development` (`no_jira_nginx-reemision-certificados`, `no_jira_admin-usuarios-error-500`) still wait for a `deployed` confirmation.

### Implications

- Status-only events (`picked`, `merged`, `deployed`, `sync`) do not need an agent: four `picked` runs paid about 41k context tokens each to change one cell.
- One janitor run per phase document, at a hard boundary, from a settled transcript: description at intake; diagnosis or analysis plus plan together at `ExitPlanMode`; annex when feedback settles; report at commit or PR.
- A sweep at session end or idle could catch documents whose phase closed without an observable boundary.

## Goal 3: tight harness

### Tools used against tools given

Bash made up 138 of 313 BM tool calls (44%), more than Read, Write and Edit together (94). Only 33 of them were the sanctioned scripts (`transcript_digest.py` 16, `check_backlog.py` 17).

| Bash use | Calls | Problem |
|---|---|---|
| Reads (`ls`, `cat`, `head`, `grep`) | 68 | Glob and Grep are granted and were used 0 times. |
| Writes (heredoc, `sed -i`, `mv`, `mkdir`, `printf >`) | 26 | Bypass the guard and the audit trail (D3, D4). One `sed -i` failed on BSD syntax. |
| `git` | 6 | Includes `git show origin/<branch>:Makefile` (reads code, outside the contract) and `git log`. |
| Ad-hoc `python -c` | 3 | Improvised logic (date and mtime calculations). |

### Procedure drift

- One run skipped its file skill (`plan-changed` on EPSE-216 wrote `plan-web.md` without `proposal-plan`).
- One run loaded two file skills for one event (analysis and plan).
- Packets carry directives that override skill rules: "no annex, fold into task 3", "record the deploy strategy as a separate document" (which created `plan-deployment-pro.md`, a file outside the lifecycle), "move straight to implementation", "mark the entry finished and move the folder". The main session dictates file operations, and the BM has to choose between the packet and its skill.

### Ambient context and hooks

BMs run with everything the user has installed: caveman injections, `masker` (D5), the basics git blocker (D11), a terminal-integration hook, the global CLAUDE.md, the project rules and the full skill listing, which includes skills a BM must never use. None of it is part of the BM contract, and it accounts for most of the fixed cost.

### Implications

- Tools: Read, Write, Edit, Glob, Grep, plus sanctioned scripts behind a Bash allowlist (a `PreToolUse:Bash` hook that denies everything else). No `git` beyond what a script wraps.
- Packet: entry, event and pointers only. No directives; decisions are facts ("the user chose a single annex"), not orders.
- An isolated runtime without ambient plugins. One option to evaluate: a hook launches headless `claude -p` with project-only settings and a strict MCP config. Trade-off: the SendMessage loop for `Needs:` disappears, so `Needs:` needs a queue shown to the user in the next session.

## Goal 4: scripts for repetitive work

### Evidence: the same work, run after run

Tool calls by purpose across the 23 runs (patterns overlap):

| Repeated task | Calls | Runs | What the agent did by hand |
|---|---|---|---|
| Read or edit `backlog.csv` | 63 | 23 | Read the CSV, find the row, Edit or `sed` a cell, re-read to check. |
| Inspect sibling entries and naming | 59 | 20 | `ls docs/bugs/*`, `ls */evidences`, read other entries to copy naming and style. |
| Checkpoint `.backoffice.json` | 38 | 15 | Read it, compare transcript paths, write JSON with `printf` or Write. |
| `check_backlog.py` | 36 | 22 | Run, read errors, fix, re-run. |
| Re-read the digest | 34 | 11 | Read a 12–118 KB digest in slices to find the entry's part. |
| Resolve the transcript path | 32 | 12 | `ls -t`, globs on partial ids, `test -f`; often wrong (D5). |
| Read the template from `assets/` | 18 | 17 | One Read per run, the same file every time. |
| Run the digest | 16 | 12 | Sometimes 5 attempts in one run (wrong path, wrong cwd, blocked by a hook). |
| Git checks, dates and mtimes | 13 | 7 | `rev-parse`, `branch --merged`, `python -c` for `last_update`. |

The main session also looked up its own transcript path 12 times with `ls -t`.

Most of this work is deterministic: given the same entry, event and files, there is exactly one right answer. Only the transcription into the Spanish template needs judgment. Today the agent spends a median of 9.5 calls on setup before it writes a word.

### Three kinds of steps

| Kind | Definition | Examples | Owner |
|---|---|---|---|
| Deterministic | Same input, same output; the rule fits in code. | Backlog transitions from the event table; `last_update` from mtimes; the `_finished/` move rule; folder and evidence names; checkpoint read and write; transcript path; CSV validation. | Script |
| Extraction | Locate and shape information; mostly mechanical with fuzzy edges. | Digest filtered to the entry and phase; email thread fetched and redacted; pasted images listed. | Script first, agent reviews the output |
| Judgment | Needs language or a decision. | Transcribe the session into the template; choose which evidence supports the entry; report discrepancies. | Agent |

The target is to spend agent turns only on judgment.

### Shape: prepare, write, commit

A run becomes a sandwich of two scripts around the judgment:

1. **`prepare <entry> <event>`** prints one bundle: the transcript path (captured by a hook from the hook input's `transcript_path`, never typed by a model), the digest since the checkpoint filtered to the entry, the file skill and template for the event, the current documents of the entry, its backlog row, the expected backlog transition and the naming rules for new files.
2. **The agent** writes or edits the document(s) with Write or Edit.
3. **`commit <entry> <event> [--set field=value ...]`** applies the backlog transition for the event, computes `last_update`, writes the checkpoint, validates the entry's row only, applies the `_finished/` rule, takes a lock on the CSV, and prints the report lines (`backlog: <column> <old> → <new>`, files changed). The agent's report is that output plus its own document lines.

Expected run: 3 to 5 tool calls against a median of 12 today. Status-only events become a single `commit` call that the main session or a hook makes, with no agent at all. A `commit` script also closes D2, D3 and D4: the CSV gets one writer, one lock and one audit point.

### Making script creation a habit, not a one-off

This goal is abstract because no single script achieves it. What achieves it is a loop that keeps finding the next script:

1. **Detect.** `bm_report.py` gets a repetition section: normalise Bash commands and tool sequences (strip paths, ids and dates), cluster them across runs, and flag clusters seen in 3 or more runs, ad-hoc `python -c`, `sed` or `printf` writes, and long setup before the first write.
2. **Self-report.** The BM report gets an optional `friction: <step>: <calls> calls by hand` line. The agent is the one that feels the repetition; one line costs almost nothing. Cap it at one or two lines per report so it stays a signal.
3. **Decide.** Promote a candidate when it is deterministic or mostly extraction, recurs across runs, would save at least a few turns per run or has failed before. Keep it with the agent when it needs language or a decision, or occurs once.
4. **Build.** Scripts live in the plugin, are written by maintainers (a main session working on the plugin), not by BMs at runtime: a BM writing its own tools would break goal 3. Each script is small and single-purpose, prints JSON or a fixed text shape, is idempotent, exits non-zero with a clear message, and has tests built from real inputs in the POC archive.
5. **Enforce.** Once a script exists, the skill names it as the only way to do the step, the Bash allowlist admits it, and the manual route is denied (for example, no Edit on `backlog.csv`; only `commit` writes it).
6. **Measure.** `bm_report.py` tracks calls, turns and tokens per event type, so each script shows what it saved.

The loop also serves the other goals: scripts cut turns (goal 1), let status events skip the agent (goal 2), and remove degrees of freedom (goal 3).

### Candidate scripts from the POC data

| Candidate | Replaces | Closes |
|---|---|---|
| Hook that records the session's `transcript_path` for the entry | 32 BM and 12 main-session path lookups | D5 |
| `prepare` bundle (digest filtered to the entry, template, current docs, row, naming) | Sibling inspection, template reads, digest re-reads | — |
| `commit` (transition, `last_update`, checkpoint, scoped validation, lock, `_finished/` rule, report lines) | Backlog edits, checkpoint writes, date and git checks | D2, D3, D4 |
| `move-entry` (reclassification between roots) | Ad-hoc `mv` across roots and row deletion | D8 |
| Email fetch-and-redact helper | Repeated search, read and attachment calls on `new` events | — |

## Open questions

1. **Latency.** Decided 2026-12-01: documents land at the end of the turn that settles the phase, not live. The handoff queues the event; a Stop hook asks the main session to spawn the queued BMs once the turn is written.
2. **Detection.** Decided 2026-12-01: the main session keeps deciding the event; only the timing changes (see 1).
3. **Jira.** Decided 2026-12-01: external sources (Jira, Microsoft 365) stay in v1. The connector's scope still has to be fixed.
4. **Runtime.** Decided 2026-12-01: subagent inside the session, spawned at end of turn. The headless run is recorded in [docs/backlog.md](docs/backlog.md) as a possible future improvement.
5. **Closed state (D8).** Decided 2026-11-30:
   - Event and status name: `closed`, for both bugs and proposals.
   - Reason: an enum (`already-fixed`, `not-reproducible`, `duplicate`, `wont-fix`) plus an optional free-text note (for example the fixing commit or the duplicated entry).
   - Storage: `closure.md` in the entry folder only; the backlog row carries just the status `closed`.
   - Allowed only from `created`, `diagnosis` and `plan`. `implementation` and `merged` entries already have code on a branch or in `development`.

## Port v1 decisions (2026-12-01)

Taken after the peer reviews in [docs/analysis/peer-review/](docs/analysis/peer-review/2026-11-30_merged.md).

- **Two harnesses.** Bugs and proposals keep separate agents, backlog skills, document skills and templates. A bug and a proposal differ in procedure and approach; high overlap is accepted so one can change without the other. Agent files are thin per kind.
- **Shared areas: code and format only.** Code: the backlog script, hooks and guards, the transcript digest and the validator, reading per-kind settings from config. Format: the shared conventions (handoff packet, BM report, checkpoint, CSV layout) and the document conventions (header block, `Información faltante / inconsistencias` section, date lines). Only the document bodies differ per kind.
- **Backlog script with a lock.** One CLI owns every deterministic backlog change (transitions, `last_update`, checkpoint, sync, `_finished/` moves, rename) and takes an exclusive file lock around each read-modify-write, writing through a temporary file and `os.replace`.
- **Timing.** End of turn (open questions 1, 2 and 4).
- **v1 scope.** The port itself, `closed`, monitoring (fixed to read the `SubagentHandback` report), the HTML board with a generator, and external sources. In el-pibe-back, the in-repo harness moves to `.claude/.old/` and the rest is cleaned up for the plugin.
- **Language.** Spanish templates as today; a `language` key in config, only `es` shipped.
- **Deferred.** QA stage and headless runtime ([docs/backlog.md](docs/backlog.md)).
