# Changelog

## Unreleased

- Added an explicit Turkish/English interface selector with Turkish as the
  first-run default.
- Localized the Report Corrector settings page, dialogs, controls, and status
  messages in both supported interface languages.
- Expanded the English README with the verified Report Corrector workflow and
  shared local-model boundary.

## 1.0.0 — pending Windows acceptance

- Consolidated LWA product identity across the application, installer, CLI,
  shortcuts, IPC, and per-user data paths.
- Added modifier-safe selected-text Analyze/Apply handling with focus
  revalidation and secure-field fail-closed behavior.
- Added always-on local image and audio attachments to Chat.
- Removed Coding/File attachments, Smart Routing, and Advanced Audio surfaces.
- Integrated the Report Corrector workflow with correction, diff, log,
  contradiction, combined, and read-only analysis outputs.
- Added one shared FIFO local LLM coordinator for Chat, Typing Assistant, and
  local report work.
- Added bounded DOCX validation, unchanged sources, collision-safe outputs, and
  privacy-safe progress diagnostics.

The 1.0.0 tag is published only after the documented hands-on Windows
acceptance gate passes. Until then, use the release candidate build.
