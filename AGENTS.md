# AGENTS.md - libSDRForge development guide

## Mission

Build a standalone, library-first SDR toolkit for Linux, Raspberry Pi, and
Android/Termux. Follow the `libMusicForge` project conventions. No ORC-specific
services, UI, or audio routing in the library.

## Architecture

- Use `src/sdrforge/` with capability-based interfaces, typed domain models,
  hardware adapters, DSP components, receiver facades, RDS protocol decoding,
  and diagnostics.
- Keep basic DSP and offline tests usable without RTL-SDR hardware or USB drivers.
- Do not import OpenRoadCode `controllers`, `hardware_io`, or UI modules.
- Keep hardware adapter dependencies optional, and support synthetic or recorded
  IQ input.
- Preserve validated DSP behavior during extraction. Do not rewrite filters,
  timing loops, or demodulators merely to move modules.
- Keep the public receiver facade small and avoid premature API promises.
- Keep ORC service lifecycle, audio routing, resource scheduling, and UI in ORC.
- Check license obligations before copying code; retain existing MIT notices
  from ORC source files in any extracted copies.

## Before making changes

1. Inspect existing modules, documentation, and tests.
2. Obtain explicit approval before creating or switching to a new feature branch. Use pull requests for substantive changes.
3. Add deterministic offline tests for any public behavior.
4. Update installation docs and examples when APIs change.
5. Avoid unnecessary frameworks, runtime services, and mandatory hardware tools.
6. Never merge directly into `main` without explicit authorization.

## Track every development branch in Linear

- Every feature, fix, or other task-specific development branch must have a
  corresponding Linear issue in the appropriate project. Search for an existing
  issue first; create one if none exists and the task scope is clear.
- Before creating an approved branch or starting work on an existing branch,
  record the repository name, exact branch name, objective, and acceptance
  criteria in its Linear issue. Link the pull request when available.
- Maintain exactly one Linear task per task-specific development branch by
  default. Track additional work within that issue's checklist rather than
  creating separate tasks for the same branch. Any exception requires explicit
  user approval and a documented rationale in the affected Linear issues.
  Multiple branches may support one issue when their repository and branch
  references are explicitly recorded.
- Keep implementation progress, blockers, validation evidence, and branch
  retirement or merge status current at meaningful milestones. Mark Done only
  after verification and user approval.
- This tracking requirement does not authorize creating or switching branches.
  Obtain explicit user approval first. Long-lived default branches are not
  separate tasks; track substantive work on them in the relevant Linear issue.
- If Linear is unavailable, report the missing tracking information at handoff
  and reconcile it when access returns. Do not invent issue identifiers.

## Documentation and code quality

- Document every interface when it is introduced. Protocols, abstract base
  classes, and all of their callable members must have complete Doxygen
  docstrings in the same change that adds them.
- Public modules, classes, functions, methods, and properties under
  `src/sdrforge/` must use `"""!` docstrings with `@brief`, `@param`, and
  `@return` tags as applicable. Do not document a return value for a callable
  annotated to return `None`.
- Use the isolated quality environment: run the setup_quality_env.sh script
  under scripts, then use dev_check.sh for lint, formatting, type checking,
  and documentation. CI enforces repository-wide Ruff lint and formatting.
- Documentation checks require Doxygen 1.15.0. Do not relax warnings to
  accommodate older parsers. Keep the runtime environment separate.
- Keep Ruff pinned. Let scheduled Dependabot pull requests propose tool
  upgrades so rule changes are isolated, reviewable, and validated by CI.

## Automatic Ruff correction before commits

- Before committing or pushing Python changes, run the pinned Ruff executable
  with `ruff check --fix` and then `ruff format` on the Python files changed
  by the task. Review the resulting diff and resolve remaining lint violations.
- Use safe fixes only; never enable `--unsafe-fixes` without explicit approval.
  Do not reformat unrelated files or overwrite unrelated user changes.
- Focused Ruff correction and formatting (including a focused read-only Ruff
  recheck) are explicitly authorized in the Codex VM as a narrow exception to
  the execution restrictions below. This does not authorize dependency installs,
  mypy, tests, builds, or broader quality checks.
- If working through an API without a checkout or pinned Ruff executable,
  review import ordering and formatting manually and disclose unrun checks.
- CI remains read-only: enforce `ruff check` and `ruff format --check`.
  Do not add workflows that automatically commit formatting corrections.

## CI and Codex cost policy

- Except for focused Ruff operations authorized above, do not run tests, lint,
  type checks, builds, or benchmarks in a Codex cloud VM unless the user explicitly authorizes that specific execution.
