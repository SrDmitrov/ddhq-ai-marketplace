# backoffice

Keeps a project's bug and proposal documentation up to date while you work in Claude Code. The main session reports what happened (an event); a script applies the backlog change at once, and, at the end of the turn, a background agent writes the entry's documents from the session transcript.

Bugs and proposals are two separate harnesses (agents, skills, templates). They share only code (scripts, hooks) and format (packet, report, document conventions).

## How it works

```
main session ──bug-handoff / proposal-handoff skill──> bm.py submit (packet on stdin)
                                                          │  row events: backlog.csv, done
                                                          │  document events: row part now, item queued
PostToolUse stamp ── adds the source session + transcript to the item (never through the model)
Stop dispatch ────── end of turn: "spawn these agents" (one per entry); own items now, other sessions' once idle
BM agent ─────────── bm.py packet → digest → file skills → documents → report
SubagentStop gate ── checks report + documents; commits checkpoint, last_update, item done
```

| Actor | Writes |
|---|---|
| `bm.py` | `backlog.csv`, entry folders, `closure.md`, `.backoffice.json`, `_finished/` and `_closed/` moves, the queue (direct writes denied) |
| BM agents | the documents of their entry, nothing else |
| Main session | `<entry>/qa/` (QA evidence and `results.json`, no prompt); nothing else under the docs roots (`backlog.*` denied, entry documents ask) |

## Queue

The queue belongs to no session. An item records its source (the session and transcript that submitted it) and the BM always digests that transcript. A session's Stop hook launches its own items at once and another session's items once that session's transcript has been idle for 10 minutes, so the agent sees the turn's conclusion. An item whose source is not found is not launched.

An item is stuck when it has no source conversation after 10 minutes, was dispatched 3 times without starting, its agent stopped without finishing or ran over an hour, or its `Needs:` question waits over 4 hours. Stuck items show at session start, in `sync` attention lines and in `bm.py queue`. Only the user decides: `bm.py queue requeue` (dispatch again, from the facts only when there is no source) or `bm.py queue drop --note` (close without work). The guard always asks the user before either.

## Events

Row events (script only): `picked`, `unpicked`, `planning-started` (bugs), `implementation-started`, `tech-priority-set`, `tech-priority-cleared`, `qa-started`, `merged`, `reopened`, `back-to-diagnosis` (bugs) / `back-to-analysis` (proposals), `deployed`, `closed`, `rename`, `sync`.

Document events (row part by the script, documents by a BM): `new`, `diagnosis-done` (bugs) / `analysis-done` (proposals), `plan-approved`, `plan-changed`, `pr-opened` (writes `pull-request.md`, the PR trace: link, current description, notes), `feedback-opened` / `feedback-settled` (a round per other platform in `<entry>/feedback/<date>/<platform>_<N>.md`: the message, then its answer), `implemented`, `amend`, `reclassify` (only from `created`: moves the folder and row to the other kind, whose BM rewrites `description.md` as for `new`).

Transitions, required fields and board columns live in [kinds.json](kinds.json). Lifecycle: `implementation` -> `qa` -> `merged` -> `deployed`. `merged` is allowed only from `qa`; `qa-started` also moves a merged entry back to `qa` after a late bug, and `reopened` goes from `qa` or `merged` to `implementation`. `back-to-diagnosis` (bugs) / `back-to-analysis` (proposals) moves an `implementation` or `qa` entry (bugs: also `plan`, for a diagnosis recorded before the user confirmed it) back to `diagnosis` / `analysis` and keeps its branch, so it goes through the protocol again. Each phase (diagnosis or analysis, plan, implementation) needs the user's own go-ahead; the handoff skills say how. `unpicked` returns a picked entry nobody worked on to `created` (from `diagnosis` or `plan` for bugs, `analysis` for proposals). `closed` ends an entry without a code change (`already-fixed`, `not-reproducible`, `duplicate`, `wont-fix`) and writes `closure.md`; it is allowed from `created`, `diagnosis` and `plan` (bugs) or `created` and `analysis` (proposals).

## Plan QA

Before an entry's plan is approved, the session asks which QA the user wants (`full`: the QA skill with its report; `light`: in-session checks recorded in `qa/results.json`; `none`, with the reason) and writes a `## QA` section into the plan: type, when QA starts, cases and who runs each. When planning starts (EnterPlanMode, or a prompt in plan mode) for an entry before its plan, a hook reminds the session that the diagnosis or analysis comes first and needs the user's confirmation, and to design the plan's QA with the repository's QA skill (`qa-backend` when `home_platform` is `backend`, else `qa-frontend`). A case is run by the agent, the user or, from a backend, `frontend:<platform>`. A PreToolUse hook on ExitPlanMode denies a plan for an entry before implementation that has no QA heading. The BM renders it under `Verificación` › `QA` in `plan.md`, and the QA skill starts from those cases.

