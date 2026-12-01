# BM harness peer review A (2026-11-30)

- Reviewer: independent subagent A (Opus, effort xhigh), run in parallel with reviewer B; neither saw the other's work nor `POC_ANALYSIS.md`.
- Scope: static audit of the el-pibe-back BM harness (agents, skills, scripts, hooks, settings, rules, real entries and CSVs), plus a light pass over Claude Code sessions from 2026-11-23 to 2026-11-30.
- Report kept as delivered; not merged or edited.

---

BM harness review (el-pibe-back), static plus light real-usage pass. Read-only. The only files written were the extractor scripts in `/tmp/claude-502/bmx/`.

Evidence sources:
- `logs/backoffice/*/events.jsonl`: 27 runs, 47 spawns, 71 `bm.stop`, 2026-11-23..30.
- Archived BM transcripts in `logs/backoffice/*/bm/` (47).
- Main sessions in `~/.claude/projects/...el-pibe-back/`.

Times are local (CET). `events.jsonl` timestamps are UTC, so add 1h. Hooks and scripts are unchanged since 11-23 12:11, so hook findings hold for the whole week. Agent and skill prompts changed on 11-25 10:57, so runs before then used the older prompts.

## 1. Findings (most severe first)

**F1 · high · correctness/3** · `.claude/hooks/backoffice_exit_gate.py:32`
- Problem: the gate reads `last_assistant_message`. BMs deliver their report through the `SubagentHandback` tool, so that field is empty. The header check fails almost every run.
- Evidence: `if not (event.get("last_assistant_message") or "").lstrip().startswith(header):`. Logs: 67 of 71 `bm.stop` have an empty message. 65 `gate.block` vs 3 `gate.pass`. 18 of 47 BM transcripts contain the gate text and hand back 2-3 times.
- Same blind spot in monitoring: `bm_report.py:253,290-297` (header "INVALID", `Needs:` count) and `backoffice_monitor.py:37,65`. Result: `ask_user` logged once, against about 17 real Needs-driven questions.
- Impact: extra turns in about 40% of runs. The header rule is not actually enforced. The analyzer's Interaction and Performance sections are wrong.
- Fix: parse the last `SubagentHandback` input from `agent_transcript_path`, in the gate and the analyzer. Otherwise drop the header check.

**F2 · high · 3** · `backoffice_exit_gate.py:25-29` vs `bug-backlog/SKILL.md:93`
- Problem: the gate validates the whole CSV and every folder (`check_backlog.py:71-114`). Any pre-existing error blocks every bugs run. The skill says to report such errors as `Needs:`.
- Evidence: gate text `"backlog.csv is invalid. Fix these errors, then re-run ..."`. Skill text `"If an error is not yours to fix (pre-existing data), report it as Needs:"`. The live check fails today: `row 22 ... status 'closed'`, `severity ''`, `folder EPSE-199_logos-cortados-categorias has no row`.
- Impact: every bugs BM since 11-27 is blocked. The main session keeps asking the user and sending "ignore EPSE-199".
- Fix: the gate compares errors before and after the run, or checks only the rows and folders the run touched.

**F3 · high · 3** · `.claude/agents/backoffice-manager-*.md:4,93`
- Problem: the tool list omits the primary Atlassian read tools. The procedure says to use `discover` then `executeRead`. That path fails, and the Atlassian server's own instructions say "Do not discover an operation you already have as a primary tool."
- Evidence: line 93 `"read issues with discover then executeRead"`. BM errors: `No such tool available: mcp__claude_ai_Atlassian_MCP__getJiraIssue`, and `executeRead getJiraIssue` returns `Insufficient scope`.
- Impact: every Jira fetch fails, which costs a `Needs:` round-trip each time.
- Fix: grant `getJiraIssue` and `searchJiraIssuesUsingJql` and call them directly. Drop `getGraphObject` and `getGraphContext`: no procedure uses them.

