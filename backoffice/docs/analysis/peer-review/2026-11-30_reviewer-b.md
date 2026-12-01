# BM harness peer review B (2026-11-30)

- Reviewer: independent subagent B (Opus, effort xhigh), run in parallel with reviewer A; neither saw the other's work nor `POC_ANALYSIS.md`.
- Scope: static audit of the el-pibe-back BM harness (agents, skills, scripts, hooks, settings, rules, real entries and CSVs), plus a light pass over Claude Code sessions from 2026-11-23 to 2026-11-30.
- Report kept as delivered; not merged or edited.

---

## 1. Findings (most severe first)

Repo root for all paths: `/Users/dominikdimitrov/Rudo/Python/Django/Projects/elpibe_root/el-pibe-back`. Hook-log numbers come from `logs/backoffice/*/events.jsonl`, 2026-11-23 to 11-30. Hooks and scripts did not change that week (mtime 11-20 to 11-23), so their findings cover every run.

**F1 · high · correctness · `.claude/hooks/backoffice_exit_gate.py:31-34`**
- **Problem:** The gate checks the report header in `last_assistant_message`. BMs deliver their report through the `SubagentHandback` tool, so that field is empty.
- **Evidence:** `if not (event.get("last_assistant_message") or "").lstrip().startswith(header):`. Logs show 67 of 71 `bm.stop` events with an empty message, and 65 `gate.block` against 3 `gate.pass`.
- **Impact:** The gate blocks almost every run on a false positive. The same empty field breaks the monitoring:
  - `backoffice_monitor.py:37` never sees `Needs:`, so `ask_user` was logged once against about 15 real Needs answers.
  - `bm_report.py:290-297` marks every report header `INVALID` (23 of 23 in the `report.md` files) and counts `needs 0`.
- **Fix:** Read the report from `agent_transcript_path` (the last `SubagentHandback` input or the last text), or drop the header gate.

**F2 · high · 3 / correctness · `backoffice_exit_gate.py:25-29` vs `bug-backlog/SKILL.md:93`**
- **Problem:** The gate validates the whole CSV, so data that was already wrong blocks every run. The skill says such errors should be reported, not fixed.
- **Evidence:** The skill says `If an error is not yours to fix (pre-existing data), report it as Needs:`. Running `check_backlog.py docs/bugs` now prints:
  - `status 'closed' not in [...]`
  - `severity '' not in [...]`
  - `folder EPSE-199_logos-cortados-categorias has no row in backlog.csv`
- **Impact:** Every bugs run since 11-24 got a CSV block.
- **Fix:** Snapshot the error set at the BM's start and gate only on new errors, or check only the entry's row.

**F3 · high · 3 · `.claude/agents/backoffice-manager-bugs.md:12-15,41,96` (proposals agent same lines)**
- **Problem:** The write guard covers only `Write|Edit`. BMs also have Bash, and the procedures themselves need Bash writes.
- **Evidence:** The guard is matcher `"Write|Edit"`. The procedures say `copy them into <entry>/evidences/` and `mv` (`bug-backlog/SKILL.md:81`). Real runs:
  - Files written with `cat > diagnosis.md <<'EOF'`, `cat >> description.md`, `echo ... >> backlog.csv` and `sed -i` on the CSV.
  - A bugs BM ran `mv proposals/EPSE-222_… bugs/…`, writing outside `docs/bugs` (session 932580d0, 11-23 13:50).
  - Median Write/Edit count for event `new` is 0; all writes went through Bash.
- **Impact:** The rule "Write outside docs/bugs: never" and the rule "Edit the CSV with the Edit tool, one row at a time" (`bug-backlog:72`) are not enforced. CSV edits skip the Edit tool's stale-read protection.
- **Fix:** Add a Bash PreToolUse guard (allow read-only commands and the harness scripts only). Move cp, mv and CSV edits into scripts.

**F4 · high · 4 / correctness · `backoffice-handoff/SKILL.md:57-63`**
- **Problem:** The main session resolves the transcript path by hand, and the recipe is wrong.
- **Evidence:** The skill says `<project dir with every / replaced by ->` and `ls -t … | head -1`.
  - The real folder name also turns `_` into `-` (`elpibe_root` became `elpibe-root`).
  - `ls -t` picks whichever session was written last.
  - Hooks already receive `transcript_path`.
- **Impact:** 12 of 41 spawns checked had a wrong or unusable transcript:
  - 5 pointed at another session's transcript.
  - 3 had the session id redacted.
  - 3 contained "newest file from `ls -t`" instead of a path.
  - 1 had no transcript line.

  The BM then digests the wrong session. Details in Real usage.