## Pull requests

`create-pr-bitbucket` opens a Bitbucket PR for an entry from the main session through the Atlassian MCP: it follows the shared `create-pr` procedure (branches, task from the entry, diff, the project's `docs/pr-template.md` or, after the user confirms, a stack default from `skills/create-pr/references/`, description), asks for draft or ready and the reviewers, creates the PR and submits `pr-opened`. Other providers (GitHub, GitLab) get their own `create-pr-<provider>` skill later.

`pr-opened` records the PR link; the BM writes `pull-request.md`. The backlog column `pr_status` (`draft`, `open`, `rc` for changes requested, `merged`, `declined`) is read from the host at session start (startup and resume) and on `sync`, for every unfinished entry whose PR is not merged or declined yet. A change prints a line, and `merged`, `rc` and `declined` add an attention line for the session. The status never changes the entry status: `merged` stays a session event, after QA.

- GitHub: `gh pr view`, with the `gh` login.
- Bitbucket Cloud: the REST API, with `BITBUCKET_TOKEN` in the environment: a workspace or repository access token (Bearer), or an Atlassian API token with `BITBUCKET_USER` set to its account email (Basic). Without it, an attention line says the status was not read.

## Jira tickets

The `jira-ticket` skill drafts the Jira description of an entry, or of every entry without a tracker reference, into `<entry>/jira-ticket.md` from its template. It checks Jira for an existing ticket first and verifies every cause line in the code. It never creates or edits Jira issues. It runs in the main session only: the guard denies it to every subagent, and lets the main session write `jira-ticket.md` without asking (other agents are asked, backoffice managers denied).

## Setup in a project

1. Install the plugin from the `ddhq-mkpl` marketplace. Until a project has `.claude/backoffice.json`, every hook exits silently.
2. In the project, run `/backoffice:setup` once. It detects what git can tell (main checkout, branches, tracker keys in branch names, existing backlogs), asks for the rest (platforms, the MCP tools the agents may read, the screenshot folder, tracker), then:
   - writes `.claude/backoffice.json` (commit it: it is project configuration);
   - creates `<docs_root>/bugs/` and `<docs_root>/features/` with an empty `backlog.csv`, or validates an existing backlog;
   - adds the state folder (`.backoffice/`: queue, locks, logs with full session transcripts), the screenshot folder (`screenshots/` by default) and `.claude/settings.local.json` to `.git/info/exclude`;
   - merges into `.claude/settings.local.json` what background agents cannot ask for: `Edit` on both kind folders, the MCP tools enabled in `agent_tools`, and the docs root and state folder in `additionalDirectories`.

Run it again to change the configuration; rules the previous configuration produced and no longer needs are removed. `bm.py` calls need no permission rule: the guard hook allows its exact commands and nothing else. The BM agents inherit the session's MCP tools, but the guard lets them call only those in `agent_tools`.

Folders: `folders` in the config names each kind's folder (`bugs` and `features` for new projects). A config without `folders` keeps the kind names (`bugs`, `proposals`).

Requirements: Python 3.8+ as `python3`, git. Standard library only.

## Commands

```
bm.py submit                      packet on stdin (main session, through the handoff skills)
bm.py sync [--kind K] [--quiet]   dates from files, pr_status (not with --quiet), _finished/ and _closed/ moves, attention lines (never sets merged)
bm.py validate [--kind K] [--entry SLUG]
bm.py qa-report <entry>           validate <entry>/qa/results.json, write <entry>/qa_report.html
bm.py queue                       open BM work, stuck items flagged
bm.py queue requeue|drop IDS [--note TEXT]   user override of stuck items (always asks the user)
setup.py detect | apply           project setup (through /backoffice:setup)
bm.py packet|digest|images|evidence|next-annex|next-feedback ...   BM agents only
bm_report.py <run folder> | --all   monitoring report
```

## Board

While a Claude Code session is open in the project, the plugin's MCP server (`board`, [scripts/board_server.py](scripts/board_server.py)) serves a live board at `http://127.0.0.1:<port>/`. The address is shown when a session starts or resumes; ask Claude for the board, or call the `board_url` tool, to get it again. Each project has its own port, `board_port` in `.claude/backoffice.json`: setup picks a random free one in 8701-8799 the first time and keeps it on every later run, so the URL can be bookmarked and several projects can run their boards side by side.

- One page with a tab per kind; bugs use a red accent and proposals a blue one. The same filters apply to both tabs.
- Columns come from each kind's `board.columns` in [kinds.json](kinds.json). Rows whose status is in `board.hidden` (`closed` by default) are left off the board and out of the counts.
- It polls for changes every 2 seconds, so rows and documents update without a reload.
- Clicking a card opens the entry in a modal that lists its files. Markdown documents are rendered, images are shown, and logs appear as text. Back returns to the list, and Esc or a click outside closes the modal. The URL hash holds the view, so the browser's back button works too.
- It is read-only. It listens on 127.0.0.1 and accepts only `127.0.0.1` or `localhost` as the Host. It serves only files inside entry folders.
- Several sessions of one project share the port. If the serving session ends, another open session takes over within 5 seconds. With no session open, nothing is served.

## QA

QA runs in the main session, for bugs and proposals alike: it plans cases per platform, gets your approval, executes them, records evidence and results, and reports. The skill depends on `home_platform`:

- `/backoffice:qa-backend <entries>` (`backend`): designs the cases with the app in mind, runs the ones the app cannot reach, and sends the app cases to a frontend session.
- `/backoffice:qa-frontend <entries>` (any other): builds, runs and reports the repository's own entries, fixing no code.
- `qa-frontend-delegated`: fires on a `QA REQUEST` message from a backend session. The frontend repository needs the plugin enabled, not set up.

The shared procedure is `skills/qa/` (not a command). Platform rules live in `skills/qa/references/` (backend, Android, web; iOS cases go to you as a manual checklist).

Delegated flow: once the environment, account and fixtures are proven, the backend finds the tester session, writes a form into `qa/_delegated/R<n>.md` and sends `QA REQUEST` with its path. The frontend runs the cases, fills a copy in its scratchpad and answers `QA REPORT`. The backend copies the report and evidence into the entry, verifies on the server, and records the results. An obvious fix for a failure caused by the change is applied and re-sent; anything else is asked.

- Working files go in `<entry>/qa/`: `results.json`, `<CASE-ID>/` evidence and `notes.md`, `_shared/`, `_scripts/`, `_host/`, `_delegated/`. The guard lets the main session write there without asking.
- `bm.py qa-report <entry>` validates `results.json` and renders `<entry>/qa_report.html`. The skill publishes it as an artifact and keeps the link in `results.json`.
- The board shows the `qa` column and lists the files of `qa/` in the entry modal. The HTML report shows as text there; use the artifact link.
- QA ends in `merged` only when the PR merges. Failures stay in `qa`; `reopened` needs your word or a finding that needs re-planning.

QA screenshots go into `qa/<CASE-ID>/`. Screenshots for the other stages stay in the screenshot folder (`screenshots_dir`, `screenshots/` by default) until the next document event of their entry: the BM moves those the session took for the entry into `evidences/<stage>/` (`description`, `diagnosis` or `analysis`, `implementation`) as `<refs>_<title>_<screen>[_<state>].png` (`<title>_...` while the entry has no reference). `rename` renames them with the folder.

Migration: entries already in `implementation` need `qa-started` before `merged`. `sync` no longer sets `merged`; it prints an attention line when a branch is merged without QA.

## Worktrees

The docs root resolves to the main checkout, so worktree sessions use the same tree and the same locks. Setup adds the main checkout's docs root and state folder to `additionalDirectories`, so worktree sessions may write there. Run setup itself from the main checkout when the sandbox is on.

## Monitoring

Hooks append to `<state_dir>/logs/<date>_<session>/events.jsonl` and archive BM transcripts (SubagentStop) and the main transcript (SessionEnd). `bm_report.py` summarises submits, refusals, dispatches, BM cost (turns, tools, tokens), gate and guard decisions, and whether nudges were followed.

## Layout

```
kinds.json              per kind: statuses, events, fields, board columns, agent, handoff skill
config.example.json     project configuration template
agents/                 backoffice-manager-bugs, backoffice-manager-proposals
skills/                 setup, qa (shared QA procedure, report template, platform and delegation references), qa-backend (with the request form), qa-frontend, qa-frontend-delegated, create-pr (shared PR procedure, stack templates) and create-pr-<provider>, jira-ticket (main session only), backoffice-format (shared), bug-*/proposal-* handoff and file skills with templates
hooks/                  hooks.json and the hook scripts
scripts/                bm.py and its modules, setup.py, bm_report.py, board_server.py (MCP + HTTP)
.mcp.json               starts board_server.py with each session
templates/<lang>/       closure.md and labels written by bm.py
board/                  live board page (HTML, CSS, scripts, Markdown renderer), served by board_server.py
docs/                   POC analysis, peer reviews, v1 plan, backlog
```

Out of v1: a headless runtime ([docs/backlog.md](docs/backlog.md)).