**F4 · high · 1/4** · `backoffice-handoff/SKILL.md:57-60`
- Problem 1: the stated path rule is wrong. The real folder also turns `_` into `-` (`elpibe_root` becomes `-...-elpibe-root-el-pibe-back`, see every `.backoffice.json`).
- Problem 2: `ls -t ... | head -1` returns whichever session wrote last. Parallel sessions and forks break it.
- Evidence: `"<project dir with every / replaced by ->"`.
- Impact: a wrong transcript gets digested, or the main session has to pass the path again.
- Fix: a SubagentStart hook writes the parent `transcript_path` to a file keyed by `agent_id`. `transcript_digest.py` reads that file, so the model never handles the path.

**F5 · high · 1** · `transcript_digest.py` (whole file); `backoffice-manager-bugs.md:90`
- Problem: the digest has no entry scope and no size cap. The first run for an entry digests the whole session.
- Evidence: measured full digests are 380,803 bytes / 5,945 lines (217ca5c3), 195,295 bytes (932580d0) and 159,700 bytes (ca3465e8). BMs then page through it with `grep -n "^## \|^ASSISTANT\|^USER" digest.md | ... head -150`.
- Impact: the largest token cost per run, and recall varies between runs.
- Fix: bound the digest window (packet `since`, or the first mention of the entry), cap its size, and offer an entry-keyword filter mode.

**F6 · high · 1/2/4** · `backoffice-handoff/SKILL.md:27-35`; `bug-backlog/SKILL.md:52-62`
- Problem: events that only change a row (`picked`, `planning-started`, `feedback-*`, `merged`, `reopened`, `deployed`) each spawn a full LLM agent. That agent loads about 15 KB of prompt plus the preloaded backlog skill to flip one cell.
- Evidence: the table spawns `haiku / medium` for each. On 11-27 at 11:43, four `merged` BMs ran at once (f58a2252).
- Impact: tokens and turns spent on work a script does deterministically. It also opens concurrent writers on one CSV.
- Fix: `backlog.py apply <entry> <event> [--branch ..]`, run by the main session or a hook. Spawn the BM only for document events.

**F7 · medium-high · 3** · `backoffice-manager-bugs.md:12,40`; `bug-backlog/SKILL.md:72`
- Problem: the guard matches only `Write|Edit`. BMs write through Bash.
- Evidence: rules `"Write outside docs/bugs"` (never) and `"Edit the CSV with the Edit tool, one row at a time"`. Seen in logs:
  - `sed -i` (the GNU form fails on macOS and gets retried with `-i ''`), `printf ... >> docs/bugs/backlog.csv`, `cat > evidences/...`.
  - The bugs BM ran `mv proposals/EPSE-222_... bugs/...`, which writes outside its root.
  - The bugs BM appended to another entry's file (`cat >> EPSE-193_.../description.md`), against `:24 "work on one entry per run"`.
- Impact: the scope rule cannot be enforced, and the CSV is edited in non-deterministic ways.
- Fix: route all CSV and checkpoint writes through a script. Add a Bash PreToolUse guard for redirection, `mv`, `cp` and `sed -i` targets outside the root.

**F8 · medium · 3/1** · `backoffice-handoff/SKILL.md:30-31` vs `.claude/rules/sub-agents.md:6`
- Problem: the handoff table puts `plan-approved` and `plan-changed` on haiku. The project rule forbids going below sonnet/medium for workers.
- Evidence: `| plan-approved | ... | haiku / high |` vs `"Never go below these unless the user explicitly overrides them."`.
- Fit (judgment, confidence medium): plan rendering is the most demanding faithful transformation (145-line template, "keep every step"), yet it runs on haiku. Meanwhile a one-cell `picked` gets a full agent.
- Fix: run doc events on sonnet and replace row events with the script (F6).

**F9 · medium · 3** · `bug-backlog/SKILL.md:33,55,59`
- Problem: approving the plan and starting implementation are one transition. No event moves the row to `implementation` when the branch is created later.
- Evidence: `:55` `"If the fix branch exists, status → implementation ...; otherwise leave status and return Needs: branch"`. `:59` `implemented | No row change`. `:33` `implementation: starts with the implementation (before its first step runs)`. `:62` in the agent says a branch "must exist before the implementation starts", which a janitor cannot enforce.
- Impact: entries stay stuck in `plan` or `analysis`, or a `Needs:` round-trip follows.
- Fix: add an `implementation-started` event (or `implemented` sets the status and branch), handled by the script.

