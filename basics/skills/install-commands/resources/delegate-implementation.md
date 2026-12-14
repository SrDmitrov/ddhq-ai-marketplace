---
description: Instructions for invoking a subagent to implement an approved plan under custom rules.
---

Before invoking any worker, ask the user (with `AskUserQuestion`) where the implementation runs:

- **Main working tree**: the workers edit the current checkout.
- **Separate git worktree**: create one worktree for the whole plan, on a branch that follows the project's branching rules, and give every worker its absolute path. All phases reuse that worktree. If the sandbox blocks `git worktree add`, give the user the exact command to run and wait.

Skip the question only when the user already said where to run it.

Invoke worker subagents (one or more if justified) following the `sub-agents.md` rules. It's task is to implement the plan. Keep the main session on the current model. Provide the subagent with a handoff prompt, the complete plan file, the chosen working directory, and all relevant project rules and conventions. If the plan has phases, delegate only one phase at a time. Proceed without compacting.
