# 2026-11-23 · 0a96ddee · EPSE-216 deploy strategy beyond the normal deploy

- Session: `0a96ddee`, 2026-11-23 14:44 to 14:54 local (about 10 minutes; the BM part runs 14:49:51 to 14:54:24).
- Main model and effort: `claude-opus-5-5`, effort `medium` (the transcript records carry `"effort":"medium"` on 52 records, `high` only on 2).
- Branch: `development` (checked out); the work concerns `bugfix/EPSE-216-slow-responses`.
- Entries touched: proposal `EPSE-216_cache-carta-redis` (new deployment document, backlog row repaired).
- BM runs: 1 spawn of `backoffice-manager-proposals`, event `plan-changed`, `haiku/high`, plus 2 resumes through SendMessage (one to answer a `Needs:`, one for a rename the user asked for). 3 activations in total.
- Harness version in force: the earlier, pre-2026-11-25 version that is not in git. The `backoffice-handoff`, `proposal-plan` and `proposal-backlog` bodies appear in full in the transcripts: event table with `plan-changed` defined as "An approved plan changes (platform feedback, PR changes)", `haiku/high` for plan events, `Needs:` answered through AskUserQuestion then SendMessage, and annexes named `plan-annex-N.md` with N the next free number. The basics git blocker (`basic-setup` 0.15.1) was still active inside BMs.

## Task

The user asked the main session to work out a deploy strategy for EPSE-216 beyond the normal `make pro_new`, by reading the git history with a focus on nginx changes. The main session found that the nginx site-confs are baked into the image but masked by the named volume `nginx:/config`, and it wrote a four-step pro deploy order around the existing `make nginx_reload_pro` target. The user then asked to "Document this as a separate deployment plan in the proposal folder", which is where the BM came in. So BM was central to the second half of this short session: the investigation was the main task, and recording its result was the last step. There was no other work going on in parallel, so the background design did not have a chance to keep the user on another task here.

## Harness timeline

| Local time | Actor | What happened | Note |
|---|---|---|---|
| 14:45:26 | user | "On epse-216. It needs a deploy strategy beyond normal (`make pro_new`). Look at the git history and focus on nginx changes." | Session opened in plan mode; plan mode exited with no plan file, so no `plan_approved` nudge. |
| 14:45:29 to 14:46:08 | main | Four Bash calls over git history and deploy files, then a full deploy-strategy answer. | Pure main-task work, no harness involvement. |
| 14:49:51 | user | "Document this as a separate deployment plan in the proposal folder" | The only trigger: the event table has no cue for an investigation result, so nothing fired until the user asked. |
| 14:49:54 | main | `ls` on `docs/proposals/*216*` to find the entry. | |
| 14:49:56 | main | "The main session doesn't edit proposal docs, so I'll hand this to the backoffice manager." Loads `backoffice-handoff`. | Ownership rule respected. |
| 14:49:59 | main | `ls -t ~/.claude/projects/.../*.jsonl \| head -1` for its own transcript path; output shows `0a96…[REDACTED:36]…9628.jsonl`. | D5. |
| 14:50:05 | main | Spawns `backoffice-manager-proposals`, `plan-changed`, `haiku/high`, packet with 1.1k chars of `facts`. | Event chosen by elimination (see I1). |
| 14:50:08 | main | Two-paragraph message to the user announcing what the BM will write. | |
| 14:50:12 to 14:51:27 | BM plan-changed | Reads the folder and checkpoint, runs the digest (13 KB), loads `proposal-plan`, reads the template, `plan-annex-1.md` and the digest, verifies the Makefile targets on the branch, reads `backlog.csv`, writes `plan-annex-2.md`, runs `check_backlog.py`, writes the checkpoint with `printf >`, one call blocked by the git blocker, one call grepping its checkpoint for `REDACTED`. | 13 calls, 88 s. |
| 14:51:33 | BM plan-changed | Report with `Needs: backlog row for EPSE-216_cache-carta-redis. None in backlog.csv. Row no_jira,...,cache-carta-redis,feature/EPSE-Manuel-redis-cache,...,implementation has no matching folder.` | |
| 14:51:33 | hook | `backoffice_exit_gate.py` blocks: "Your final message must start with the report header ...". | D1; the header was in fact correct. |
| 14:51:37 | main | AskUserQuestion "Is that row the same entry as EPSE-216?" with two options. | |
| 14:53:09 | user | Answers "Same entry, fix row". | 1 min 32 s of user time. |
| 14:53:14 | main | SendMessage with the answer and a directive "Keep its state. Do not add a new row. Re-run check_backlog.py and report." | |
| 14:53:16 | main | Relays the document part to the user while the row fix runs. | |
| 14:53:19 to 14:53:24 | BM (resume 1) | Read CSV, Edit the row, `check_backlog.py`, report `Needs: none`. | 4 calls, 11 s. Gate blocks again. |
| 14:53:27 | main | Second relay, restating that the plan is written and `plan.md` is unchanged, plus the row fix. | |
| 14:54:06 | user | "rename the plan to `plan-deployment-pro`" | Caused by the annex naming rule (see F2). |
| 14:54:10 | main | SendMessage to the same BM: rename, keep content, fix references, re-run the check. | Reuse of a finished BM for a non-event (I3). |
| 14:54:12 | main | Tells the user the rename is pending and that "the `-pro` name is slightly narrower than what's inside" (the file also covers dev). | Useful remark; user did not react. |
| 14:54:13 to 14:54:19 | BM (resume 2) | `mv` through Bash, grep for `plan-annex-2`, `check_backlog.py`, report. | 3 calls, 10 s. Gate blocks a third time. |
| 14:54:22 | main | `ls` to confirm the renamed file exists. | Main double-checks BM output. |
| 14:54:24 | main | Final relay. | |