**F10 · medium · 3** · lifecycle definitions in both agents and both backlog skills
- Problem: cases met in real use have no rule, so they are handled through free-text `facts` and SendMessage exceptions.
- Cases:
  - Reclassifying a proposal as a bug.
  - Assigning a Jira key to a `no_jira` entry, which means renaming the folder, row and links.
  - Closing without a code change.
  - Cross-entry links.
  - Non-deliverable documents (rule added after the fact on 11-25).
  - Multi-ticket entries (`EPSE-203-205_...` with `description_EPSE-203.md`).
  - `sync` with an `entry:` line, although `bug-backlog:77` defines it as "no entry".
- Impact: improvisation, and rule exceptions granted through SendMessage.
- Fix: define events or scripts for `reclassify`, `rename-ref`, `closed`, `link`.

**F11 · medium · 3** · `backoffice-manager-bugs.md:102` vs `bug-description/SKILL.md:14`, `bug-diagnosis/SKILL.md:14`, `bug-solution-report/SKILL.md:14`, `backoffice-manager-proposals.md:103`
- Problem: the agent says other events need no file skill. The file skills say later events update their file. Only the proposals agent states the update rule.
- Evidence: `"Other events need no file skill."` vs `"Any later event where the session brings new facts ... update the file"`.
- Related: digest skip lists differ. Bugs agent `:90` lists events. Proposals agent `:90` says `"Skip for sync and for events needing no session content"`, which is undefined. `planning-started` and `reopened` are in neither list.
- Fix: one explicit event-to-skills table with digest yes/no, in one shared file.

**F12 · medium · 2** · `backoffice_plan_approved.py:33-36,46-48`
- Problem: the nudge names every entry the plan text mentions, plus the entry on the current branch, in any status. The text always says `plan-approved`, even for entries already in implementation, where `plan-changed` applies.
- Impact: misleading or unnecessary nudges (see Real usage).
- Fix: drop entries that are `deployed` or in `_finished/`. Map status to the event: pre-plan statuses get `plan-approved`, `implementation` and `merged` get `plan-changed`. Prefer the branch match over a bare mention.

**F13 · medium · 1/4** · handoff packet (`SKILL.md:43-53`); `proposal-implementation-report/assets/implementation_report.md:3`
- Problem: outputs each phase needs are not required in the packet: definitive severity for `diagnosis-done`, priority for `analysis-done`. The implementation report template asks for "nivel de impacto (bajo, medio o alto)", which no phase or column records.
- Impact: recurring `Needs:` round-trips (see Real usage).
- Fix: add required packet fields `severity:` and `priority:` per event. Drop impact from the template or capture it in `analysis.md`.

**F14 · medium · 4** · repetitive manual work across the backlog and file skills
- Done by hand every run:
  - `last_update` from folder mtime, with ad-hoc `stat -f`, `find` and inline python.
  - `report_date` today.
  - Checkpoint JSON written with `printf`, `sed` or python. BSD sed failed: `sed: 1: ".backoffice.json ": invalid command code`.
  - Single-row CSV edits.
  - The `sync` mtime loop over all rows, git merge evidence, the 48h rule.
  - Next free annex number, folder rename plus link rewrite, branch existence check.
- Evidence: 66 `check_backlog.py` calls, 98 `cd`-prefixed Bash calls and multiple `python3 -c` date scripts across 47 BM transcripts.
- Fix: one `bm.py` CLI with `apply`, `checkpoint`, `sync`, `next-annex`, `rename`, `finish`.

**F15 · medium · 1** · agents and skills duplicated per type
- Problem: the bugs and proposals agents are about 95% identical (8,174 and 8,623 bytes). So are the backlog skills (6,706 and 6,821), the plan skills and the plan templates.
- Impact: double maintenance and drift; F11, F17 and the C-table rows come from this.
- Fix: one parameterized agent and skills, with a per-type config (statuses, level column, file names).

