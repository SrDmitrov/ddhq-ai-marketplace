# 2026-11-23 · b9dcd9ce · EPSE-223 proposal analysis with read-only PRO DB

- **Session and span:** b9dcd9ce, 2026-11-23 14:23 to 14:44 local (about 21 minutes), 9 user turns, ended with a manual `/compact`.
- **Main model and effort:** claude-opus-5-5; the main session's effort is not recorded in the transcript.
- **Branch:** `development` (no code changes in this session).
- **Entries touched:** proposal `EPSE-223_ajuste-manual-puntos` (by BM and by the main session); bug `EPSE-201_spend-sin-pedido` (main session only, at the user's request).
- **BM runs:** 2 spawns plus 1 resume, all `backoffice-manager-proposals`:
  - `picked` EPSE-223, haiku/medium, 14:23:35 to 14:23:49.
  - `analysis-done` EPSE-223, sonnet/medium, 14:40:36 to 14:41:40, resumed by SendMessage for a `Needs:` answer, 14:42:25 to 14:42:35.
- **Harness version in force:** the earlier version (before the 2026-11-25 10:57 change), with the project git-blocker hooks still in `.claude/settings.json` (removed on 11-27). The `backoffice-handoff` body loaded at 14:23:27 (3,772 chars) already has the same event table, `Needs:` and Relay sections as the current file; the current file (4,211 chars) only adds the rule on non-deliverable documents.

## Task

The user asked for the technical analysis of proposal EPSE-223 (admin tools so the requester, Manuel, can add, give back and inspect loyalty points himself), with permission to query the PRO database read-only. Most of the session was the analysis itself: reading the `Earning`/`Spend`/`Allocation` code, running paired dev/PRO queries, presenting options A, B and C, justifying C over A, and answering whether EPSE-223 could fix bug EPSE-201. BM was incidental during the work and central at the end: the main deliverable of an analysis session is `analysis.md` plus the backlog row, and both were produced by BM. The user never had to remind or correct BM; their only BM-related action was one `Needs:` answer.

## Harness timeline

| Local time | Actor | What happened | Note |
|---|---|---|---|
| 14:23:21 | user | "Let's do the analysis for epse-223 proposal. You can query pro db" | |
| 14:23:21 | hook | UserPromptSubmit nudge: "Entry EPSE-223_ajuste-manual-puntos (proposals) is in status `created`: if the user is picking it up, hand off `picked`" | Correct nudge. |
| 14:23:25 | main | Loads `backoffice-handoff` in the same turn as its first code exploration | Parallel, no delay to the main task. |
| 14:23:30 | main | `ls -t ~/.claude/projects/.../*.jsonl \| head -1` to find its own transcript | Output masked; packet still carries the full path. |
| 14:23:34 | main | Spawns BM `picked`, haiku/medium, packet of 3 lines | |
| 14:23:35–14:23:49 | BM picked | Reads backlog, Edit on `backlog.csv` (`created` → `analysis`), `check_backlog.py` exit 0, hands back | 14 s, clean. |
| 14:23:49 | hook | Exit gate blocks: "Your final message must start with the report header" | False block (D1), invisible. |
| 14:23:58 | main | Relay: "BM: EPSE-223 moved `created` → `analysis`. Next step: DB checks..." | One line, merged with next step. |
| 14:24–14:25 | main | Dev and PRO queries, code reading | Main task, no BM. |
| 14:25:41 | main | Presents analysis; "I didn't hand off `analysis-done` yet. I'll do it once you pick." | Correct boundary. |
| 14:25:45–14:32:55 | main/user | AskUserQuestion on option and expiry; user rejects to clarify (expiry answered: 365 days) | Main task. |
| 14:35:02 | user | "justify C opt, beyond A" | Main task. |
| 14:37:48 | user | "this proposal seems linked to EPSE-201. Does epse-223 have the potential to fix it?" | |
| 14:37:51–14:38:05 | main | Reads EPSE-201 `description.md` and `diagnosis.md`, answers in 17 s | Docs reused (S3). |
| 14:39:26 | user | "surgically record this link for both (BM agents not needed for this, is a small change)" | User opts out of BM (F3). |
| 14:39:38–14:39:42 | main + hook | Two direct Edits (EPSE-201 `diagnosis.md`, EPSE-223 `description.md`); two ownership warnings | Warnings correctly ignored. |
| 14:40:28 | user | "let's go with C" | |
| 14:40:36 | main | Spawns BM `analysis-done`, sonnet/medium; packet with ~700 chars of facts | 8 s after the decision. |
| 14:40:37–14:41:02 | BM analysis-done | Skill `proposal-analysis`, reads template, runs digest (52 KB), 6 calls to read it in slices | |
| 14:41:26 | BM analysis-done | One 8,000-char Bash heredoc writes `evidences/2026-11-23-pro_consultas_puntos.md` and `analysis.md` | D3. |
| 14:41:33–14:41:36 | BM analysis-done | `printf` checkpoint refused by masker; rewritten with a Python glob | D5. |
| 14:41:40 | BM analysis-done | Report with "Needs: priority (session stated none)" | |
| 14:41:41 | hook | Exit gate false block | D1. |
| 14:41:46–14:42:20 | main/user | AskUserQuestion: priority (recommended High) and impact/complexity; user picks Medium and "Leave blank" | 34 s of user time (F1). |
| 14:42:24 | main | SendMessage: "priority is medium (user decision)..." | |
| 14:42:26–14:42:32 | BM analysis-done | `sed -i 's/.../'` fails on BSD ("undefined label 'acklog.csv'"), retried with `sed -i ''`, `check_backlog.py` rc=0 | |
| 14:42:28 | main | Relay (834 chars), says the BM is still applying priority | Relayed before final report (F2). |
| 14:42:35 | BM analysis-done | Second report; exit gate false block | |
| 14:42:37 | main | Second relay; pending decisions repeated a third time | F2. |
| 14:43:39 | user | `/compact` | Session ends. |

## User-flow friction

**F1. A `Needs:` round trip for a decision the main session could have collected up front.**
- What happened: the `analysis-done` packet carried the option, the expiry and the open questions, but no priority. The BM stopped with "Needs: priority (session stated none)" at 14:41:40. The main session asked the user at 14:41:46 (answered 14:42:20), sent the answer at 14:42:24, and the BM was resumed for 2 tool calls and 11 s.
- Evidence: 14:41:40 report; 14:41:46 AskUserQuestion "The proposals agent needs a priority for EPSE-223..."; 14:42:24 SendMessage. The resume reloaded about 80k tokens of subagent context (`<subagent_tokens>80051</subagent_tokens>`) for a one-cell edit.
- Impact: low in user time (34 s, one popup), but it interrupted the user one minute after they had closed the topic with "let's go with C", and it cost a second BM activation and a second relay. The main session had already asked the user two questions at 14:25:45 (option and expiry); priority could have been the third.
- Root cause: `backoffice-handoff` lists events but not the decisions each event needs. Priority is required by `proposal-analysis` ("If the source gave no priority, it is set at the end of the analysis") and `proposal-backlog` ("`analysis-done`: set `priority` only if empty and the session stated it ... otherwise `Needs:`"), which only the BM reads.
- Suggested fix: add a "required decisions" column to the handoff event table (for `analysis-done`: priority, impact, complexity when the template asks for them), so the main session asks them together with its own decision question and passes them in the packet.

**F2. Relay chatter: two relays for one event, and the same open points repeated three times.**
- What happened: after spawning, the main session told the user the full content of C and the two pending decisions (14:40:40). After the first BM report it relayed again in 834 chars, repeating the two pending decisions (14:42:28), before the resumed BM had finished. After the second report it relayed a third time, repeating them again (14:42:37).
- Evidence: 14:42:28 "It's still applying that to the backlog row. Two points are recorded as pending..."; 14:42:37 "Two decisions are still open before planning: ...". The handoff skill says "Pass the BM report to the user in 1-3 lines".
- Impact: about 1,300 characters of BM-related text reached the user in two minutes, most of it already said. Not harmful, but it is the opposite of the janitor goal.
- Root cause: the Relay rule has a length limit but no "once per event" rule, and a `Needs:` answer always produces a second report.
- Suggested fix: relay once per event, after the final report; when a `Needs:` is open, relay only the question and fold the outcome into the final relay. Do not repeat open decisions the main session has just stated.

**F3. The user had to opt out of BM explicitly for a small cross-entry note.**
- What happened: to record the EPSE-201/EPSE-223 link in both entries, the user wrote "surgically record this link for both (BM agents not needed for this, is a small change)". The main session edited both files directly; the ownership hook warned twice; the monitor flagged both edits for review.
- Evidence: 14:39:26 user prompt; 14:39:41 and 14:39:42 hook "Entry docs are owned by backoffice-manager-...; prefer a handoff via backoffice-handoff unless the user asked for this edit"; monitor report "Main session edited entry file ... (after a BM run)" twice.
- Impact: one clause of user effort, which shows the user expected BM to be too heavy for a two-paragraph change. The direct edit then needed a protective directive in the next packet ("description.md was already edited in the main session; keep it"), which caused I1.
- Root cause: the event model has no lightweight event for amendments and cross-links between entries; the only alternatives are a full BM run or a bypass.
- Suggested fix: either a cheap `note`/`link` event (script-backed, no agent), or a sanctioned "user-requested main edit" path where a hook records the edit and the next BM run receives it as a fact, so no directive is needed. The warning hook could also stay silent when the prompt of the same turn explicitly asks for the edit.

**F4. A loose end from the session was dropped, and existing docs were not checked before calling it new.**
- What happened: the main session found that cancelling an order (`delete_point_history`) cascades into allocations of other orders' Spends, said "This looks like a new bug and deserves its own entry", and asked "Cascade bug: should I open a new bug entry for it?" (14:38:05). The user never answered; no entry or backlog row was created. `analysis.md` keeps it only as "candidato a bug propio".
- Evidence: 14:38:05 assistant message; `docs/bugs/` today has no entry for it. The existing `docs/bugs/EPSE-203-205_puntos-cancelado-finalizado/diagnosis_EPSE-205.md` line 64 already warns that "el borrado en cascada deja sin cubrir los `Spend` que ya usaron esos puntos" (inference: the finding overlaps with EPSE-205 and was not new in full).
- Impact: a real data-integrity finding (30 of 68 partly allocated Spends in PRO) has no owner or backlog trace; the next person to look will rediscover it.
- Root cause: the harness records entries but has no queue for candidate entries or follow-ups, and nothing prompts a search of existing entries before a finding is labelled new.
- Suggested fix: a `candidate` row or follow-up list in the backlog (written by script from a one-line packet), and a cross-entry search script (keywords or symbols against `docs/**`) that the main session or the `new` run uses before proposing a new entry.

## Inconsistencies

**I1. `description.md` and `analysis.md` disagree on the preferred option.**
- What happened: `description.md` (written by an earlier `new` run) still says "**A (preferida por el usuario)**"; `analysis.md` says "El usuario eligió la **opción C**". The BM reported "description.md: untouched, EPSE-201 paragraph kept."
- Evidence: 14:40:36 packet "description.md was already edited in the main session (EPSE-201 link paragraph); keep it."; `proposal-analysis` rule 3: "When the session corrected an earlier conclusion, update the earlier file (`analysis.md`, and `description.md` if affected)". Files today: `docs/proposals/EPSE-223_ajuste-manual-puntos/description.md` line "A (preferida por el usuario)".
- Impact: a reader of the description gets the wrong decision; the entry contradicts itself.
- Root cause: a packet directive ("keep it") overrode a skill rule, a new variant of the POC's "packets carry directives" finding: here the directive protected a user-requested edit and so blocked a required correction. The description also carries analysis content ("Estado actual", "Alternativas planteadas") from intake, which makes it go stale at the first decision.
- Suggested fix: state the edit as a fact ("main session added the EPSE-201 paragraph at 14:39") and let the BM's own "preserve user edits" rule apply; keep option lists out of `description.md`.

**I2. A packet fact that the transcript contradicts was recorded as evidence.**
- What happened: the packet said "Pro queries were run read-only via PyCharm, each tested on dev first". The evidence file says "Cada consulta se probó antes en dev." In the transcript one PRO query (14:24:27, `first_created ...`) ran before its dev test (14:24:36), and the main session's own compaction summary says "One pro query ran before its dev test".
- Evidence: 14:40:36 packet; `evidences/2026-11-23-pro_consultas_puntos.md` line 3; timeline 14:24:27 and 14:24:36.
- Impact: small in substance, but the evidence file now certifies a safety rule that was broken once.
- Root cause: `facts` restated something the transcript shows (against the handoff rule "only what the transcript doesn't show"), and the BM took the packet over the digest.
- Suggested fix: keep facts to decisions and out-of-session information; when both exist, the BM should check factual claims against the digest and report `differs`.

**I3. The two runs used tools differently for the same kind of write.**
- What happened: the haiku `picked` run edited `backlog.csv` with Edit as `proposal-backlog` step 3 requires ("Edit the CSV with Edit, one row at a time"). The sonnet `analysis-done` run made no Write or Edit calls at all: `analysis.md` and the evidence file in one Bash heredoc, the checkpoint through Python, the backlog through `sed -i`, which first failed on BSD syntax.
- Evidence: 14:23:43 Edit on `backlog.csv`; 14:41:26 heredoc `cat > evidences/... <<'EOF'` and `cat > analysis.md`; 14:42:26 "sed: 2: "backlog.csv": undefined label 'acklog.csv'". Monitor: "files written: none" for the analysis run.
- Impact: no user impact here, but the write guard and the audit trail saw none of the four writes.
- Root cause: D3 (Bash is granted and unrestricted). This is probably the BSD `sed -i` failure counted in the POC.
- Suggested fix: as in the POC, a Bash allowlist and a `commit` script as the only CSV writer.

**I4. The analysis template is too loose to give consistent documents.**
- What happened: the `analysis.md` template is a single placeholder paragraph. EPSE-223's analysis uses Resumen, Estado actual, Datos en PRO, Hallazgos, Opciones evaluadas, Alcance, Riesgos, Relación con EPSE-201, Decisiones pendientes and Valoración. EPSE-216's analysis uses separate Impacto, Complejidad, Alcance, Riesgos and Comprobaciones pendientes sections.
- Evidence: `.claude/skills/proposal-analysis/assets/analysis.md`; headings of both `analysis.md` files today.
- Impact: two analyses, two structures; impact and complexity have a heading in one and are folded into "Valoración" (and left blank) in the other.
- Root cause: template content, not BM behaviour; the BM followed it.
- Suggested fix: give the template fixed headings (Resumen, Datos, Opciones, Decisión, Impacto, Complejidad, Alcance, Riesgos, Pendiente) with "no fijado en la sesión" as the explicit empty value.

**I5. Report lines drift from the report format.**
- What happened: reports include non-changes ("backlog: priority empty → empty. No other change.", "description.md: untouched", "backlog: last_update 2026-11-23 unchanged"), a line outside the format ("checkpoint .backoffice.json written"), and a mix of absolute and abbreviated paths ("- .../evidences/2026-11-23-pro_consultas_puntos.md") within one report.
- Evidence: reports at 14:23:48, 14:41:40 and 14:42:35.
- Impact: longer relays and harder parsing; the POC already noted mixed paths.
- Root cause: free-form report written by the model.
- Suggested fix: let the `commit` script print the backlog and file lines; the agent adds only document lines and `Needs:`.

## Strengths and value added

**S1. A clean, invisible `picked` run.**
- What happened: the nudge fired at 14:23:21; the main session loaded the handoff skill in the same turn as its first code search, spawned at 14:23:34, and the BM finished at 14:23:49 with Edit, `check_backlog.py` exit 0, and no digest ("picked needs no session content").
- Value: the backlog moved to `analysis` at the moment work started, with zero user involvement and a 95-char relay merged into the next-step line. The main task did not pause.

**S2. `analysis-done` fired at the right boundary, once.**
- What happened: the main session held the event until the decision existed ("I didn't hand off `analysis-done` yet. I'll do it once you pick.", 14:25:41) and spawned 8 s after "let's go with C" (14:40:28 → 14:40:36). The packet was about 700 chars of facts, against 22k in POC session 932580d0, and the model choice matched the table.
- Value: one analysis run, no amendments in the session, unlike the premature `diagnosis-done` runs in the POC. This is the janitor pattern working when the decision boundary is visible in the conversation.

**S3. Existing entry docs answered a triage question in seconds.**
- What happened: asked whether EPSE-223 could fix EPSE-201 (14:37:48), the main session read EPSE-201's `description.md` and `diagnosis.md` and answered at 14:38:05 with EPSE-201's root cause (`OrderManager.create()` without `transaction.atomic`, `restore_pibepoint_history()` comparing lazy QuerySets), without reinvestigating the code (inference: those facts were not investigated in this session, so they came from the diagnosis).
- Value: the answer also closed an open EPSE-201 question (Spend 419 is a manual admin edit, not an EPSE-201 case) and surfaced a real conflict between the two entries' data-correction methods.

**S4. A faithful, well-scoped analysis document with its evidence.**
- What happened: `analysis.md` transcribes the PRO findings, the C-versus-A table, scope, risks, the EPSE-201 relation and two pending decisions, and records the user's expiry answer. It invents nothing: "La sesión no fijó nivel de impacto, complejidad ni prioridad." The PRO results went to an evidence file as aggregates, with no contact data. The relayed answer was accepted as the user's decision ("user decision, via coordinator").
- Value: the session's 20 minutes of PRO querying are preserved in a form a planning session can use without touching PRO again.

**S5. The analysis was reused the next day.**
- What happened: session 8a79b80a (2026-11-24, about 09:30 local) grepped `proposals/EPSE-223*/analysis.md` among all open diagnoses and plans to answer which entries need client-side changes, and classified EPSE-223 as "an admin-side change".
- Value: cross-entry triage was answered from the docs, which is the traceability the harness exists for.

## Documentation outcome

- `docs/proposals/EPSE-223_ajuste-manual-puntos/analysis.md` (6,290 bytes, created 14:41 by BM, unchanged since): good. Clean Spanish, accurate against the transcript, links the evidence file and EPSE-201. Structure is ad hoc because the template has none (I4). Impact and complexity are explicitly not set, by user choice.
- `.../evidences/2026-11-23-pro_consultas_puntos.md` (created 14:41 by BM): good aggregates; the header sentence "Cada consulta se probó antes en dev" is not true for one query (I2).
- `.../description.md` (edited by the main session at 14:39): carries the EPSE-201 paragraph, but still says option A is the user's preference (I1).
- `.../.backoffice.json`: written with the real transcript path and `last_timestamp` 13:40:41Z, despite the masker.
- `docs/proposals/backlog.csv`: `EPSE-223,2026-11-23,2026-11-23,ajuste-manual-puntos,,medium,analysis,no,`, valid. Status and priority are correct.
- `docs/bugs/EPSE-201_spend-sin-pedido/diagnosis.md` (edited by the main session): the EPSE-223 bullet sits under "Relación con otros bugs" although EPSE-223 is a proposal; EPSE-201 has no checkpoint file, so a later BM digest will not know about this edit.
- Missing today: any trace of the cascade finding as its own entry or follow-up (F4); the two pending decisions exist only inside `analysis.md` and are not visible in the backlog.

## Metrics

| Measure | Value |
|---|---|
| BM runs | 2 spawns + 1 resume (picked, analysis-done, analysis-done resume) |
| BM tool calls | 23: picked 5 (Bash 2, Read 1, Edit 1, handback 1); analysis-done 18 (Skill 1, Bash 14, Read 1, handback 2) |
| BM output tokens | 9,473 by the monitor (1,772 + 7,701); the render's raw sum is about double (3,544 + 13,135), probably from duplicated streaming entries |
| BM cache tokens | about 1.13M cache-read and 128k cache-create (monitor) |
| BM wall time | 12 s + 65 s + 11 s |
| Calls before first document write (analysis-done) | 9 (6 of them reading or slicing the 52 KB digest) |
| User turns spent on BM | 1 AskUserQuestion answer (2 questions), plus one opt-out clause in a prompt |
| User time on BM | about 34 s answering; no blocking wait (the user was idle about 1 minute between "let's go with C" and the `Needs:` popup) |
| Main-session context on BM | estimate about 13k chars (3.5k tokens): handoff skill body 3.8k, packets 1.3k, two BM reports with wrappers about 2.5k, three task notifications about 2.7k, `Needs:` question 1.2k, SendMessage 0.6k, relays about 1.3k, hook texts about 0.5k |

## POC defects seen here

- **D1 recurs.** 3 false gate blocks out of 3 stops (14:23:49, 14:41:41, 14:42:35); the monitor marks both headers INVALID. New variant: the monitor reports "needs 0" and flags the legitimate answer as "SendMessage to ae8cb84f10a4cce65 without an open Needs (possible event reuse)", because its `Needs:` detection reads the same empty field.
- **D2 not seen.** Only one BM ran at a time.
- **D3 recurs.** All four writes of the analysis run went through Bash; the monitor shows "files written: none" for a run that created two documents, a checkpoint and a backlog change.
- **D4 not seen.** The EPSE-223 row is intact and valid today.
- **D5 recurs, with two new effects.** The BM received the packet path masked; the masker refused the `printf` checkpoint ("masker: input contains a masked secret"); a Read of the persisted digest output failed ("File does not exist") because the path in the persisted-output notice was masked, which pushed the BM into four `sed` slices. The BM recovered with a `b9dc*` glob, which only worked because that prefix was unique.
- **D6 not seen.** No worktree.
- **D7 looks fixed for this case.** The relayed answer, phrased "priority is medium (user decision)", was accepted at once.
- **D8 not relevant.** No closing or reclassification.
- **D9 not seen.** The packet carried no external sources, so no Atlassian calls.
- **D10 not seen.** No plan approval.
- **D11 not seen.** `transcript_digest.py` ran on the first try (14:40:44).

## Takeaways for a project-agnostic plugin

- Declare, per event, the decisions the document needs (priority, impact, complexity, chosen option), and have the main session collect them in the same question that settles the event. That removes most `Needs:` round trips.
- Relay once per event, after the final report, and never restate decisions the main session has just told the user.
- Provide a cheap path for small, user-requested amendments and cross-links (a script-backed `note` event, or a hook that records the main-session edit for the next run), so users do not have to opt out of the harness and packets do not need protective directives.
- Keep a candidate or follow-up queue for loose ends such as "this looks like a new bug", and a cross-entry search before something is declared new.
- Packets should carry decisions and out-of-session facts only; the BM should check factual claims against the transcript and flag differences.
- Preserving query results as redacted aggregate evidence is generic and valuable; the "test on dev before PRO" rule, the PyCharm MCP, Spanish templates, Jira-keyed folder names and the `apps`/`web` platforms column are El Pibe specifics that belong in project configuration.
- Templates need fixed headings with an explicit "not set in the session" value, or documents of the same type will diverge.
- The write and audit findings (D3, D5) stand regardless of project: enforce Write/Edit or scripts through a Bash allowlist, and capture the transcript path from hook input rather than from model-typed text.