- **Fix:** A hook or script writes `transcript_path` (and the session id) into the packet. The skill stops computing it.

**F5 · high · 2 · `.claude/hooks/backoffice_plan_approved.py:32-52` + `settings.json:8-15`**
- **Problem:** The plan-approved nudge runs but never reaches the model, and it over-matches.
- **Evidence:**
  - The hook logged `nudge.plan_approved` 9 times. No transcript has a `PostToolUse:ExitPlanMode` attachment or the text "hand off `plan-approved`".
  - Matching uses all rows: `hits = backlog.match_text(text, found)` has no status filter. One plan nudged three entries, including EPSE-198, which is deployed and in `_finished` (session 932580d0, 11-23).
- **Impact:** Plan approvals are caught only by the main session noticing them itself, often late: ExitPlanMode at 10:35 and 10:51 led to handoffs at 11:41 and 11:42 (sessions 1ead4188 and f2344df3, 11-24). The `bm_report` summary shows `nudged 0`.
- **Fix:** Queue the event and inject it on the next UserPromptSubmit or at Stop. Match only active statuses.

**F6 · high · 3 · `check_backlog.py:14-17`, `bug-backlog/SKILL.md:29-35`**
- **Problem:** There is no terminal state for "no code change", so sessions improvised.
- **Evidence:**
  - EPSE-199 ("already fixed"): the main session sent a `sync` event with facts, then told the BM to set `deployed` "knowing no PRO release exists" (session e4316f16, 11-23 14:47-14:50). The BM refused. Its row is now missing.
  - The 2x1 entry was set to `closed`, its severity left empty, and its folder moved to `_finished` (session c09fd26a, 11-30 13:57). The validator rejects that row.
- **Impact:** The bugs CSV is invalid today, and F2 blocks every run.
- **Fix:** Planned `closed` work (see section 4). Migrate the existing rows.

**F7 · high · 1/2/4 · `backoffice-handoff/SKILL.md:14,24-35`**
- **Problem:** Every event spawns a full LLM agent, even when the event only changes one CSV cell (`picked`, `planning-started`, `feedback-*`, `merged`, `reopened`, `deployed`).
- **Evidence:** The skill says `Spawn a fresh agent for each event.` Measured cost:
  - First turn is about 42K tokens of context for every event.
  - Median input tokens per run: `picked` 183K over 4 turns, `merged` 243K, `planning-started` 141K.
  - EPSE-229 got 6 spawns in 80 minutes (session ca3465e8, 11-30, from 13:55 to 15:14).
  - `picked` and then `diagnosis-done` came 4 minutes apart for one entry (session 932580d0, 11-23 13:34 and 13:38).
- **Impact:** The janitor comes early and often, contrary to the "late and quiet" goal.
- **Fix:** Add `backlog.py set <entry> <event>` (deterministic row change and validation) for row-only events. Spawn a BM only for document events, and batch pending events per entry.

**F8 · medium-high · correctness · `backoffice-handoff/SKILL.md:12`, `backoffice-manager-*.md:91,95`**
- **Problem:** Nothing locks the CSV, entry folders or temp files. The handoff rule only stops the main session from writing during a BM run.
- **Evidence:** The rule is `Never write entry files or backlog.csv while a BM works on that entry`. The digest path `"$TMPDIR/digest.md"` and the image dir `$TMPDIR/imgs` are fixed. Real usage:
  - 4 BMs ran at once (session 932580d0, 11-23 13:18).
  - 3 bugs `merged` BMs ran on one CSV (session f58a2252, 11-27 11:43).
  - `implemented` and `merged` ran 2 minutes apart on EPSE-216 (session 6e409c1e, 11-25 10:10 and 10:12).
  - Two BMs wrote `$TMPDIR/digest.md` in the same 10-minute window (session 932580d0).
- **Impact:** Lost updates, especially with Bash `sed`/`echo >>` edits (F3). Mixed digests.
- **Fix:** A per-root lock inside the CSV script. Serialize spawns per root. Name temp files `$TMPDIR/bm-<agent>-…`.

**F9 · high (for the port) · correctness · `.git/info/exclude` (`/docs/bugs/`, `/docs/proposals/`), `backlog.py:16-24`**
- **Problem:** Entry docs are not tracked by git, so they do not exist inside worktrees. Claude Code's worktree isolation also refuses writes to the main checkout.
- **Evidence:** The BM reported "Write tool refused: This session is isolated in the worktree" (session 1ead4188, 11-24 10:43). The user then created symlinks `elpibe_root/docs/{bugs,proposals}` at 11-24 12:18. The BMs wrote only after the main session left the worktree.
- **Impact:** Worktree workflows block BMs. No harness file covers this case.
- **Fix:** Configure the docs root as an absolute path independent of `CLAUDE_PROJECT_DIR`. Document the worktree case.