## User-flow friction

**F1. A backlog reconciliation question landed on the user.**
What happened: the BM could not find a row for the entry and asked whether the legacy row `no_jira,...,cache-carta-redis,feature/EPSE-Manuel-redis-cache,...,implementation` was the same entry. The main session asked the user through AskUserQuestion at 14:51:37; the user answered "Same entry, fix row" at 14:53:09.
Evidence: BM report at 14:51:33 ("Same entry (fix its jira_reference/branch) or add a new row?"); AskUserQuestion at 14:51:37; answer at 14:53:09.
Impact: one user turn and about 1.5 minutes. Small, and the question was legitimate, but the evidence pointed one way: the row's `proposal_title` equals the folder slug `cache-carta-redis`, the folder is the only `cache-carta-redis` folder, and the branch `bugfix/EPSE-216-slow-responses` was known from git. The user was asked to confirm something the harness could have proposed as a fact with a single candidate.
Root cause: `proposal-backlog` step 1 matches rows strictly on `jira_reference` plus `proposal_title`, and has no rule for a row whose title matches but whose reference differs (a row created before the folder got its Jira key). The row was a pre-harness leftover.
Suggested fix: a backlog check (script) that, on first touch of an entry or on `sync`, lists orphan rows and orphan folders and proposes the single slug match. When there is exactly one candidate, apply it and report it as a line instead of a `Needs:`; ask only when there are zero or several candidates.

**F2. The document name did not match what the user asked for, so the user had to rename it.**
What happened: the user asked for "a separate deployment plan". The packet carried that as a fact, and the BM, following `proposal-plan` ("Annexes: `plan-annex-N.md` ..., N = next free number"), wrote `plan-annex-2.md`. It flagged the choice ("annex = next free generic number, name is my choice, rename if wanted"), and the user asked at 14:54:06 to rename it to `plan-deployment-pro`.
Evidence: BM Write at 14:51:15 to `plan-annex-2.md`; BM report at 14:51:33; user turn at 14:54:06; BM `mv plan-annex-2.md plan-deployment-pro.md` at 14:54:13.
Impact: one user turn and a third BM activation (18 s round trip). The lasting effect is worse than the turn: the file name and its H1 now disagree, and the annex numbering has a gap (see I2).
Root cause: the event model has no notion of a standalone document the user asks for (a deploy runbook, operations notes). The only plan-shaped slot for new content after approval is an annex, so a document that is not an amendment of the plan was forced into annex naming. The main session also did not pass a file name, although the user's wording ("separate deployment plan") implied one.
Suggested fix: an event such as `doc-requested` (or a `doc:` line in the packet) for user-requested documents, with the name taken from the user's words or proposed back before writing; and a fixed, named slot for deployment or runbook notes in the entry layout, since this need is generic.

