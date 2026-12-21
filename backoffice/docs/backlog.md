# backoffice backlog

Maintenance doc, not loaded by the plugin. Goals for future versions.

## Headless BM runtime

Instead of asking the main session to spawn the queued BMs at the end of the turn, the Stop hook would
launch a background `claude -p` run per queued event. It is the quietest option: no extra main-session
turn, and the run is isolated from the main session's plugins (masker, git guard). It needs a queue for
`Needs:` questions, since a headless run cannot ask the user, and it is the least proven option.

Status: deferred. v1 runs the BM as a subagent spawned at end of turn (see
[../POC_ANALYSIS.md](../POC_ANALYSIS.md), open question 4).

## PR status by webhook

`pr_status` is read from the PR host only at session start and on `sync`, so a merge shows up late when no session
runs. A webhook from GitHub or Bitbucket would push each PR change instead: a small receiver updates `pr_status`
(and queues the attention line) as soon as the PR is drafted, opened, reviewed, merged or declined. It needs a
reachable endpoint (a tunnel or a hosted relay) and a webhook per repository, which a local plugin does not have.

Status: idea, not planned.

## BM document writes from worktree sessions

When the main session runs in a git worktree, the BM agents it launches cannot write entry documents. Claude Code's
worktree isolation refuses Write/Edit on any path in the shared (main) checkout: "This session is isolated in the
worktree ... Edit the worktree copy of this file instead of the shared-checkout path." Background subagents inherit
it. `docs_root` already resolves to the main checkout (`config.main_checkout`), but the tool refuses the path anyway;
`additionalDirectories` (added by setup) and a symlink do not help. Bash is not covered, so `bm.py` itself (submit,
evidence) still writes there. Seen in the POC (D6, EPSE-222/224) and again on 2026-12-14 (milwaukee-android,
`plan-approved`, agent stopped with `Needs: write access`).

The block cannot be bypassed. Two ways out:

**A. Move the docs root outside the repository** (e.g. `~/.backoffice/<project>/`, `docs_root` as an absolute path).

- Pros: agents keep Write/Edit; skills, guard and agents barely change; one shared tree for every checkout, worktree
  and fork; matches reality (the docs are git-excluded, not versioned); respects the intent of the isolation guard.
- Cons: unverified that the guard allows paths outside the repo (probe first: from a worktree session, a background
  agent writes one file under `~/.backoffice/test/`); docs leave the IDE, repo grep and relative links (a symlink
  inside the repo may restore visibility, if the guard resolves it to the outside target); setup must add the folder
  to the sandbox write allowlist and `additionalDirectories`; migration of existing entries and board paths; needs a
  stable per-project key so two clones do not collide; backup and sharing no longer follow the repo.

**B. Write from outside the Write tool** (refactor): a `bm.py put <item-id> <relpath>` subcommand reads the content
from a quoted heredoc and writes it after checking the path against the agent's bound entry folders; or BMs run as
separate headless processes (see "Headless BM runtime").

- Pros: docs stay in the repo; one write path with its checks in `bm.py`; partly proven (`bm.py` already writes the
  main checkout from worktree sessions).
- Cons: `bm.py put` routes around the guard rather than respecting it, so it breaks if Claude Code extends worktree
  isolation to Bash, and auto mode may flag it as circumvention; no targeted Edit (whole files resent, long heredocs
  in Bash); guard regexes, `backoffice-format` and every file skill change. The headless variant also replaces the
  SubagentStop gate, `monitor.py`, agent binding and cost tracking.

Status: open. Next step: run the probe for A; adopt A if the write succeeds, else B (`bm.py put`).