**F10 · medium · 1/3 · `backoffice-handoff/SKILL.md:27-35` vs `.claude/rules/sub-agents.md:6`**
- **Problem:** The handoff assigns haiku to 7 events. The project rule forbids going below sonnet/medium for workers, and BMs are workers.
- **Evidence:** The rule says `Never go below these unless the user explicitly overrides them.`
- **Impact:** The heaviest transcription runs use haiku. `plan-changed` medians 974K input and 19K output over 14 turns; `plan-approved` 778K and 32K. This is a judgment call (confidence medium): plan rendering is the most detail-sensitive step.
- **Fix:** Pick one policy. Use sonnet for `plan-*` and scripts for row-only events (F7).

**F11 · medium · 2 · `backoffice-manager-bugs.md:90-92`**
- **Problem:** The handoff happens inside the same turn that settles the phase, so the digest misses the conclusion.
- **Evidence:** The main session sent "Diagnosis facts (use these; the final summary message may not be in the transcript yet)" (session de084da0, 11-27 09:37).
- **Impact:** Documents lack the final conclusion, or the main session has to retype facts.
- **Fix:** Queue the event and spawn at the Stop hook, after the turn is written.

**F12 · medium · 3 · `bug-diagnosis/SKILL.md:25` vs `:9`, `proposal-analysis/SKILL.md:16` vs `:26`**
- **Problem:** The "Rule" sections tell the BM to do the work that the rest of each skill forbids.
- **Evidence:**
  - bug-diagnosis says `Analyze and diagnose the bug.` and also `you never diagnose`.
  - proposal-analysis says `Evaluate the impact of the proposal and perform a technical analysis` and also `it never performs or extends it`.
- **Impact:** Ambiguous instructions for the BM.
- **Fix:** Rewrite the Rule sections as transcription rules.

**F13 · medium · 3 · `backoffice-manager-bugs.md:102`**
- **Problem:** The bugs agent forbids file skills for other events, but the file skills say later events update them. The proposals agent has the correction rule; the bugs agent does not.
- **Evidence:** The bugs agent says `Other events need no file skill.` The file skills say `Any later event … update the file` (`bug-description:14`, `bug-diagnosis:14`, `bug-solution-report:14`). The proposals agent has it at `:103`.
- **Impact:** Corrections behave differently for bugs and proposals.
- **Fix:** Use one shared procedure, with the correction rule in one place.

**F14 · medium · 4 · `bug-backlog/SKILL.md:78-81`, `proposal-backlog/SKILL.md:79-91`**
- **Problem:** The sync is done by hand and is unreliable.
- **Evidence:**
  - It uses `origin/development` refs, while `proposal-backlog:91` forbids `fetch`, so the refs are stale.
  - `last_update` comes from file mtimes: one BM used 5 ad-hoc `stat`/`find`/`python -c` calls (session e4316f16, 11-23 14:48) and moved EPSE-202 backwards from 2026-11-20 to 2026-11-11.
  - Bugs ignore `.backoffice.json` (`:78`); proposals do not (`:79`).
  - The `_finished` 48h rule runs on a date-only field.
- **Impact:** Sync results vary between runs.
- **Fix:** A `backlog.py sync` script.

**F15 · medium · 3/4 · `bug-backlog/SKILL.md:45`, `proposal-backlog/SKILL.md:44`**
- **Problem:** The `last_update` rule is ambiguous.
- **Evidence:** It says `set last_update to the date of the latest change in the bug folder`. Row-only events (`picked`, `merged`) change no folder file. Writing the checkpoint changes the folder mtime.
- **Impact:** Results differ between runs.
- **Fix:** Set `last_update` = today on every row change, in the script.

**F16 · medium · 3 · `bug-plan/SKILL.md:14,42` vs `proposal-plan/SKILL.md:12,45`; `check_backlog.py:20` vs `bug-plan/SKILL.md:26`**
- **Problem:** Plan and annex naming is inconsistent, and the platform names do not map.
- **Evidence:**
  - Bugs allow only `plan-<platform>-annex-N.md`; proposals also allow `plan-annex-N.md`. Real result: EPSE-193 has `plan-backend-annex-1.md` but no `plan-backend.md`.
  - The CSV platform values are `{"apps", "web"}`, while the files are named `plan-ios.md`, `plan-android.md`, `plan-web.md` (EPSE-222). The mapping from `apps` to ios/android is undefined.
