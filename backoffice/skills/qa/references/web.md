# Web QA rules

Use the Claude in Chrome tools (`mcp__claude-in-chrome__*`). Load the `claude-in-chrome` skill and the tools through ToolSearch first.

- The user opens a private window and keeps it focused.
- Smoke test first: open the environment URL with no token and no cookies. The user confirms the window shows the right environment.
- Never log in to admin in the QA window. Clear cookies and storage when the window is contaminated.
- Load environment URLs directly. Never click the logo, header or footer links: they can lead to production.
- Run one browser flow at a time: tabs share storage.
- Capture XHR with the network tools. Reinstall the capture after each full page load. Save trimmed `.json` into the case folder.
- Seed storage only when the real flow is impossible. Say so in the case notes.
- The user types passwords and card numbers unless they allow the agent to.
- Screenshots go into `qa/<CASE-ID>/`; move them there from the screenshot folder when the tool saves elsewhere. Mask personal data first.
