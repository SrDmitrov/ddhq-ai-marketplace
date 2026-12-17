# adbmm

ADB middle man. An MCP server that lets the agent drive Android emulators for integration tests and QA.

It is emulator-only by design. Serials must match `emulator-<n>`, so a plugged-in phone is never driven. Credential values are redacted from UI dumps. Screenshots of credential screens are refused or masked.

## Install

Install it per project, from the Android project root:

```
/plugin marketplace add <path-or-repo-of-this-marketplace>
/plugin install adbmm@ddhq-mkpl --scope project
```

Restart Claude Code. `/mcp` should list `plugin:adbmm:adbmm` as connected.

## Requirements

- `uv` (runs the server as a PEP 723 script and resolves its dependencies).
- Android SDK with `adb` and `emulator`.
- A JDK for `build_install`.
- `gradlew` at the project root. Run Claude Code from the Android project root.

The first start resolves dependencies with `uv`. If that is slow, raise `MCP_TIMEOUT` in your Claude Code env.

## Environment

The server runs in a terminal, not in Android Studio, so it does not see the IDE's settings (SDK path, Gradle JDK). It inherits the Claude Code env and passes it to `gradlew`.

Set the env per project in `.claude/settings.local.json`. Claude Code keeps that file out of git. JDK and SDK paths differ per machine, and credentials must never be committed. Use absolute paths.

```json
{
  "env": {
    "JAVA_HOME": "/path/to/jdk-17",
    "ANDROID_HOME": "/path/to/Android/sdk"
  }
}
```

| Variable | Need | Purpose |
|---|---|---|
| `JAVA_HOME` | Required | JDK that runs Gradle. Match the project's Gradle JDK in Android Studio (for example Corretto 17). |
| `ANDROID_HOME` | Recommended | SDK location. Falls back to the OS default (see below). |
| `ANDROID_AVD_HOME` | Optional | AVD location, if not `~/.android/avd`. |
| `ADBMM_IDLE_SHUTDOWN_MIN` | Optional | Minutes without an adbmm tool call before a headless emulator started by the server is stopped (default 5, `0` disables). Its live flow ends first; the flow log stays in `trace_dir`. |
| `GRADLE_OPTS`, `ORG_GRADLE_PROJECT_<prop>` | Optional | Gradle JVM options and project properties, such as private repository credentials. |

On macOS, `/usr/libexec/java_home -V` lists the installed JDKs. A project JDK in `settings.local.json` overrides a system `JAVA_HOME`.

The server looks for `adb` and `emulator` in this order:

1. `ANDROID_HOME`, then `ANDROID_SDK_ROOT`. A leading `~` is expanded.
2. The OS default SDK path: `~/Library/Android/sdk` on macOS, `~/Android/Sdk` on Linux, `%LOCALAPPDATA%\Android\Sdk` on Windows.
3. `PATH`.

`JAVA_HOME` has no fallback. `build_install` fails if it is unset. The server reads env only at startup: after changing it, reconnect adbmm with `/mcp`.

The project root is `CLAUDE_PROJECT_DIR`, or the current directory if unset. Screenshots go to `<root>/screenshots`. `screenshot` and `screenshot_masked` need a caller-chosen `save_as` (format `png` by default, or `jpg`), or `view_only=True` for an inline view that saves nothing. Move a saved file where it is needed.

## Tools

Tool names are `mcp__plugin_adbmm_adbmm__<tool>`. Agents must use these tools, not the `adb` CLI from Bash: the Bash sandbox cannot reach the adb server, and the CLI bypasses the emulator-only guard.

- Devices: `list_devices`, `list_avds`, `start_emulator`, `stop_emulator`, `kill_emulator`, `device_info`
- Build and app: `build_install`, `launch_app`, `launch_activity`, `stop_app`, `uninstall_app`, `list_app_activities`
- Observe: `get_state`, `screenshot`, `screenshot_masked`, `ui_tree`, `current_activity`, `notifications`, `logcat`, `dumpsys`
- Input: `tap`, `long_press`, `swipe`, `scroll`, `input_text`, `clear_text`, `press_key`, `unlock`, `wait`, `wait_for`
- Network: `network` (airplane mode, wifi, mobile data)
- Screen reader: `talkback` (on/off, focus, next/previous, activate, scroll, spoken-text state through real TalkBack gestures sent with the emulator console)
- Scripted test: `run_steps` (a list of actions in one call, stops at the first failure)
- Trace: `trace_flow`, `trace_end`, `trace_status`, `trace_save`, `http_calls`

`run_steps` runs a scripted test: a list of actions in one call. See [RUN_STEPS.md](RUN_STEPS.md) for the step format, the allowed actions and their arguments.