- **Fix:** One naming spec shared by both kinds, and a platform mapping in config.

**F17 · medium · 3 · undefined cases seen in real use**
- **Problem:** Several real situations have no rule, so sessions improvised:
  - **Bug and proposal swapped:** EPSE-222 moved from proposals to bugs. A proposals `sync` was used to delete the row "as a one-off exception to the never-delete rule" (session 932580d0, 11-23 13:51).
  - **Late Jira reference:** a folder was renamed from `no_jira_…` to `EPSE-229_…` (session ca3465e8, 11-30 15:15).
  - **Multi-reference folders:** `EPSE-203-205_…` holds `description_EPSE-203.md`. The naming rule is `{jira reference}_{bug title}` (bugs agent `:52`), and the CSV value is `"EPSE-203, EPSE-205"`.
  - **Non-deliverable documents:** `plan-annex-2.md` was renamed to `plan-deployment-pro.md` (session 0a96ddee, 11-23 14:54). The user granted an "Exception for this case only" (session 6e409c1e, 11-25 10:48). No event exists for such documents.
  - **Evidence names for no_jira entries:** `Q<ticket>-<n>` has no ticket number.
- **Fix:** Add explicit events or scripts: `reclassify`, `rename`, `doc-update`.

**F18 · medium · 3 · `backoffice-handoff/SKILL.md:14`**
- **Problem:** "Fresh agent per event" is not enforced.
- **Evidence:** A full `BM HANDOFF` packet was sent through SendMessage to an existing agent (session 217ca5c3, 11-27 17:26). The logs show 26 SendMessages against 47 spawns.
- **Impact:** One agent mixes events and checkpoints.
- **Fix:** A monitor or PreToolUse check that rejects a SendMessage whose body starts with `BM HANDOFF`.

**F19 · medium · 3 · `settings.json:101-104` vs `bug-backlog:71,79`, `proposal-backlog:70,79,82`, bugs agent `:96`**
- **Problem:** The procedures need commands the permission allowlist does not cover.
- **Evidence:** Procedures use `git branch -r --list`, `git branch -a --list`, `git log origin/development --grep`, `stat`, `cp`, `mv`. The allowlist grants only the harness scripts, `git branch [-r] --merged`, and `git rev-parse`.
- **Impact:** This week ran in auto mode, so the gap did not show. A plugin installed under default permissions could have background BMs denied or stalled. Judgment call, confidence medium.
- **Fix:** Wrap these commands in scripts and allowlist only the scripts.

**F20 · medium · 4 · real behaviour (no line, because the cause is F3)**
- **Problem:** BMs edited the CSV with GNU-style `sed -i 's/…'` on macOS, which fails there, then retried with `sed -i ''`.
- **Evidence:** Sessions b9dcd9ce (11-23 14:42), ca3465e8 (11-30 14:35), f58a2252 (11-25 10:17), de084da0 (11-27 09:38).
- **Impact:** Wasted turns, and CSV edits outside guard and protocol.
- **Fix:** Script-only CSV edits.

**F21 · medium · 1 · `transcript_digest.py:78-93`**
- **Problem:** The digest is not filtered to the entry and has no overall size limit.
- **Evidence:** A full digest is 160 KB (session ca3465e8) or 195 KB (session 932580d0, which covered 5 entries). It includes other entries' work and BM task notifications. The only cap is per tool result (`--max-result 1500`).
- **Impact:** Token waste, and wrong-entry content can leak into a document.
- **Fix:** Filter by the entry's slug, refs and branch plus a time window. Add an overall cap.

**F22 · low-medium · 1 · file skills**
- **Problem:** Each run reads the template plus one hard-coded sibling document.
- **Evidence:** `bug-diagnosis:29`, `bug-description:29`, `bug-solution-report:29` and `proposal-description:23` name a sibling. `EPSE-193…/diagnosis.md` alone is 11 KB. The base context is about 42K tokens per spawn; the share coming from inherited CLAUDE.md, rules and MCP tool schemas is a judgment call.
- **Impact:** Tokens per run. The sibling paths break once EPSE-193 moves to `_finished/`.
- **Fix:** Put the tone notes into the templates, and drop the sibling read.

**F23 · low · 3 · bugs/proposals agents `:4`, `settings.json:105-114`**
- **Problem:** The MCP tool list is duplicated in 3 places and is broader than any procedure.
- **Evidence:** `getGraphObject`, `getGraphContext`, `chat_message_search`, `sharepoint_*` appear in no step.
- **Fix:** Define the tool list once and keep only the tools the procedures name.

