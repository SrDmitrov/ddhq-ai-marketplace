---
description: Instructions for invoking a subagent to implement an approved plan under custom rules.
---

Before implementing, ask the user (with `AskUserQuestion`) where the implementation runs. Skip the question only when the user already said where.

- **Worker in a git worktree**: a worker subagent implements the plan in its own worktree, created by Claude Code. The main checkout stays untouched.
- **Worker in the main checkout**: a worker subagent edits the current checkout.
- **Main session (not recommended)**: you implement the plan yourself in the current checkout. It fills the main session's context.

## Workers

For both worker options, invoke worker subagents (one or more if justified) following the `sub-agents.md` rules. Their task is to implement the plan. Keep the main session on the current model. Provide each worker with a handoff prompt, the complete plan file, its working directory, and all relevant project rules and conventions. If the plan has phases, delegate only one phase at a time. Proceed without compacting.

## Worktree option

- The worktree starts from the HEAD of the main session's branch. Before the spawn, read it with `git rev-parse HEAD` and give the commit to the worker.
- Spawn the worker with `isolation: "worktree"` on the `Agent` call. Claude Code creates the worktree under `.claude/worktrees/`, on a temporary branch whose base depends on the `worktree.baseRef` setting, so the worker does not rely on it.
- The worker's first step creates the plan's branch, named by the project's branching rules, from that commit: `git switch --no-track -c <branch> <commit>`. `--no-track` matters: the sandbox can block writes to the git config. Then it reports the worktree's absolute path, its branch and `git log -1 --oneline`, which must show that commit.
- A worktree does not get gitignored files (`local.properties`, `.env`, ...) unless the project root has a `.worktreeinclude` file (`.gitignore` syntax). If the build needs such files and the file is missing, propose one to the user before the first spawn.
- Claude Code keeps the worktree once it has changes or commits. For later phases and fixes, resume the same worker with `SendMessage`: a new spawn creates another worktree.
- The main session stays in the main checkout. It never `cd`s into the worktree: it reads it with `git -C <path>` and absolute paths.
- Any flow that relies on files in the main checkout (trackers, docs, tools that live there) runs in the main session, outside the worktree. The worker never does it.
- Never remove the worktree. When the work is merged, give the user the command: `git worktree remove <path>`.

## Main session option

Implement the plan yourself in the current checkout, following the same rules and conventions. If the plan has phases, implement one phase at a time.
