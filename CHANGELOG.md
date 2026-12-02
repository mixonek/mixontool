# Changelog

## 2.0.0 (2026-12-02)

### Changed (behaviour)
- `r` (run) starts the tool at once with no arguments, exactly as typing its
  name in a terminal; the arguments prompt is gone.

### Added
- `mixontool.exe` for Windows, built by GitHub Actions on Windows and published
  on the Releases page; the tests also run on Windows there.
- Windows installer: winget, then Scoop, then pipx / pip, using only package
  IDs verified in the winget community repository and the official Scoop
  buckets. Tools without a Windows package say so; with no package manager a
  message explains how to get winget or Scoop. winget "already installed"
  codes are not errors, Scoop buckets are added when needed, a UAC note is
  shown before winget when not running as administrator.
- Pinned header while a tool runs: repo link, quit bar (input on the left,
  `nmap · running` / `exit N` / `stopped (Ctrl+C)` on the right) and a line;
  the tool scrolls below it and `quit` is typed on the header once it ends.
- `quit` in the main menu exits at once, like `Q`.
- Diagnostics status `FOUND` and a "Found, not checked" counter for tools that
  are present but not verified.
- Log levels (INFO by default, DEBUG with `MIXONTOOL_DEBUG=1`).
- pytest suite (58 tests, including an end-to-end run in a pseudo-terminal),
  `pyproject.toml`, `requirements.txt`, `requirements-dev.txt`.

### Fixed
- The quit bar overwrote lines in the middle of the tool's output (Windows
  Terminal, xterm and other real terminals): the terminal reset after a tool
  sent sequences that move the cursor to the top of the window (ESC[?1049l and
  ESC[r). The first is gone, the second is wrapped in save / restore cursor.
- Windows exit codes are shown signed (`exit -1`, not `exit 4294967295`).
- Installer reported "Succeeded" when the install command failed but an old
  copy of the tool was present; an installed but broken tool is no longer a success.
- theHarvester and NetExec were "installed" from wrong PyPI names (an empty
  placeholder and a missing package); both now install from their official
  GitHub repositories.
- Tools that time out on the version check, or are not launched on purpose,
  were shown as working.
- A broken tool showed a green `INSTALLED` on its screen.
- A permission error when starting a tool was reported as "not installed".
- Batch installs: one tool failing with an unexpected error stopped the rest.
- `apt update` ran even when no selected tool is installed with apt.
- Errors were silently swallowed in 15 places; they are now logged.
- Typing `quit` in the main menu was rejected as an invalid option.

### Changed
- Code split into the `mixon/` package (one module per job); `mixontool.py`
  and the launchers are used exactly as before.
- Formatted with black, linted with ruff, type-checked with mypy; type hints
  and docstrings throughout.
- Freshly installed tools are found without restarting the terminal
  (winget, pipx and Burp Suite install folders are searched).
- README rewritten: installation, every screen and command, all tools with
  example arguments and their Windows packages.

### Removed
- The unused `example` field of the tool registry (the examples are in the README).

## 1.1.0 (2026-12-01)

### Changed
- White interface instead of the rainbow borders; the menu is redrawn only
  when something changes.
- fsociety mask intro at start-up.
- Running a tool: the screen and scrollback are cleared, only the repo link is
  shown above the real tool, and the tool sees its plain name as `argv[0]`.
- Return to the menu with `quit` instead of "Press Enter", on a wiped terminal.

### Fixed
- `Ctrl+C` inside a tool closed the tool instead of reaching it (for example
  it closed `msfconsole` instead of stopping the running module).
- Tools found by the disk scan (outside the PATH) showed a red dot; their paths
  are now remembered.
- Windows: special keys (arrows, PgUp, Insert) triggered menu actions; F11 left
  fullscreen on a second start; colours could break after a tool.
