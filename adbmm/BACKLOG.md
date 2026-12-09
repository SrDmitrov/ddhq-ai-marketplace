# adbmm backlog

## Important: road to 1.0
- [ ] **⚠️ IMPORTANT: refactor the server and rebuild the MCP with a proper architecture before 1.0.** The server is one long, hard-to-read script (`server/adbmm.py`, ~2,500 lines). Split it into modules with clear ownership (device and emulator lifecycle, UI dump and selectors, actions, tracing, build and install, MCP tool registration) and keep the existing behavior and tests. Inspiration: [CursorTouch/Android-MCP](https://github.com/CursorTouch/Android-MCP/tree/master).

## Open: fixes and upgrades
- [ ] **Default device shared across subagents.** `_session_device` is one global per server, and the main agent and all subagents share one server. When one subagent calls `use_device` or `start_emulator` (which sets the default when it spawns or reuses an emulator), other subagents' calls without `device` silently go to that emulator. MCP requests do not identify the calling agent, so a default per agent is impossible. Planned fix (breaking, 0.7.0): with more than one emulator up, `_resolve_device` refuses a call without `device` and lists the serials. With one emulator up it uses that one. `start_emulator` returns the serial and sets no default. Remove `use_device`, `_session_device` and its clearing in stop/kill. Update INSTRUCTIONS, the error hints and README. Tests: two emulators and no device give the error, one emulator resolves to it, `start_emulator` leaves the target unchanged.
- [ ] **Unknown `mode` value:** error (current) or silent fallback to `optimal`? Decision pending.
- [ ] `ui_tree` still cuts labels at 80 characters. Decide whether it should be uncut, as the "full detail" tool.
- [ ] **Token reduction:** audit tool descriptions and docstrings, and remove what repeats the skill. See [PLAN.md](PLAN.md). Done in 0.10.0: `server/INSTRUCTIONS.md` trimmed to the core rules (a test caps it at 4,000 chars; Claude Code cut it at ~4,200), and the usage guide moved into the `how-to-use-adbmm` skill.

## Phase 2: new features
- [ ] **F2: loading awareness.** Add a `Loading:` hint to `get_state` (progress bars, empty lists, loader ids, the UI changing between two quick dumps).
- [ ] **`wait_for` by activity.** `wait_for` waits for a selector only. Add an `activity` option.
- [ ] **`run_steps` from a file.** Load the steps from a JSON file in the project, so test scripts can be kept and reused.
- [ ] **Maestro integration (future).** Run Maestro YAML flows (`maestro test <flow.yaml>`) on the emulator, as an alternative to `run_steps` for reusable, versioned test flows. It needs the Maestro CLI installed (a new external dependency), an emulator-only device guard (`--device emulator-<n>`), and a flow path restricted to the project root. Investigate install detection, output parsing, and the overlap with `run_steps`.
- [ ] **F8: `observe` on actions.** A tap reports dispatch, not effect. Candidate shape: a one-line delta. Constraint: no big responses unless clearly justified.
- [ ] **TalkBack (screen reader) support.** Today an agent cannot drive an app with TalkBack on: `tap` only moves accessibility focus, separate `input tap` calls are too slow for a double tap (each starts its own shell process, the window is about 300 ms), `press_key ENTER` does not activate, TalkBack's first-run notification-permission dialog blocks the screen, and logcat shows no speech output. Reported while reproducing an accessibility bug (SHFY-474).
  - Decided shape: one `talkback` tool with an `action` enum: `on`, `off`, `next`, `previous`, `focus` (x, y or selector), `activate`, `scroll`, `state` (focused node and last spoken text). `tap` / `swipe` / `scroll` keep their meaning and warn when TalkBack is on. TalkBack is turned off again on `stop_emulator` and on server exit, so an emulator never stays stuck.
  - Implementation ideas, all untested (verify on an emulator first):
    - Toggle without the Settings UI: `settings put secure enabled_accessibility_services com.google.android.marvin.talkback/com.google.android.marvin.talkback.TalkBackService` plus `settings put secure accessibility_enabled 1`; clear both to turn it off. Needs an image with Android Accessibility Suite (Google APIs).
    - Skip the first-run dialog: `pm grant com.google.android.marvin.talkback android.permission.POST_NOTIFICATIONS`.
    - Double tap: both taps in one fast injection, e.g. raw `sendevent` to the touchscreen in a single shell script, or emulator console/gRPC input.
    - Alternative for activate and navigation: TalkBack keyboard shortcuts (Alt+Enter, Alt+Right/Left), e.g. `input keycombination` on API 33+.
    - Spoken text for `state`: TalkBack developer settings "Display speech output" (on-screen caption) or the verbose log level (utterances in logcat).
  - Add a TalkBack section to the `how-to-use-adbmm` skill once the tool exists.

## Deferred
- [ ] F1: payment and credential redaction for unlabelled Compose fields. Out of scope while the tool is used only on dev builds.
