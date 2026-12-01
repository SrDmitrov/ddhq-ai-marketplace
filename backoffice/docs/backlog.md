# backoffice backlog

Maintenance doc, not loaded by the plugin. Goals for future versions.

## Headless BM runtime

Instead of asking the main session to spawn the queued BMs at the end of the turn, the Stop hook would
launch a background `claude -p` run per queued event. It is the quietest option: no extra main-session
turn, and the run is isolated from the main session's plugins (masker, git guard). It needs a queue for
`Needs:` questions, since a headless run cannot ask the user, and it is the least proven option.

Status: deferred. v1 runs the BM as a subagent spawned at end of turn (see
[../POC_ANALYSIS.md](../POC_ANALYSIS.md), open question 4).
