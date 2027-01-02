# restrictions

Hooks that block dangerous git and file operations in the agent's Bash commands.

## Install

```
/plugin marketplace add SrDmitrov/ddhq-ai-marketplace
/plugin install restrictions@ddhq-mkpl
```

## What it blocks

- **Dangerous git operations**: force flags, branch deletion, `merge`, `rebase`, `reset`, `tag`, `clean` and similar. Read-only forms, such as listing tags, still work.
- **Day-to-day git writes**: `commit`, `push`, `checkout` and `branch`, unless the project allows them (see below).
- **Work on a stale checkout**: a commit or a new branch when the last fetch is older than 15 minutes or the branch is behind its remote.
- **Destructive file operations**: `rm` with `-r` and `-f`, and `mv` or `cp` to the filesystem root.

## Setup

Set `DDHQ_ALLOW_GIT` in the `env` block of the project's `.claude/settings.json`:

| Value | Allowed |
| --- | --- |
| unset | No day-to-day git writes. |
| `local` | `commit`, `checkout`, `branch` and `git pull --ff-only`. |
| `1` | The same, plus `push`. |

## Pairs well with

Not required: the `install-rules` skill of `basics` sets `DDHQ_ALLOW_GIT` for you and installs the matching written rules.
