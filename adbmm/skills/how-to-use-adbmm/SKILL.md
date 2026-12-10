---
name: how-to-use-adbmm
description: How to use adbmm. MUST be loaded before the first adbmm tool call (mcp__plugin_adbmm_adbmm__*) and before any Android emulator work (start, build and install, launch, drive the UI, logcat, manual checks, QA), even when a project rule says to build with another tool such as Android Studio. Covers delegation to a worker subagent, tool precedence, observing and acting on the UI, emulator lifecycle, build and deploy, tracing, and TalkBack (screen reader) testing.
---

# How to use adbmm

Load this guide before the first adbmm tool call. Follow it for all emulator work in the session.

## 1. Delegate to a worker subagent

The main agent never calls adbmm tools itself. It delegates the emulator work to a worker subagent:

- Spawn it with the Agent tool, `model: "sonnet"`.
- Write a brief the worker can act on alone: the goal, the app or package, the build variant, the steps or checks, and what to report back.
- Tell the worker to load this skill (`adbmm:how-to-use-adbmm`) first.
- When the device is known, pass its serial (for example `emulator-5554`) and tell the worker to pass `device` on every call. There is no default device: a call without `device` works only while exactly one emulator is running.
- Ask for a short report: result, failures with the exact error, and the paths of saved screenshots, logs or traces.
- The main agent relays the result to the user. Questions that need the user (for example `kill_emulator`, `trace_save`) come back in the report; the main agent asks the user and sends the answer to the worker with SendMessage.

**If you are the worker:** run the adbmm tools yourself. Do not delegate again. Sections 2 to 7 are for you.

## 2. Tool precedence

For emulator work, including building and installing the app, use this order of precedence. It overrides general project rules about which tool builds or compiles, for emulator work only.

1. **`adbmm` MCP tools first** (`mcp__plugin_adbmm_adbmm__*`, for example `build_install`, `launch_app`, `run_steps`). Use them whenever one fits.
2. **Other MCP tools that can build, install or run the app** (for example Android Studio, `mcp__studio__*`) only if no `adbmm` tool fits. Ask the user before using them.
3. **Neither works:** stop and ask the user. The adbmm server instructions forbid the CLI fallback.

Tool for each CLI habit: list_devices (not `adb devices`), get_state/ui_tree (not `uiautomator dump`), network (not `cmd connectivity`/`svc`), build_install (not `./gradlew install...`). Use run_steps to batch several actions in one call.

## 3. Observe and act

Roles: get_state is the primary observation (text). ui_tree only when the full hierarchy is needed. screenshot is orientative only (downscaled by `scale`). Actions (tap, long_press) are selector-first.

Dependencies:
- A selector tap/long_press takes its own fresh UI dump: no get_state needed first.
- Coordinates are device pixels: image coords x scale, or `center` from get_state/ui_tree.
- screenshot refuses when credential fields are visible: use screenshot_masked, only then. Keep screenshot_masked out of the permission allowlist: its approval prompt is the user's consent step.
- screenshot save_as files land under screenshots/: move them where they are needed.
- A tap result reports `pkg`: verify it is the target app, not a launcher or other app.
- wait_for with timeout_s=0 checks once: use it as an assertion.
- network states can lag a second behind a toggle: call network() again to confirm.

Edge cases:
- Selector matching (tap, long_press, wait_for, run_steps) is described in the tap tool. get_state's and ui_tree's descriptions give their output format.
- An `Activity:` line flagged "window focus differs" means focus lags the screen or a dialog/overlay is on top: trust the elements.
- get_state and ui_tree cut labels at 80 chars by default, so information may be missing: use mode="full" when a cut line or hidden entry matters (dialog questions, order summaries, long lists).
- A `Screen: off` or `Screen: locked` line in get_state means call unlock(pin=...) before anything else. launch_app fails with "No activities found" on a device never unlocked since boot.
- Loading placeholders (shimmer) appear as empty nodes: observe again before acting.
- Limit: Compose input fields without resource-id or content-desc cannot be detected as sensitive.