**F3. BM chatter: five user-facing messages for one document.**
What happened: the main session sent five messages about the BM in 4.5 minutes (14:50:08, 14:53:16, 14:53:27, 14:54:12, 14:54:24), plus the AskUserQuestion. The 14:53:16 and 14:53:27 messages repeat each other ("The deployment plan is written to ... `plan.md` is unchanged."). The first one is a two-paragraph forecast of what the BM will write.
Evidence: the timeline entries above; the monitor's `report.md` measured the main relay at 496 chars.
Impact: low in a session this short, but the pattern scales badly: every resume produces a relay, and a forecast is sent before any result exists. The handoff skill's "Relay ... in 1-3 lines" was mostly respected in length but not in count.
Root cause: the relay rule covers the content of one relay, not when to relay. There is no rule to stay silent at spawn time or to merge a partial relay with the next one.
Suggested fix: one line at spawn ("Handed to BM: <entry> <event>"), then one relay per completed piece of work, and no relay of a part that is already relayed.

## Inconsistencies

**I1. `plan-changed` was used for a document that does not change the plan.**
What happened: the main session chose `plan-changed` for a new deployment document. In this session no plan was approved or changed; the content was an investigation result about deployment, which `plan.md` does not cover.
Evidence: spawn at 14:50:05 with `event: plan-changed`; the handoff skill at 13:49:56 UTC defines `plan-changed` as "An approved plan changes (platform feedback, PR changes)".
Impact: the event drove the naming (F2) and the model choice (`haiku/high`), and the backlog step for `plan-changed` ("Set `platforms` if the plan now touches other platforms") did not apply to anything. The BM still did the right thing with the content.
Root cause: no event fits "record a result the user asks to keep". The main session picked the closest one. This is a new variant of D8 (gaps in the event model).
Suggested fix: same as F2; also let the handoff skill say what to do when no event fits (ask, or use a generic documentation event) instead of leaving the choice to the model.

**I2. The renamed file still says "Anexo 2", and the annex numbering now has a gap.**
What happened: the rename instruction said "Keep the content as it is", so the H1 stayed `# Anexo 2 al plan backend: despliegue de nginx en pro y dev`. The BM grepped for `plan-annex-2` but not for "Anexo 2", and did not flag the mismatch. The next annex, written on 2026-11-24, became `plan-annex-3.md`, and its own text has to explain why: "Publica este plan como anexo `plan-annex-3.md`, ya que `plan-deployment-pro.md` es el «Anexo 2»."
Evidence: SendMessage at 14:54:10; BM Bash at 14:54:13 (`grep -rn "plan-annex-2"`); today's `plan-deployment-pro.md` line 1; `plan-annex-3.md` line 61.
Impact: a reader of the folder sees `plan-annex-1.md`, `plan-annex-3.md` and a `plan-deployment-pro.md` whose title says it is annex 2. Every later run that numbers annexes must special-case this file. The `-pro` suffix is also narrower than the content, which covers dev, as the main session pointed out at 14:54:12.
Root cause: renames are done by hand (Bash `mv`) with no rule that keeps file name, title and numbering coherent; and the main session's directive ("Keep the content as it is") overrode what the BM would otherwise have checked.
Suggested fix: a `move-entry`-style script for renames inside an entry that updates the H1 and references and reports numbering gaps; packets carry the user's request as a fact ("the user wants the file named plan-deployment-pro.md") rather than an instruction about content.