**F16 · medium · 1** · `bug-description/assets/description.md`, `bug-diagnosis/assets/diagnosis.md`, `proposal-*/assets/description.md|analysis.md`
- Problem: the templates are one `{{...}}` paragraph each. The real structure (header block `**Título:**`/`**Tipo:**`/..., `## Información faltante / inconsistencias`) is copied from a hard-coded sibling read every run (e.g. `bug-description/SKILL.md:29`).
- Evidence: diagnosis section names vary across EPSE-193, EPSE-227 and EPSE-229.
- Impact: extra reads every run and inconsistent structure.
- Fix: put the real skeleton in `assets/` and drop the sibling read.

**F17 · medium · correctness** · `bug-plan/SKILL.md:14,42` vs `proposal-plan/SKILL.md:12,45`
- Problem: bugs define no annex for the main plan, while proposals allow `plan-annex-N.md`. Plan file names use android/ios/web/backend, but the CSV uses `apps`/`web`, and no mapping is written down.
- Evidence: `docs/bugs/EPSE-193_.../plan-backend-annex-1.md` exists with no `plan-backend.md`. EPSE-216 has `plan-annex-1` and `plan-annex-3` (2 was renamed).
- Fix: one annex rule, plus an explicit platform-to-CSV mapping in config.

**F18 · medium · 3** · scripts and guard resolve the docs root through `CLAUDE_PROJECT_DIR`
- Problem: `/docs/bugs/` and `/docs/proposals/` are git-excluded (`.git/info/exclude:33-34`), so worktrees have no docs tree. BM writes from worktree or fork sessions fail.
- Fix: resolve the docs root to the main checkout (`git rev-parse --git-common-dir`) in the scripts, guard and gate.

**F19 · medium · 3** · cross-cutting: Bash permission allowlist vs procedures
- Problem: the allowlist misses commands the procedures require. It allows only `git branch --merged *`, `git branch -r --merged *`, `git rev-parse *` (`settings.json:102-104`). The procedures need `git log origin/development --grep` (`bug-backlog:79`), `git branch -r --list` (`:71`), `git branch -a --list` (`proposal-backlog:70`), `mv` (`:85`), `stat` (`:79`), `cp`.
- Behaviour in background agents with unlisted Bash (auto-deny or not) is a judgment call, confidence medium.
- Fix: the script owns these commands, so the allowlist reduces to `python3 <plugin>/scripts/*`.

**F20 · low-medium · 2** · `backoffice-handoff/SKILL.md:29`
- Problem: `planning-started` carries little value and fires late. Planning is visible only once ExitPlanMode is called.
- Fix: drop the event (`plan-approved` from `diagnosis` is allowed), or let the script handle it.

**F21 · low · 3** · `backoffice-handoff/SKILL.md:12` vs `settings.json:97-100`
- Problem: the "main session never writes entry files" rule is only a warning. Permissions grant the main session `Write(docs/bugs/**)`, and `backoffice_ownership_warning.py` is PostToolUse, so it fires after the write.
- Fix: a PreToolUse ask or deny in the main session, unless the user asked for the edit.

**F22 · low · correctness** · `transcript_digest.py:87`
- `ts < a.since` includes the checkpoint entry again, so one entry is duplicated per run.
- There is no size guard (see F5).
- System-reminder stripping applies to user text only; tool results keep them.

**F23 · low · correctness** · `backoffice_exit_gate.py:41-44`, `backoffice_write_guard.py:32-35`
- Problem: both fail open. `except Exception: pass` means a bad argument or import error silently allows the stop or the write.
- Fix: the guard should deny when it cannot decide. The gate may stay fail-open but should log the error.

**F24 · low · 1** · `bm_report.py:27-45`
- Problem: the analyzer regex-parses the prose of the handoff skill (table plus the "Sources override ... run the event on X / Y" sentence). Any rewording silently breaks it.
- Fix: move the event, model and effort table to a structured config read by both the skill and the analyzer.

