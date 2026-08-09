# Contributing to LWA

Thank you for helping improve LWA. The project is Windows-first, local-by-
default, and privacy-sensitive.

## Before opening an issue or pull request

- Do not include typed text, clipboard contents, document text, recordings,
  prompts, API keys, model files, focused-window titles, or raw logs.
- Describe the smallest reproducible behavior and the expected behavior.
- Confirm whether the problem reproduces with local providers and a clean test
  profile.

## Development

1. Install Python 3.13 and `uv`.
2. Run `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\test.ps1`.
3. Keep model/runtime files outside Git; the repository's ignore rules are part
   of the privacy boundary.
4. Add a regression test before changing behavior. Preserve local interfaces so
   the UI never calls a remote endpoint directly.
5. Re-run the full test and package smoke checks before opening a PR.

## Pull requests

Keep changes focused, explain the privacy impact, and include tests. License
new code under GPL-3.0-only unless it is an explicitly isolated third-party
component with its own notice. Do not change the default local-only boundary
without documenting the user-visible exception.
