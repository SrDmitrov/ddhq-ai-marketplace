# Critical Constraints

These constraints are hard limits the AI must never break.

1. **Language**: Always respond in English unless explicitly asked otherwise.
2. **Git**: Never use `commit`, `push`, `merge`, `rebase`, or `reset` without explicit instruction.
3. **Filesystem**: Always run `ls -l` to verify a directory exists before creating it.
4. **Git sync**: Always run `git fetch` and `git pull --ff-only` before every commit and before creating a branch. The `restrictions` plugin, when installed, blocks a commit or a new branch when the last fetch is older than 15 minutes or the branch is behind its remote.