**I3. A finished BM was reused for a request that is not an event.**
What happened: the rename went to the already finished `plan-changed` agent through SendMessage. Its report kept the header `BM proposals: plan-changed · EPSE-216_cache-carta-redis` for what was only a rename.
Evidence: SendMessage at 14:54:10; BM report at 14:54:19; the monitor's `report.md` flags "SendMessage to acd3d2a4c64ee8217 without an open Needs (possible event reuse)".
Impact: none for the user (the rename took 18 s), but the audit trail now records a rename as part of a `plan-changed` run, and the handoff rule "Spawn a fresh agent for each event" says nothing about follow-up requests that are not events. Reuse was the cheap and sensible choice here: a fresh spawn would have cost about 41k tokens of context for one `mv`.
Root cause: no defined path for small follow-up edits (rename, typo fix) to an entry file the main session is not allowed to touch.
Suggested fix: allow a scripted path for mechanical follow-ups (rename, move) that the main session or a hook can call without an agent, and record it in the event log as its own operation.

**I4. The monitor misreads the run: it reports no `Needs:` and calls the answer to it "event reuse".**
What happened: the first report carried a `Needs:` line, and the first SendMessage answered it. The monitor's `report.md` says "needs 0" and "no Needs lines", and flags that SendMessage as "without an open Needs (possible event reuse)". It also marks the report header INVALID and lists only `plan-annex-2.md` and `backlog.csv` as files written, missing the checkpoint and the renamed file.
Evidence: `logs/backoffice/2026-11-23_0a96ddee/report.md`; BM report at 14:51:33.
Impact: anyone reading the monitoring output alone gets a wrong picture of this run: the one real user interaction is invisible, and a correct relay looks like misuse.
Root cause: the monitor reads the same empty `last_assistant_message` as the exit gate (D1), and tracks files only through Write and Edit (D3). This is a new consequence of D1 on the monitoring side, beyond the header check.
Suggested fix: read the report from the `SubagentHandback` tool input in the BM transcript, and track files written from the commit script or a post-run `git status` of the docs root.

**I5. The first report's backlog line was inaccurate.**
What happened: the first report said "backlog: no change (platforms stays empty, no other platform touched)". There was no row for the entry at all, which is what its own `Needs:` said, and the row that turned out to be the right one already had `platforms` = `apps web`.
Evidence: BM report at 14:51:33; CSV line read at 14:50:46 (`no_jira,2026-10-30,2026-11-20,cache-carta-redis,feature/EPSE-Manuel-redis-cache,,implementation,no,apps web`).
Impact: minor; the `Needs:` line carried the real information, and the main session relayed that.
Root cause: free-text report lines written by the model; no script prints the backlog line from the actual row state.
Suggested fix: let the commit script print the backlog report line (POC goal 4).

## Strengths and value added

**S1. Ownership was clean, and the handoff was fast.**
The main session refused to write the document itself ("The main session doesn't edit proposal docs, so I'll hand this to the backoffice manager.", 14:49:56) and spawned the BM 14 s after the user's request. No entry file was edited by the main session, and no ownership warning fired. The packet pointed to the source ("Content = the last assistant answer in the transcript before this handoff") instead of only restating it.

**S2. A faithful Spanish document in 88 seconds, with a fact check.**
The BM translated every point of the English answer at 14:46:08 into the Spanish annex: the volume-masking explanation, the four pro steps with the backup command, the `SECURE_PROXY_SSL_HEADER` ordering note, the dev equivalent and the certificate note. It copied the heading style of `plan-annex-1.md` ("Anexo N al plan backend: ..."), kept commands and identifiers verbatim, and checked on the branch that `nginx_reload_pro` and `nginx_reload_dev` really exist before documenting them ("source Makefile@bugfix/EPSE-216-slow-responses: confirmed"). Value: the user got a correct document without writing or reviewing it.

**S3. The BM found and fixed a latent backlog defect.**
The EPSE-216 row was still recorded as `no_jira` with Manuel's original branch `feature/EPSE-Manuel-redis-cache`, so no event could match it to the folder. The BM refused to guess, asked, and after the answer repaired the row to `EPSE-216,...,bugfix/EPSE-216-slow-responses,...,implementation` (Edit at 14:53:20, `check_backlog.py` exit 0). The row has since moved on correctly: today it reads `EPSE-216,...,2026-11-27,...,merged`. Without this fix, every later backlog event on EPSE-216 would have hit the same gap.