**F24 · low · correctness · `backoffice_monitor.py:61-63` vs `.claude/backoffice/README.md:80`**
- **Problem:** The README says only BM-related events are logged; the monitor logs every SendMessage.
- **Evidence:** Messages to browser-QA agents were logged (session 947d7f7b, 11-28 12:46).
- **Fix:** Log only messages whose recipient is in the BM state.

**F25 · low · correctness · `backoffice_write_guard.py:32-35`, `backoffice_exit_gate.py:41-45`**
- **Problem:** Both hooks swallow every exception (`except Exception: pass`), so an error means silent allow or pass.
- **Fix:** On error, the guard denies; the gate logs the error.

**F26 · low · correctness · `check_backlog.py:38-41,102-103,112`**
- **Problem:** The validator misses several mismatches:
  - A folder prefix that does not match `jira_reference`. Real case: the EPSE-216 row was `no_jira` and only a Needs round caught it (session 0a96ddee, 11-23 14:53).
  - The same slug existing in both the root and `_finished`.
- **Fix:** Add both checks.

**F27 · low · 3 · `backoffice-handoff:12`, `CLAUDE.md:25` vs `settings.json:97-100`**
- **Problem:** "The main session does not edit them" is advisory only. The permissions auto-allow main-session writes under `docs/**`, and the ownership hook warns only after the write.
- **Evidence:** The main session edited `diagnosis.md` and `description.md` (session b9dcd9ce, 11-23 14:39).
- **Fix:** Accept as advisory (the BMs need the allow rule), or deny in a PreToolUse hook when `agent_type` is empty.

**F28 · low · 2 · `backoffice-handoff:29`, `bug-backlog:54`**
- **Problem:** `planning-started` is redundant when plan mode is used, and several events never fired at all.
- **Evidence:**
  - `planning-started` was sent after the plan was approved, followed by `plan-approved` one minute later (session ca3465e8, 11-30 14:48 and 14:49).
  - `feedback-*`, `reopened` and `deployed` had 0 of 47 spawns all week.
  - Rows in `merged` since 11-03 never progressed. `_finished` moves happen only in a user-requested `sync`.
- **Fix:** Fold `planning-started` into `plan-approved`. Add a periodic or SessionStart sync script.

**F29 · low · correctness · `transcript_digest.py:87`, `extract_images.py:48-49`**
- **Problem:** Two small script edge cases.
- **Evidence:** `if a.since and ts < a.since` re-includes the boundary entry. The fallback image number `counter` shifts with `--since`.
- **Fix:** Use `<=`, and count images over the whole file.

**F30 · low · 3 · `backoffice-handoff:37` vs `:49`, `bm_report.py:231`**
- **Problem:** The sources override applies to "external sources", but the packet's `sources` line also carries local files, and the analyzer applies the override to any `sources`.
- **Fix:** Split the field into `sources_external` and `files`.

## 2. Cross-file contradictions

