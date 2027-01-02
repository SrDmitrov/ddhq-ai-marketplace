# Delegation messages

A backend session sends app cases to a frontend session with `SendMessage`. A message carries only text, so both paths are absolute.

The id of round `<n>` is `<ref>-R<n>`: `<ref>` is the entry's tracker reference, or its folder name without one. Both messages of a round carry it.

```
QA REQUEST
id: EPSE-201-R1
skill: backoffice:qa-frontend-delegated
form: <absolute path>
cases: 5 (P0: 3)
```

```
QA REPORT
id: EPSE-201-R1
report: <absolute path>
result: 3 pass, 1 fail, 1 blocked
<CASE-ID> <status>: <cause, or what unblocks it>
findings: 1
```

`result` counts every status in use. One `<CASE-ID>` line goes per case that is not `pass`. `findings` counts those outside the cases; the report has the detail.

Each message starts with its `QA REQUEST` or `QA REPORT` line.
