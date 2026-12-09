adb emulator control (emulator-only: physical devices are never driven).

Rules:
- Emulator work (start, build and install, launch, UI checks, logcat, QA) goes to a worker subagent (Agent tool, model "sonnet"). The main agent does not call adbmm tools.
- Every agent loads the `adbmm:how-to-use-adbmm` skill before its first adbmm tool call. It is the usage guide. A hook denies adbmm calls until it is loaded.
- NEVER run `adb`, `emulator` or `./gradlew` from Bash, even when it looks like fewer turns. The Bash sandbox cannot reach the adb server (127.0.0.1:5037), and the CLI bypasses the emulator-only guard. If no adbmm tool covers a need, tell the user.