- Write tests and let GitHub Actions run them on Ubuntu runners.
- Perform RF/USB hardware tests only on the user's physical devices.
- Read CI logs and fix targeted failures rather than running VM test loops.
- Report exactly which tests were run and passed; do not infer a green result.
- Do not use Codex to poll for routine Ruff maintenance. Scheduled dependency
  pull requests and GitHub Actions provide continuous monitoring without token
  usage.

## Extraction gates

1. Audit ORC DSP code and third-party alternatives.
2. Define minimal source, receiver, PCM, metadata, diagnostics interfaces.
3. Extract algorithms and unit tests without behavior changes.
4. Extract optional RTL-SDR hardware adapter and standalone examples.
5. Integrate ORC against libSDRForge and remove duplication only after CI
   and real-device regression testing.

## Termux diagnostic output and clipboard

- For Termux commands whose output the user will paste into chat, show the **actual stdout and stderr** in the terminal and make the output available on the Android clipboard. Never copy command text instead of output.
- **Use temporary files for routine logs.** Prefer `mktemp "${TMPDIR:-$PREFIX/tmp}/sdrforge-diagnostic.XXXXXX"` and clean up after copying. Do not write test logs to `$HOME` unless the user explicitly requests persistent artifacts. Never hardcode `/tmp` on Termux.
- For ordinary non-hardware diagnostics, a live clipboard pipeline such as `2>&1 | tee >(termux-clipboard-set)` is acceptable, but be aware that pipelines can affect lifetime and exit-status reporting. Prefer sequential temporary-file logging when reliable exit status matters.
- **Never attach a live clipboard pipeline to USB-sensitive commands**, including `termux-usb` handoff, RTL-SDR capture, or hardware launchers. This has previously hung Termux USB handoff.
- For USB-sensitive commands, complete the hardware command first, then display the temporary log and copy it with `timeout 5 termux-clipboard-set < "$LOG"`. Preserve the hardware command's exit status independently of clipboard status.
- Preferred RTL-SDR command: `bash scripts/run_rtlsdr_termux_logged.sh examples/rds_iq_replay.py capture --frequency 94.7 --seconds 3 --acquisition-mode async --output "$HOME/probe.iq"`. The wrapper handles sequential logging, terminal display, clipboard copying, and exit status. The explicitly requested IQ capture is a persistent artifact, not a temporary diagnostic log.
- Generic USB-safe pattern:
  ```bash
  LOG="$(mktemp "${TMPDIR:-$PREFIX/tmp}/sdrforge-hardware.XXXXXX")"
  trap 'rm -f "$LOG"' EXIT
  hardware_command > "$LOG" 2>&1
  STATUS=$?
  cat "$LOG"
  echo "Hardware exit status: $STATUS"
  timeout 5 termux-clipboard-set < "$LOG"
  echo "Clipboard exit status: $?"
  exit "$STATUS"
  ```
- GPS/Termux:API lookups should finish **before** USB authorization/handoff, not inside the authorized capture process.
- Never expose GPS coordinates in diagnostic logs by default.
- On Termux, RTL-SDR hardware acquisition must use **async** mode; never recommend sync acquisition as a fallback.

### Shared clipboard diagnostics

- Prefer the installed Forge CI v0.8.0 `forge-clipboard` command for cross-platform diagnostic copying. Do not duplicate clipboard backend detection in scripts.
- Display actual stdout and stderr, use a temporary file outside the home directory, and preserve the original command exit status independently of clipboard success.
- For USB-sensitive commands, copy only after the hardware command finishes. Use `termux-clipboard-set` as the Termux fallback when Forge CI is not installed.

### In-progress merge safety

- Before running or recommending `git switch`, check for an unfinished merge using `git rev-parse -q --verify MERGE_HEAD`. If a merge is in progress, do not switch branches or pull; remain on the current branch and inspect `git status`.
- This rule overrides the normal requirement to include `git switch` and `git pull --ff-only` before testing. Resolve and complete the existing merge first, or obtain explicit approval before aborting it. Never automatically reset, stash, or discard merge work to permit a branch switch.

## Python packaging standard

- Use setuptools with `setuptools.build_meta` and `setuptools>=68` in
  `pyproject.toml`. Do not introduce alternative build backends without approval.
- For libraries using a src layout, use setuptools package discovery scoped to
  the intended package. Preserve source distribution contents with MANIFEST.in.
- Validate wheel and source distribution contents and installation, including
  offline builds using the provisioned Forge CI environment.