| A | B |
|---|---|
| `backoffice-handoff/SKILL.md:27-35`: haiku for picked, planning-started, plan-approved, plan-changed, feedback, merged/reopened/deployed, sync | `.claude/rules/sub-agents.md:6`: workers "by default sonnet and medium … Never go below these" |
| `bug-diagnosis/SKILL.md:9` "you never diagnose" | `bug-diagnosis/SKILL.md:25` "Analyze and diagnose the bug." |
| `proposal-analysis/SKILL.md:26` "never performs or extends it" | `proposal-analysis/SKILL.md:16` "perform a technical analysis" |
| `backoffice-manager-bugs.md:102` "Other events need no file skill." | `bug-description:14`, `bug-diagnosis:14`, `bug-solution-report:14` "later events … update"; `backoffice-manager-proposals.md:103` |
| `bug-backlog/SKILL.md:72` "Edit the CSV with the Edit tool" | Agent tools include Bash, and the guard covers only `Write\|Edit` (`backoffice-manager-bugs.md:12`) |
| `backoffice-manager-bugs.md:41` "never … Write outside docs/bugs" | Same guard gap; real `mv proposals/… bugs/…` (session 932580d0, 11-23 13:50) |
| `bug-backlog/SKILL.md:93` "rerun until exit 0 … pre-existing … report as Needs:" | `proposal-backlog/SKILL.md:99` "If it still fails after one fix round, stop"; `backoffice_exit_gate.py:25-29` blocks on any error |
| `bug-backlog/SKILL.md:78` sync ignores `.backoffice.json` | `proposal-backlog/SKILL.md:79` does not |
| `bug-backlog/SKILL.md:77` "For every row" | `proposal-backlog/SKILL.md:77` "except entries already in _finished/" |
| `bug-backlog/SKILL.md:80` `Needs: confirm deployed <ref>` | `proposal-backlog/SKILL.md:84` `Needs: deployed candidate <entry>` |
| `bug-backlog/SKILL.md:71` `git branch -r --list` | `proposal-backlog/SKILL.md:70` `git branch -a --list`; `settings.json:102-104` allows neither |
| `proposal-backlog/SKILL.md:91` "no … fetch" | `proposal-backlog/SKILL.md:80-83` relies on `origin/development` being current |
| `proposal-backlog/SKILL.md:57` `implemented` "No field by itself" | `proposal-backlog/SKILL.md:68` "`implemented` … except `platforms`" |
| `bug-plan/SKILL.md:14,42` annexes only `plan-<platform>-annex-N.md` | `proposal-plan/SKILL.md:12,45` also `plan-annex-N.md` |
| `check_backlog.py:20` platforms `{"apps","web"}` | `bug-plan/SKILL.md:26` `plan-ios.md`, `plan-android.md` |
| `backoffice-handoff/SKILL.md:57` "every / replaced by -" | Real folder `-Users-…-elpibe-root-el-pibe-back` (`_` is also replaced) |
| `backoffice-handoff/SKILL.md:14` "Spawn a fresh agent for each event" | Real: packet sent via SendMessage (session 217ca5c3, 11-27 17:26) |
| `backoffice_exit_gate.py:1` "block until the backlog is valid" | `backoffice_exit_gate.py:18` returns when `stop_hook_active` (blocks once only) |
| `.claude/backoffice/README.md:80` "Only BM-related events are logged" | `backoffice_monitor.py:61-63` logs every SendMessage |
| `.claude/backoffice/README.md:104` treats `agent_type` and `session_id` as unverified | Logs: `agent_type` present 71 of 71; the real unverified gap is `last_assistant_message`, empty 67 of 71 |
| `backoffice-manager-*.md:46` "The root holds only entry folders, `_finished/`, backlog.csv, backlog.html and README.md" | Real roots also hold `.claude/.cc-writes`, `.DS_Store` (the validator skips dot-names, so harmless) |

## 3. Port coupling inventory

| Item | Where | Should become |
|---|---|---|
| Roots `docs/bugs`, `docs/proposals` | `backlog.py:7-10`; agents `:15,19,24,46`; all skills; `check_backlog` usage lines | Config `kinds[].root`, absolute or project-relative; must work from worktrees (F9) |
| Script paths `.claude/backoffice/scripts/*` | Agents `:91,95,104`; `bug-backlog:91`; `proposal-backlog:96`; `backoffice_exit_gate.py:28`; `bm_report.py:20` | `${CLAUDE_PLUGIN_ROOT}/scripts` |
| `/usr/bin/python3` | Agents `:15,19`; `settings.json:12,22,32,43,54,65,76`; skills | `python3` from PATH, or a plugin launcher |
| `$CLAUDE_PROJECT_DIR` | Agent hook commands; `backlog.project_dir` | Plugin root plus a configured docs root |
| Transcript path recipe | `backoffice-handoff:55-63` | Hook-provided `transcript_path` |
| Log root `logs/backoffice` and the git-exclude step | `bmlog.py:13`; `README.md:39` | Config, set up at install |
| Jira: `EPSE-` examples, `no_jira`, `JIRA_REF` regex | Agents `:52`; `bug-backlog:19`; `proposal-backlog:23`; `backlog.py:11-13`; `check_backlog.py:40` | Config: tracker name, key regex, placeholder |
| Atlassian and M365 MCP tool names | Agents `:4,93`; `settings.json:105-114`; description skills | Optional "source adapters" listed in config |
| Spanish output and Spanish template headings (`Fases`, `Verificación`, `Decisiones`, `Preguntas abiertas`, `**Última revisión:**`) | Agents `:64`; all `assets/*.md`; `bug-plan:35-42`; `proposal-plan:38-45` | Config `language` plus per-language templates |
| Branches `development`, `master`, `origin/*` | `bug-backlog:33-34,60,79,81`; `proposal-backlog:32-33,58,82,85`; `backoffice-handoff:34` | Config `integration_branch`, `release_branch`, `remote` |
| Environments PRO, DEV; evidence suffixes `_pre`, `_pro`, `_dev` | `bug-backlog:34-35,62`; `proposal-backlog:33-34,60`; `backoffice-handoff:34`; bugs agent `:70` | Config `environments`, `production_env` |
| Platforms `apps`, `web`; plan names ios, android, web | `check_backlog.py:20`; `bug-backlog:37`; `proposal-backlog:36`; `bug-plan:26`; `backlog.html:23-24` | Config `platforms` with a file-name mapping |
| Severity and priority enums, with domain examples ("payments, order creation") | `check_backlog.py:18-19`; `bug-backlog:24-28`; `proposal-backlog:28` | Config `levels` per kind |
| Status enums and board columns | `check_backlog.py:14-17`; skills; `backlog.html:37-43`; `backlog.js:86` | Config `statuses`, transitions, columns |
| Kinds and title column names (`bug_title`, `proposal_title`, header order) | `backlog.py:7-10,39-42` | Config `kinds` |
| Exemplar paths EPSE-193, EPSE-200, EPSE-198 | `bug-description:29`; `bug-diagnosis:29`; `bug-solution-report:29`; `proposal-description:23` | Remove, or "newest sibling" chosen by a script |
| Board: `docs/backlog-frontend/*`, title "El Pibe", relative `../backlog-frontend/` | `docs/bugs/backlog.html:7-9,14`; proposals same | Plugin asset plus a generator script that reads the config |
| Project bans: no `make`, no DB queries | Agents `:39` | Keep generic ("no code or infra commands"), with a project extension hook |
| Event to model/effort table parsed from Markdown | `backoffice-handoff:24-37`; `bm_report.py:27-45` | Structured config (JSON or YAML) read by both |
| Permissions allowlist | `settings.json:96-115` | Plugin-documented allow rules (scripts only) |
| Masker interplay (session id redaction) | Real use: session de084da0 packets show `[REDACTED:36]` | Pass the transcript out-of-band (hook to file), not as text |
| Evidence naming `Q<ticket>-<n>_<env>.log` | Bugs agent `:70` | Config pattern |
| Folder naming `{ref}_{slug}`, `_finished` | Agents `:52`; `backlog.py:12,63-70`; READMEs | Config `folder_pattern`, `archive_dir` |