**F25 · low · 2** · `backoffice_entry_mention.py:23-29`
- Problem: the nudge fires on every prompt that names a `created` entry, with no dedupe, until the status changes. "If the user is picking it up" is left to judgment.
- Observed: in the logged cases it fired correctly.

**F26 · low · board** · `docs/bugs/backlog.html:37-43`
- Problem: the columns list statuses explicitly, so rows with any other status disappear without warning. The `closed` row 22 is invisible today.
- Fix: add a catch-all column.

## 2. Cross-file contradictions

| # | A | B |
|---|---|---|
| C1 | `backoffice-handoff/SKILL.md:30-31` `plan-approved \| haiku / high` | `.claude/rules/sub-agents.md:6` "by default sonnet and medium ... Never go below these" |
| C2 | `bug-backlog/SKILL.md:93` "pre-existing data, report it as Needs:" | `backoffice_exit_gate.py:27-29` blocks: "Fix these errors, then re-run" |
| C3 | `bug-backlog/SKILL.md:93` "fix each and rerun until exit 0" | `proposal-backlog/SKILL.md:99` "If it still fails after one fix round, stop and report" |
| C4 | `backoffice-manager-bugs.md:102` "Other events need no file skill." | `bug-description/SKILL.md:14`, `bug-diagnosis:14`, `bug-solution-report:14` "Any later event ... update"; `backoffice-manager-proposals.md:103` |
| C5 | `backoffice-manager-bugs.md:90` explicit digest-skip list | `backoffice-manager-proposals.md:90` "Skip for sync and for events needing no session content" |
| C6 | `backoffice-manager-*.md:93` "read issues with discover then executeRead" | Atlassian MCP server instruction "Do not discover an operation you already have as a primary tool"; tools at `:4` lack `getJiraIssue` |
| C7 | `bug-plan/SKILL.md:14` annexes only `plan-<platform>-annex-N.md` | `proposal-plan/SKILL.md:12,45` also `plan-annex-N.md` |
| C8 | `bug-backlog/SKILL.md:78` "Ignore .backoffice.json" | `proposal-backlog/SKILL.md:79` (no such exclusion) |
| C9 | `bug-backlog/SKILL.md:77` "For every row" | `proposal-backlog/SKILL.md:77` "except entries already in _finished/" |
| C10 | `proposal-backlog/SKILL.md:91` "no ... fetch" | `bug-backlog/SKILL.md:82` only "Never use git write commands" |
| C11 | `bug-backlog:71` `git branch -r --list`; `proposal-backlog:70` `git branch -a --list` | `settings.json:102-104` allowlist has neither |
| C12 | `backoffice-handoff/SKILL.md:57` "every / replaced by -" | real dir `-...-elpibe-root-el-pibe-back` (from `elpibe_root`) in every `.backoffice.json` |
| C13 | `bug-backlog/SKILL.md:33` `implementation` starts "before its first step runs" | `bug-backlog/SKILL.md:55` sets `implementation` at `plan-approved` |
| C14 | `bug-backlog/SKILL.md:51` `new`: "report_date today" | `docs/bugs/backlog.csv:5` EPSE-193 `2026-09-14` = Jira creation date (description "fecha de creación del ticket Jira") |
| C15 | `backoffice-handoff/SKILL.md:12` main never writes entry files | `settings.json:97-100` grants `Write/Edit(docs/bugs/**)` to every session |
| C16 | `backoffice-manager-bugs.md:24` "one entry per run" | `bug-backlog:77` `sync` touches all rows |
| C17 | `.claude/backoffice/README.md:115` "The scripts hold no project paths" | `backlog.py:7-10` hard-codes `docs/bugs`, `docs/proposals`; `bmlog.py:13` `logs/backoffice` |
| C18 | `.claude/backoffice/README.md:104` "unverified ... BM frontmatter hooks receive the parent session_id" | logs: frontmatter-gate events land in the parent run folder (verified) |
| C19 | `check_backlog.py:15` statuses lack `closed` | `docs/bugs/backlog.csv:22` `...,closed,no,` |

## 3. Port coupling inventory

