# Android QA rules

Use the adbmm tools only. Never run `adb` or `emulator` from Bash.

- Setup: `start_emulator` (headless by default; windowed when the user wants to watch), then `build_install` with the debug variant, then `launch_app`.
- Pin `device=` on every adbmm call.
- Never use the developer's own emulator or a personal account unless the user approves. Never `kill_emulator` without asking.
- `get_state` is the primary observation. `screenshot` is for orientation and for evidence; `save_as` writes into the screenshot folder, so move an evidence screenshot into `qa/<CASE-ID>/` (see Evidence in the skill). Use `screenshot_masked` when credential fields show.
- Start `trace_flow` for each case. Record `logcat` per case, masked, as `logcat-<case>.log` in the case folder.
- Idle timeout: a headless emulator stops after a few minutes without adbmm calls. Keep calls steady. If it stopped, relaunch the same AVD and note it in `run_notes`.
- Camera-only flows are manual: the user does them. Set `manual: true`.
- The user types passwords and card numbers unless they allow the agent to.
- End of run: `trace_end`, ask the user about `trace_save`, then `stop_emulator` for every emulator the run started.
