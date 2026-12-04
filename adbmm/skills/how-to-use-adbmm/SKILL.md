---
name: how-to-use-adbmm
description: How to use adbmm. MUST be loaded before the first adbmm tool call (mcp__plugin_adbmm_adbmm__*) and before any Android emulator work (start, build and install, launch, drive the UI, logcat, manual checks, QA), even when a project rule says to build with another tool such as Android Studio. Covers delegation to a worker subagent and tool precedence.
---

# How to use adbmm

Load this guide before the first adbmm tool call. Follow it for all emulator work in the session.

## 1. Delegate to a worker subagent

The main agent never calls adbmm tools itself. It delegates the emulator work to a worker subagent:

- Spawn it with the Agent tool, `model: "sonnet"`.
- Write a brief the worker can act on alone: the goal, the app or package, the build variant, the steps or checks, and what to report back.
- Tell the worker to load this skill (`adbmm:how-to-use-adbmm`) first.
- When the device is known, pass its serial (for example `emulator-5554`) and tell the worker to pass `device` on every call. The default device is shared by all agents on the same server.
- Ask for a short report: result, failures with the exact error, and the paths of saved screenshots, logs or traces.
- The main agent relays the result to the user. Questions that need the user (for example `kill_emulator`, `trace_save`) come back in the report; the main agent asks the user and sends the answer to the worker with SendMessage.

**If you are the worker:** run the adbmm tools yourself. Do not delegate again.

## 2. Tool precedence

For emulator work, including building and installing the app, use this order of precedence. It overrides general project rules about which tool builds or compiles, for emulator work only.

1. **`adbmm` MCP tools first** (`mcp__plugin_adbmm_adbmm__*`, for example `build_install`, `launch_app`, `run_steps`). Use them whenever one fits.
2. **Other MCP tools that can build, install or run the app** (for example Android Studio, `mcp__studio__*`) only if no `adbmm` tool fits. Ask the user before using them.
3. **Neither works:** stop and ask the user. Never fall back to Bash (`adb`, `emulator`, `./gradlew`).