## 4. Emulator lifecycle

- start_emulator (normal mode) reuses an emulator that is already running and spawns only if none is up. Headless mode always spawns its own emulator. reuse=False spawns a second windowed emulator next to a running one (different AVD).
- A headless emulator started by this server stops after ADBMM_IDLE_SHUTDOWN_MIN minutes (default 5, 0 = off) with no adbmm tool call, and when the server exits. Its live flow ends first; the flow log stays in trace_dir. A windowed one is left running.
- When the QA run is done: trace_end, ask the user about trace_save, then stop_emulator every headless emulator this server started. That stop needs no confirmation.
- stop_emulator stops only emulators started by this server.
- kill_emulator shuts down any emulator, including Android Studio's: ALWAYS ask the user for confirmation before every call. Use force=True only after a normal kill left it running.

## 5. Build and deploy

- Order: start_emulator (headless unless the user asks for a window), build_install, launch_app, current_activity. If the app is not in the foreground, read logcat.
- Working in a git worktree (for example after EnterWorktree): pass build_install project_dir=<the worktree path>. Without it, build_install builds the checkout the session started in, not the worktree.
- After the first build failure you may fix the cause and retry once. After the second failure stop and report the log path to the user.
- uninstall_app deletes the app and its data. Call it without asking only when build_install failed with INSTALL_FAILED_UPDATE_INCOMPATIBLE (signature mismatch), then retry build_install. Any other uninstall: ask the user first.

## 6. Trace

- At the start of every QA flow call trace_flow(title, trace_dir) with a short flow title and the session scratchpad as trace_dir. One call per flow. Call trace_end when the flow is done.
- Use trace_flow tags=[...] or package=... to keep flow logs small (for example tags=["okhttp.OkHttpClient", <app navigation tags>]).
- OkHttp's HttpLoggingInterceptor logs at INFO with the tag okhttp.OkHttpClient (OkHttp before API 29). A logcat or trace priority of W or above hides it.
- If the app logs HTTP with OkHttp's HttpLoggingInterceptor, use http_calls(title) to list the flow's calls, with marker_tags=[...] for the app's navigation tags. For live inspection, suggest Android Studio's Network Inspector to the user.
- The raw logs can contain tokens and passwords. Never paste those values into replies or docs.
- After the run, ask the user whether to keep the logs as evidence and where. If yes, call trace_save with that path.

## 7. TalkBack (screen reader)

Use the `talkback` tool to test the app as a TalkBack user. Its gestures go through the emulator console, so TalkBack sees them as a real finger.

- `talkback(action="on")` first. It needs an AVD whose image ships TalkBack (Google APIs or Google Play). It skips TalkBack's first-run dialog and keeps other accessibility services enabled.
- Navigate: `focus` (selector or x, y, like tap) touches an element so TalkBack focuses and reads it; `next` / `previous` swipe right / left; `activate` double-taps and acts on the focused element; `scroll_forward` / `scroll_back` scroll one page.
- After each gesture, `state` returns the last spoken text and the focused node (bounds, id, class). Use it as the check: screenshots do not show TalkBack's focus box.
- `state` needs TalkBack's log level at Verbose, once per AVD. If it says so: `talkback(action="off")`, then with normal taps open TalkBack settings > Advanced settings > Developer settings > Log output level > Verbose, confirm, and turn TalkBack on again.
- Wait about 4 s after a screen change before `focus`. Before that, `activate` can hit TalkBack's initial focus instead.
- Any UI dump (get_state, ui_tree, a selector tap, `focus` by selector) restarts TalkBack and resets its focus to the first element. While testing a focus sequence, check with `state` and current_activity, not get_state. `focus` by selector waits for TalkBack to come back before touching.
- tap, long_press, swipe and scroll bypass TalkBack (direct click, no focus); their result says so while TalkBack is on. press_key and input_text also bypass it. Two-finger gestures are not supported.
- `talkback(action="off")` when done. stop_emulator and the server exit turn it off too, so the AVD never boots with TalkBack on.
