# Running an estimate

Shared by every domain skill. The skill gathers the input and resolves the anchor in the main session,
where it can ask the user; the `estimate-better:estimator` subagent does the estimate in a fresh
context and reports back.

## 1. Gather the input

- The tickets, bugs, proposals or plan to estimate: Jira keys or URLs, doc paths, or pasted text.
- The project root, and any extra context the user gave (shared branch, known root cause, decisions).
- Requested unit, if any: hours (default), effort days, or story points.

## 2. Resolve the anchor

Use the first that exists:

1. An anchor the user gave in this conversation.
2. A project override in `docs/knowledge/estimation.md` (or an estimation section in the project's
   CLAUDE.md or knowledge base).
3. The domain reference shipped with this plugin.

When the domain reference is marked **Draft** and no override exists, ask the user for an anchor with
`AskUserQuestion` before delegating, and offer to save the answer to `docs/knowledge/estimation.md`.

## 3. Delegate

Spawn the subagent `estimate-better:estimator`. Pass in the prompt:

- The absolute paths of `method.md` and the domain reference (the skill gives them).
- The path of the project override, if one exists, and any anchor the user gave.
- The input from step 1, verbatim where the user wrote it.

Do not pass your own guess of the sizes: the estimator must reach its own.

## 4. Report

Relay the estimator's table and basis of the estimate to the user unchanged. When it returns
`NEEDS INPUT`, ask the user those questions, then send the answers to the same estimator with
`SendMessage` so it keeps its context.