| Item | Where | Should become |
|---|---|---|
| Roots `docs/bugs`, `docs/proposals` | agent frontmatter `:15,:19`; prompts; `backlog.py:7-10`; `settings.json:97-100`; skills | plugin config (`types[].root`) |
| `/usr/bin/python3` | agents `:15,:19,:91,:95,:104`; `settings.json` hooks; skill Validate sections | `python3` from PATH, or `${CLAUDE_PLUGIN_ROOT}` launcher |
| `$CLAUDE_PROJECT_DIR/.claude/hooks/...`, `.claude/backoffice/scripts/` | agent frontmatter; `settings.json:12-76`; prompts | `${CLAUDE_PLUGIN_ROOT}/hooks\|scripts` |
| Docs root via `CLAUDE_PROJECT_DIR`/cwd | `backlog.py:16-24` | git-common-dir main checkout (worktree-safe) |
| `logs/backoffice` + `.git/info/exclude` | `bmlog.py:13`; README:39 | config plus install step |
| Transcript dir `~/.claude/projects/<mangled>` | handoff `:57-63`; `bm_report.py:70` | hook-provided `transcript_path` |
| Jira: `no_jira`, ref regex, `EPSE-*` examples | `backlog.py:11,13`; agents `:52`; skills (siblings `EPSE-193`, `EPSE-200`, `EPSE-198`) | config `tracker.key_regex`, `tracker.none_token`; no hard-coded sibling paths |
| Atlassian and M365 tool names | agents `:4`; `settings.json:105-114`; skills External sources | optional source connectors in config |
| Spanish doc language and section names (`Información faltante / inconsistencias`, `Material de referencia`, `**Última revisión:**`, `Desviaciones respecto al plan`, plan template headings) | agents `:64`; all `assets/`; skills | locale setting plus localized templates |
| Branches `development`, `master`, remote `origin` | `bug-backlog:33,60,79,81`; `proposal-backlog:32,58,81-85`; handoff `:34` | config `branches.integration`, `branches.release`, `remote` |
| Environments PRO/DEV, `_pre` | `bug-backlog:34-35,62`; `proposal-backlog:34,60`; handoff `:34`; agent `:70` (`Q193-1_pre.log`) | config `environments` (dev, prod), evidence naming pattern |
| Platforms `apps`, `web`; plan names ios/android/web/backend | `bug-backlog:37`; `proposal-backlog:36`; `check_backlog.py:20`; `backlog.js:9`; `backlog.html` checkboxes; `bug-plan:26,41` | config `platforms` plus file-name mapping |
| Status and level enums | `check_backlog.py:14-19`; backlog skills; `backlog.html:35-43` | per-type config consumed by validator, skills and board |
| Evidence naming `Q<ticket>-<n>_<env>.log` | `backoffice-manager-bugs.md:70` | config pattern |
| macOS `stat -f %Sm -t` | `proposal-backlog:79` | script (portable) |
| `make` ban | agents `:39` | generic "no build or deploy commands" or config |
| Board `../backlog-frontend/`, title "El Pibe" | `docs/*/backlog.html:7-9,14` | plugin asset plus `project.name` |
| Model and effort per event | handoff `:24-37` | config (and resolve C1) |
| Interplay with other ddhq plugins: masker redacts session ids; basic-setup git guard false-positives; `DDHQ_ALLOW_GIT` | `settings.json:3`; real usage | document the dependency; scripts avoid passing ids through the model |
| `docs/*/README.md` (Spanish, agent names) | `docs/bugs/README.md:7` | generated at install |

## 4. `closed` touch points

