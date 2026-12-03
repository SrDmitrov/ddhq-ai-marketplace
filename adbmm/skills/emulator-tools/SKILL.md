---
name: emulator-tools
description: Tool precedence for any Android emulator work (start, build and install, launch, drive the UI, logcat, manual checks, QA). Use before the first emulator-related tool call, even when a project rule says to build with another tool such as Android Studio.
---

# Emulator tool precedence

For emulator work, including building and installing the app, use this order of precedence. It overrides general project rules about which tool builds or compiles, for emulator work only.

1. **`adbmm` MCP tools first** (`mcp__plugin_adbmm_adbmm__*`, for example `build_install`, `launch_app`, `run_steps`). Use them whenever one fits.
2. **Other MCP tools that can build, install or run the app** (for example Android Studio, `mcp__studio__*`) only if no `adbmm` tool fits. Ask the user before using them.
3. **Neither works:** stop and ask the user. Never fall back to Bash (`adb`, `emulator`, `./gradlew`).
