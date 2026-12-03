---
name: proposal-feedback
description: Procedure to record a feedback round with another platform in a proposal entry's feedback/ folder - the report or questions sent or received, then the answer (events feedback-opened, feedback-settled, or amend). Used only by the backoffice-manager-proposals agent; the main session must not invoke it.
user-invocable: false
---

# proposal-feedback

Writes the feedback rounds of one proposal entry: one document per platform and round, `feedback/<date>/<platform>_<N>.md`. You transcribe the exchange; you never write, change or judge its content.

## When

- `feedback-opened`: a report or questions go to, or arrive from, the platforms in the packet `with`. Create one round document per platform.
- `feedback-settled`: their answers arrived. Fill the open round of each platform in `with`.
- `amend` naming a round document: an answer that does not settle the exchange, or a correction. Update it.

## Inputs

- Template: `${CLAUDE_PLUGIN_ROOT}/skills/proposal-feedback/assets/feedback.md`. Read it every run.
- The packet `with`, `sources` and `facts`, and its `home platform` line.
- The digest: the message and the answer as the session drafted, pasted or quoted them.
- Existing documents under `feedback/`.

## Procedure

1. `feedback-opened`: for each platform in `with`, `bm.py next-feedback <id> <platform>` gives the file name. Fill the header (`Fecha` from that name; `De`/`Para` from the session: the home platform sends when the session wrote the message, receives when it arrived), `Estado: pendiente`, `## Mensaje`, and `## Respuesta` as «Pendiente.»
2. `## Mensaje` is the final text as sent or received, whole and verbatim, from the digest or a `sources` file. Several drafts in the session: the last one the user approved or sent. No such text: write nothing and report `Needs: message sent to <platform>`.
3. `feedback-settled`: for each platform in `with`, the open round is the highest `<platform>_<N>.md` with `Estado: pendiente`. Fill `## Respuesta` with the answer whole and verbatim, set `Estado: respondido` and `Fecha de respuesta`. No answer text: `Needs: answer from <platform>`.
4. No open round for a platform (the exchange began before this procedure): create it as in step 1 when the digest, the facts or the sources show the message; otherwise `Needs: message sent to <platform>`.
5. `## Resultado`: only what the session decided because of the answer (an annex, another round, closing the question), with its reference.

## Evidence

Attachments of the message or the answer (logs, screenshots, files), linked from the round document.