- `check_backlog.py:14-17`: add `closed` to STATUS. `:18`: bugs severity is required, so either allow it empty for `closed` or keep the last value. Add a check that `closure.md` exists for `closed` rows.
- The validator cannot enforce "only from created/diagnosis/plan|analysis" because it has no history. The planned `apply` script must enforce the transition.
- `bug-backlog/SKILL.md`: status list `:29-35`, event table `:47-64`, the `deployed` "Final" wording `:35,62`, the sync `_finished/` rule `:81` (requires deployed plus git merges; `closed` needs its own move rule), attention lines `:83-85`.
- `proposal-backlog/SKILL.md`: same sections `:29-34`, `:46-62`, `:73-89`.
- Agents: event lists `:85`, lifecycle `:54-60`, Contract "Move folders to `_finished/`" `:34`, step-5 skill mapping `:97-102`, report format.
- `backoffice-handoff/SKILL.md`: event table and cue `:24-35`, model row. `bm_report.py` picks the event up only if the row keeps the table format.
- New closure writer: a skill plus `assets/closure.md` (reason enum, note), or a script. Decide whether `description.md` / `diagnosis.md` "Estado conocido" gets updated.
- `backoffice_plan_approved.py` and `backoffice_entry_mention.py`: skip `closed` entries in matching (`backlog.match_text` has no status filter).
- Board: `docs/bugs/backlog.html:37-43`, `docs/proposals/backlog.html:37-42` need a `closed` column; today the row is invisible.
- `docs/bugs/README.md:3`, `docs/proposals/README.md:3`: `_finished/` wording. `CLAUDE.md:25` if the lifecycle is described there.
- Existing data: `docs/bugs/backlog.csv:22` (`closed`, empty severity) needs `closure.md` in `_finished/no_jira_2x1-opciones-unidad-gratis-cobro/`. EPSE-199 (no row, folder still in root) is a closure candidate.

## 5. Real usage

Totals 11-23..11-30: 47 spawns in 19 sessions, about 17 Needs-driven `AskUserQuestion` calls. No BM use in the iOS session c9c6e302 (a text match only), and no Android sessions after 11-23. One broad grep on the iOS file was denied by the auto-mode classifier; that pass used the extractor only.

Confirms static findings:
- **F1, gate always blocking.** All week (hooks unchanged since 11-23). Example: ca3465e8, 11-30 14:08-15:15, where every BM stop logged `gate.block` with empty `last_assistant_message`.
- **F3, Jira.** 932580d0, 11-23 13:20: "All 4 agents failed to read the Jira tickets ... (404 / 'Insufficient scope')". ca3465e8, 11-30 15:15: "Skip the Jira read ... don't retry Atlassian".
- **F2, validator noise.**
  - de084da0, 11-27 08:56: the user was asked about EPSE-199.
  - f58a2252, 11-27 11:44: asked again.
  - 217ca5c3, 11-27 15:32: "EPSE-199 missing row: pre-existing ... leave it".
  - cad3dbae, 11-30 13:57: "Ignore EPSE-199".
  - ca3465e8, 11-30 14:09: asked about row 22 `closed`.
- **F10, undefined cases.**
  - Reclassification: 932580d0, 11-23 13:50-13:51. The bugs `new` packet told the BM to `mv` the folder out of `docs/proposals`. The proposals `sync` deleted the row "as a one-off exception to the never-delete rule".
  - Rename on a new Jira key: 0a96ddee 11-23 14:53 (EPSE-216), de084da0 11-27 09:36 (EPSE-228), ca3465e8 11-30 15:15 (EPSE-229).
  - Non-deliverable docs: 0a96ddee 11-23 14:54 (`plan-annex-2` renamed to `plan-deployment-pro.md`); 6e409c1e 11-25 10:42. That rule was added at 10:57, so this run used the older prompt.
- **`closed` demand recurs.** e4316f16, 11-23 14:49: "closed as no-code-fix, but the bug-backlog vocabulary has no finished status". The user forced `deployed` against the rule (14:50). cad3dbae, 11-30 13:57: "set to closed ... not yet a documented state".
- **F13, recurring Needs for decisions.** Severity: 932580d0 11-23 13:38. Priority: b9dcd9ce 11-23 14:41. Impact: 6e409c1e 11-25 10:11. Severity: cad3dbae 11-30 13:55 and ca3465e8 11-30 14:08.
- **F12, plan nudge noise** (local times).
  - 932580d0 13:18: three entries named, including the finished EPSE-198; no plan handoff followed.
  - 1ead4188 11:03: EPSE-202, -224, -216 named; only -224 was relevant.
  - 217ca5c3 12:32 and 947d7f7b 12:16: QA plans nudged EPSE-193; no spawn followed.