**S4. The `Needs:` loop worked end to end, and the BM accepted the relayed answer.**
The main session turned the `Needs:` into a clear two-option AskUserQuestion whose options map to concrete row changes, and sent the answer back to the same agent. The BM applied it and recorded the source ("per coordinator; same entry"). This is the design working as intended, in contrast with D7 on EPSE-199, where the BM refused relayed answers.

**S5. The deployment document became the living runbook for the release.**
The file written in this session was reused by later sessions on 2026-11-24, 2026-11-25 and 2026-11-27 (who edited it is outside this unit; inferred from its content and mtime):
- `analysis.md` cites it twice in the cache-poisoning incident section (lines 317 and 340: "Brecha de despliegue en pro: entre `make pro_new` y `make nginx_reload_pro` (`plan-deployment-pro.md:35`)").
- `plan-annex-3.md` adds a section "Nota de despliegue (añadir al orden de `plan-deployment-pro.md`)".
- `implementation_report.md` lists it among the backend annexes and points to it in its "Pendiente" section for the dev and pro deploys.
- The file itself grew from 2.5 KB to 9 KB: a pre-deploy checklist (env file, migrations, the four PRs in the release), a cache-invalidation step, a migration check, scripted verification commands, and dev verification records for 2026-11-25 and 2026-11-27.
Value: a ten-minute investigation turned into the single document that later sessions used to deploy the release and to reason about a security issue. This is the traceability the harness is meant to deliver.

**S6. Transparency about choices made a fix cheap.**
The BM said in its report that the file name was its own choice and could be renamed, and the main session passed that on. The user could correct it in one short turn. The main session also pointed out that the new name was narrower than the content (14:54:12).

## Documentation outcome

- Created: `docs/proposals/EPSE-216_cache-carta-redis/plan-annex-2.md` at 14:51:15 (2,552 bytes), renamed to `plan-deployment-pro.md` at 14:54:13.
- Changed: `docs/proposals/backlog.csv`, row for `cache-carta-redis`: `jira_reference` `no_jira` to `EPSE-216`, `branch` to `bugfix/EPSE-216-slow-responses`, `last_update` 2026-11-20 to 2026-11-23, status `implementation` kept.
- Changed: `docs/proposals/EPSE-216_cache-carta-redis/.backoffice.json`, checkpoint to this session at `2026-11-23T13:50:08.820Z` (since overwritten by a 2026-11-27 session).
- Quality against the template: `proposal-plan` has no template for annexes ("Content is the delta"), so the BM modelled the file on `plan-annex-1.md`. The original file was complete and faithful to the source answer, with no invented content and no caveman leakage.
- Wrong or missing today:
  - The H1 still says "Anexo 2 al plan backend" while the file is `plan-deployment-pro.md`, and there is no `plan-annex-2.md` (I2).
  - The `-pro` suffix understates the content, which also covers dev deploys and dev verification.
  - The file now mixes plan content with verification records ("Verificación en dev (2026-11-25)", "(2026-11-27)"), which in the lifecycle would belong in `implementation_report.md`. That is a later-session choice, but it shows that a runbook document has no defined place or shape in the entry layout.
  - The document is not linked from `plan.md` (by design: "Never edit the plan an annex amends"), so a reader starting at `plan.md` does not find it. It is reachable from `implementation_report.md`, `analysis.md` and `plan-annex-3.md`.

## Metrics