## 4. `closed` touch points

- **`check_backlog.py`:**
  - `STATUS` (`:14-17`) needs `closed`.
  - `LEVEL` (`:18-19`): bug severity is required, so decide what a closed row holds.
  - New checks: `closure.md` exists if and only if status is `closed`; the reason is in the enum; the folder location is consistent.
  - "Allowed only from created/diagnosis/analysis/plan" cannot be checked here, because the CSV keeps no previous status. It must be enforced in the event script.
- **`backlog.py`:** a new event or transition script; `entries()` users (hooks) should skip `closed`.
- **`bug-backlog/SKILL.md`:** status list `:29-35` ("each one starts where the previous one ends"); events table `:49-64`; apply steps `:66-73`; sync `:75-86` (move `closed` to `_finished`? attention lines?); "deployed final" wording.
- **`proposal-backlog/SKILL.md`:** `:29-34`, `:46-62`, `:64-73`, `:75-91`.
- **Agents:** events lists (bugs `:85`, proposals `:85`); lifecycle `:54-60`; step 5 mapping `:97-102`; contract `_finished` line `:34`; root-contents line `:46`.
- **`backoffice-handoff/SKILL.md`:** description `:3`, events table `:24-35` (cue and model), packet `facts` (reason, note), and the `Needs:` flow.
- **New `closure.md` template:** a skill asset, or written by the script.
- **Hooks:**
  - `backoffice_entry_mention.py:23` (nudges only `created`; fine).
  - `backoffice_plan_approved.py:33` (must exclude `closed` and `deployed`, see F5).
  - `backoffice_exit_gate.py` (picks up the check through `check_backlog`).
- **`bm_report.py`:** event table parse `:27-45`; Detection `wanted` `:186`.
- **Board:** `docs/bugs/backlog.html:37-43` and `docs/proposals/backlog.html:37-40` columns. `backlog.js:86` silently drops rows with unknown statuses.
- **READMEs:** `docs/bugs/README.md:3` and `docs/proposals/README.md:3` (the `_finished` sentence).
- **Data migration:** row `2x1-opciones-unidad-gratis-cobro` (status `closed`, severity empty, no `closure.md`); the missing EPSE-199 row (a `closed` candidate, reason `already-fixed`).

## 5. Real usage

Sessions read: 43 el-pibe-back transcripts mention the harness. The iOS repo has one session, which only mentions the harness through CLAUDE.md, and the Android repo has none, so the other repos never use it. Times below are local.