A headless emulator started by the server stops when it is idle (see `ADBMM_IDLE_SHUTDOWN_MIN`) and when the server exits. A windowed one is left running. A tool call still running counts as activity, so it is never stopped under a pending call.

Every tool call has an overall deadline (90 s; `run_steps` 600 s; `build_install` and `start_emulator` use their own timeouts) and returns `Error: <tool> timed out after Ns.` when it passes. The server logs one stderr line per call (tool, device, duration, outcome), visible in Claude Code's MCP log for the server.

`trace_flow(title, trace_dir, tags=[...], package=...)` records only the given logcat tags and/or one app (by app uid, so an app restart keeps recording). `logcat(..., package=...)` filters by app the same way.

A tool call with an argument the tool does not define fails with `<tool>: unknown argument(s) ...` and lists the accepted ones. FastMCP alone drops such arguments silently.

`http_calls(source, slow_ms=1500, marker_tags=[...])` summarizes the OkHttp calls of a flow: one line per call (time, method, path, status, ms, size, `SLOW`), then totals. A call the client cancelled (`IOException: Canceled`) shows `CANCELED` and has its own count, apart from failed. `source` is a flow title, or a `.log`/`.txt` (`-v threadtime`) or `.logcat` (Android Studio export) file in the project or temp dir. `marker_tags` lines (for example the app's navigation tags) are shown between the calls. It needs the app's `HttpLoggingInterceptor` and never shows headers or bodies. Its default logger logs at INFO with the tag `okhttp.OkHttpClient` on API 29+ (`OkHttp` before), and `http_calls` reads both.

`build_install(variant="debug", module="app")` runs `:<module>:install<Variant>`. Only debug variants are accepted, so release and signing tasks stay unreachable.

The server fixes its project root at startup, and entering a git worktree (for example with `EnterWorktree`) does not restart it. To build a worktree, pass `project_dir` (absolute, or relative to the project root). It must be the project root or a path that `git worktree list` shows for it, so no other `gradlew` can run. A fresh worktree has no `local.properties` (gitignored): if `ANDROID_HOME` and `ANDROID_SDK_ROOT` are unset too, `build_install` passes the OS default SDK location as `ANDROID_HOME`, or fails with a hint when that does not exist. Screenshots and `http_calls` files stay under the project root.

## Skill

`how-to-use-adbmm` is the how-to guide for adbmm: delegation, tool order, observing and acting on the UI, emulator lifecycle, build and deploy, and tracing. The agent must load it before the first adbmm tool call; the server instructions say so.

The server instructions (`server/INSTRUCTIONS.md`) load in every session, so they hold only the core rules: delegate emulator work, load the skill, never use the CLI. Claude Code cuts long server instructions (seen at ~4,200 characters), and a test keeps the file under 4,000. The main agent does not call adbmm tools itself: it delegates emulator work to a worker subagent on Sonnet, which loads the skill and runs the tools. The skill also sets the tool order for emulator work: adbmm tools first, other MCPs that can build or run the app (such as Android Studio) only after asking the user, then stop and ask. The no-CLI rule (never `adb`, `emulator` or `./gradlew` from Bash) lives in the server instructions. It overrides project rules that send builds to another tool, for emulator work only.

A hook enforces the load. Each agent (the main session or one subagent) must load the skill with the Skill tool before its first adbmm tool call. Until it does, `hooks/skill_gate.py` denies every adbmm call and tells the agent to load the skill and retry. Loading the skill writes a marker for that agent under `CLAUDE_PLUGIN_DATA`. The hook lets the call through if it hits an error. A skill opened by the user with a slash command does not count, because it is not a Skill tool call.

## Permissions

Suggested allowlist for the read-only tools, in `.claude/settings.json`:

```json
{
  "permissions": {
    "allow": [
      "mcp__plugin_adbmm_adbmm__list_devices",
      "mcp__plugin_adbmm_adbmm__list_avds",
      "mcp__plugin_adbmm_adbmm__device_info",
      "mcp__plugin_adbmm_adbmm__get_state",
      "mcp__plugin_adbmm_adbmm__ui_tree",
      "mcp__plugin_adbmm_adbmm__current_activity",
      "mcp__plugin_adbmm_adbmm__wait_for",
      "mcp__plugin_adbmm_adbmm__trace_status",
      "mcp__plugin_adbmm_adbmm__http_calls"
    ]
  }
}
```

## Tests

```
cd server
uv run --with pytest --with "pillow>=10,<12" --with mcp==1.28.1 pytest -q test_adbmm.py
```

Skill gate hook:

```
cd hooks
python3 -m unittest test_skill_gate -v
```

See `BACKLOG.md` for open items.