- **F20.** ca3465e8: ExitPlanMode 14:45/14:46, then `planning-started` 14:48 and `plan-approved` 14:49. Status `plan` lasted one minute.
- **F7, Bash writes and cross-entry edits.**
  - 932580d0 11-23 13:50: bugs BM ran `mv proposals/...`.
  - de084da0 11-27 08:56: bugs BM ran `cat >> EPSE-193_.../description.md` during another entry's run.
  - CSV edited by `sed -i` (b9dcd9ce 11-23 14:42, c09fd26a 11-30 13:55) and by `printf/echo >>` (f58a2252 11-25 10:34, 217ca5c3 11-27 15:32).
- **F18, worktree.** f2344df3, 11-24 11:43-12:29: BM writes failed until "the session has left the worktree". cad3dbae, 11-30 14:00: "This session is a fork, and a guard blocks Write/Edit in the shared checkout".
- **F21.** b9dcd9ce, 11-23 14:39: the main session edited `bugs/EPSE-201.../diagnosis.md` and `proposals/EPSE-223.../description.md`. The warning only came afterwards.
- **Parallel writers on one CSV.** 932580d0, 11-23 13:18: 4 spawns. f58a2252, 11-27 11:43: 3 bugs plus 1 proposal. No lost update was traced. The EPSE-199 row vanished between 11-23 14:50 and 11-27 08:56, and no BM tool call names it. Cause untraced (manual edit possible).

Failures the static review alone would miss:
- **Masker redacts session ids.** ca3465e8, 11-30 14:39: "The session id gets redacted in text, so resolve the paths with these commands". BM tool output shows `…[REDACTED:36]…`. The packet's `transcript:` line cannot carry the id, which forces the `ls -t` heuristic (F4).
- **Fork sessions.** cad3dbae is a fork of c09fd26a. "Newest jsonl" is ambiguous between them.
- **Transcript lag.** de084da0, 11-27 09:37: "use these; the final summary message may not be in the transcript yet". The digest misses the conclusion the handoff is about, so `facts` grows to 3.5 KB (932580d0 13:38: 3,474 and 3,760 chars). That conflicts with handoff `:53` "only what the transcript doesn't show".
- **No idempotent resume after API errors.** 932580d0, 11-23 13:43/13:44: "Retry after API connection error ... Check first what you already wrote".
- **SendMessage used beyond Needs.** 217ca5c3, 11-27 17:26: a full `BM HANDOFF` packet sent to a running agent. 932580d0, 13:40: an extra document update was asked for. This conflicts with handoff `:14` "Spawn a fresh agent for each event" and `:75`.
- **basic-setup git guard (then v0.15.1).** It blocked BM read commands: `test -f` and `find -type f` ("--force / -f detected"), `git branch -a --list`, and even the `transcript_digest.py` call ("this git command requires explicit user instruction"). Seen in logs 1ead4188, f2344df3 and e4316f16, 11-23/24.

## 6. Overall assessment

The design is sound: background janitor, per-entry checkpoint, file skills that only transcribe, a validator and a monitor. Enforcement does not match it. The exit gate checks a field that is always empty, the write guard misses Bash, and the validator punishes errors the BM did not cause. Together these produce most of the extra turns and user questions seen in real use.

Efficiency is lost in two places. Full LLM agents run for one-cell CSV changes, and every first-time entry gets an unbounded whole-session digest (up to about 380 KB). Hand-rolled date, CSV and checkpoint work shows up in nearly every BM transcript.

Tightness suffers from bugs/proposals duplication. That is the source of drift such as C3-C11. Real use also hit undefined lifecycle cases (reclassify, rename, close, non-deliverable docs) that were patched through `facts` and rule exceptions.

For the port, priorities in order:
1. Fix how reports are read and the gate's baseline.
2. Script every backlog, checkpoint and rename change behind one CLI.
3. Resolve the transcript path by hook, never through the model.
4. Merge the two agent and skill sets onto one config.
5. Add `closed`, `reclassify` and `rename-ref` as first-class events.