**Confirms static findings**
- **F1:** `last_assistant_message` is empty in 67 of 71 stops. BMs end with `SubagentHandback` (for example the BM in session e4316f16 handed back at 11-23 14:50). Gate blocks persisted through 11-30, so this is not a leftover of the 11-25 edits.
- **F4:**
  - Wrong session's transcript in the packet: session 1ead4188 at 11-24 11:41 (got f2344df3's) and 15:21 (got 1a95a969's); session f2344df3 at 11:42 (got 43d63522's); session 6e409c1e at 11-25 10:10 and 10:12 (got 9b24e4ca's).
  - Redacted session id `de08…[REDACTED:36]…04b7.jsonl` (session de084da0, 11-27).
  - Packet said "newest file from `ls -t`" instead of a path (session ca3465e8, 11-30 14:48-15:14), after the main session noted "The session id gets redacted in text" (14:39).
  - The 11-24 and 11-25 cases predate the 11-25 10:57 handoff edit; the 11-27 and 11-30 cases are after it, so the problem persists.
- **F5:** no ExitPlanMode hook output appears in any transcript. Plan-approved handoffs came about one hour late (sessions 1ead4188 and f2344df3, 11-24).
- **F3 and F20:** Bash heredoc writes, `sed -i` CSV edits, and a cross-root `mv`.
- **F7:** 6 spawns for EPSE-229 (session ca3465e8, 11-30). Per-event token medians are under F7.
- **F8:** concurrent BMs (session 932580d0 at 11-23 13:18; session f58a2252 at 11-27 11:43).
- **F11:** "final summary message may not be in the transcript yet" (session de084da0, 11-27 09:37).
- **F17:** reclassification, the folder rename, and per-case "exception" grants (sessions 932580d0, ca3465e8, 6e409c1e).
- **F18:** packet sent via SendMessage (session 217ca5c3, 11-27 17:26).

**Contradicts or softens static findings**
- **F19 permissions:** all Bash calls ran (auto mode), so the allowlist gap was invisible this week. It still matters for the plugin.
- **Compliance is good:** BMs invoked the right file skill in 33 of 34 document events, and ran `check_backlog` in 46 of 47 runs. Procedure adherence is not the problem; enforcement and triggers are.
- **Packet fields:** `plan_file` was populated in 10 of 10 nudge logs, so `planFilePath` parsing works.

**Only real usage reveals these**
1. **Worktree deadlock and symlink workaround (F9).** Sessions 1ead4188 and f2344df3 (11-24); BM report at 10:43; symlinks created at 12:18.
2. **The masker plugin redacts session UUIDs in packets.** This makes passing the transcript path as text impossible (session de084da0).
3. **The EPSE-199 row disappeared.** It was present after 11-23 14:50 and missing by 11-24 11:44. No Write, Edit or matching Bash call in any transcript removed it, so the cause is unknown (possibly a manual edit). The validator has flagged it in every bugs run since.
4. **The `closed` status gap drove a forced `deployed`.** EPSE-199 was pushed toward `deployed` (session e4316f16, 11-23 14:50). The main session wrote a "add a `closed` state" note in its scratchpad (14:55). Later an unsupported `closed` row was written (session c09fd26a, 11-30 13:57).
5. **The monitoring stack is blind.** It reports `nudged 0`, `needs 0` and `report header INVALID` everywhere, so it cannot measure the harness.
6. **Cost baseline.** About 42K tokens of context on every BM's first turn. Total input per run ranges from 141K (`planning-started`) to 1.07M (`analysis-done`).
7. **Forked or duplicated transcripts.** Sessions c09fd26a and cad3dbae contain identical BM timelines (11-30 10:56-13:57). The `ls -t` heuristic picks either one.

## 6. Overall assessment

The prompts and skills are detailed, and BMs follow them closely (right skill, validation run). Most failures come from what surrounds them: the exit gate, the plan-approved nudge and the monitor depend on hook data that is empty or never delivered, and the transcript-path step fails often. Enforcement does not match the rules: the guard ignores Bash, and the gate blocks on errors the BM did not cause. The trigger model is too fine-grained: a 42K-context agent runs for each event, many of which flip one cell. Moving row changes, sync, `last_update`, the transcript path and locking into deterministic scripts would cut cost and variance a lot. For the port, the biggest risks are worktrees, masker redaction, missing locks and the many hard-coded values in section 3; the `closed` work also needs a transition-aware event script, because the CSV cannot prove where a status came from.

One helper file was written for this review: `/private/tmp/claude-502/-Users-dominikdimitrov-ddhq-files-AI-plugins-ddhq-ai-marketplace/a596010a-6e5b-41af-bcca-fcfb00151af2/scratchpad/bmx.py` (transcript extractor). Nothing was written in the repo or in `~/.claude`.