| Metric | Value |
|---|---|
| BM runs | 1 spawn, 2 resumes (3 activations) |
| BM tool calls | 20: Bash 10, Read 4, Skill 1, Write 1, Edit 1, SubagentHandback 3. Per activation 13, 4 and 3. |
| BM wasted calls | 2: `test -f` blocked by the git blocker (D11); `grep -c 'REDACTED'` on its own checkpoint (D5 caution). The Makefile check was useful but outside the contract. |
| BM output tokens | 21,063 after deduplicating message ids (the render header's 53,505 counts repeated streaming entries). The single Write turn took 7,771 output tokens for a 2.5 KB file on `haiku/high`. |
| BM cache | 951k cache-read, 81k cache-create (bm_report). First turn created 41.6k tokens of context, matching the POC's fixed cost. |
| BM wall time | 88 s, 11 s and 10 s per activation; 4 min 15 s from spawn to last stop. |
| User turns spent on BM | 3 in total: the documentation request (the intended trigger), one AskUserQuestion answer, one rename request. 2 of them were caused by the harness (F1, F2). |
| User time on BM | About 1 min 32 s answering the question; about 18 s waiting for the rename. From documentation request to final relay: 4 min 33 s. |
| Main-session context spent on BM | About 12k chars (about 3k tokens), estimated: handoff skill body about 3.5k, packet about 1.2k, three reports about 2.6k plus their framing about 2.7k, three task notifications about 2.4k, AskUserQuestion and two SendMessages about 1.4k. |
| Main-session output on BM | 5 user-facing messages, 1 AskUserQuestion, 2 SendMessages, 2 extra Bash calls (transcript path, rename check). |
| Hook activity | 0 nudges, 0 ownership warnings, 0 guard denies, 3 exit-gate blocks (all false). |

## POC defects seen here

| Defect | Status | Evidence |
|---|---|---|
| D1 | Recurs | 3 gate blocks at 14:51:33, 14:53:25 and 14:54:20 on reports that start with the correct header. New: the monitor also misses the `Needs:` line and misreads its answer as event reuse (I4). |
| D2 | Not seen | One BM only. The `Needs:` concerned the entry's own row, not another entry. |
| D3 | Recurs | Two Bash writes: `printf ... > .backoffice.json` at 14:51:16 and `mv plan-annex-2.md plan-deployment-pro.md` at 14:54:13. bm_report lists neither file. |
| D4 | Not seen | The row change went through Edit and is traceable. |
| D5 | Recurs, mild | The BM saw `0a96…[REDACTED:36]…9628.jsonl` in its packet and resolved it with the glob `*9628.jsonl`; that worked because no other session ended in `9628`. It then spent a call checking its checkpoint for `REDACTED`. The main session also used `ls -t` to find its own path. |
| D6 | Not seen | No worktree. |
| D7 | Not seen | The BM applied the relayed answer at once (S4). |
| D8 | Recurs, new variant | No event for a user-requested standalone document; `plan-changed` was used by elimination (I1, F2). Correction to the POC text: the POC says the packet directive "created `plan-deployment-pro.md`"; in fact the BM created `plan-annex-2.md` as its skill required, and the name `plan-deployment-pro.md` came from the user's later rename. |
| D9 | Not seen | No Jira source. |
| D10 | Not seen | No nudge fired; plan mode exited without a plan file. |
| D11 | Recurs | `test -f ...` blocked at 14:51:21: "Blocked: --force / -f detected." |

## Takeaways for a project-agnostic plugin

- Users ask to "document this" for results that fit no lifecycle phase (deploy runbooks, investigation notes). Give that a first-class event and a named slot in the entry layout, and take the file name from the user's words instead of forcing annex numbering.
- Small follow-ups (rename, move, title fix) need a scripted path that keeps file name, H1, references and numbering coherent. Spawning or resuming an agent for one `mv` is overkill, and a hand-made `mv` leaves stale titles behind.
- Legacy backlog rows will not match the harness's naming at first touch. A reconciliation script that proposes the single slug match removes a whole class of `Needs:` questions.
- The `Needs:` loop (BM question, AskUserQuestion, SendMessage) works and is worth keeping. It should say that a relayed answer is the user's decision, as it was accepted here.
- Relays should follow fixed rules: one line at spawn, one relay per finished piece of work, no forecasts and no repeats.
- The monitor and the exit gate must read the report from the handback call, not from `last_assistant_message`; otherwise the monitoring data misrepresents the most important interactions.
- The specific parts here are the Spanish templates and titles ("Anexo N al plan backend"), `make pro_new` with Docker named volumes and nginx, EPSE Jira keys and `no_jira` legacy rows. What carries over unchanged: ownership of entry files by the BM, a fact-checked transcription of a session result, backlog repair on first touch, and one document reused as the reference by later sessions.
