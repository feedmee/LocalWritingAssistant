# LWA roadmap

## 1.0 release

- [x] Consolidate the Windows product shell as LWA.
- [x] Keep Dikte dictation, Typing Assistant, Chat, and Report Corrector on one
  application identity and one local model runtime.
- [x] Add modifier-safe selected-text Analyze/Apply handling with secure-field
  exclusion.
- [x] Add always-on local image and audio Chat attachments.
- [x] Remove Coding/File, Smart Routing, and Advanced Audio surfaces.
- [x] Add DOCX correction, diff, contradiction, combined, and read-only report
  analysis with bounded inputs and collision-safe outputs.
- [x] Add explicit Turkish/English UI selection with Turkish as the default and
  bilingual Report Corrector controls/documentation.
- [x] Add privacy boundary, upstream attribution, third-party notices, and
  reproducible Windows packaging.
- [ ] Complete hands-on Windows acceptance: microphone, physical shortcuts,
  foreground paste, clipboard restoration, overlay focus, and password/unknown
  field rejection.
- [ ] Tag `v1.0.0`, publish the unsigned installer with SHA256, and open the
  repository publicly after the acceptance gate passes.

## After 1.0

- Improve UI automation coverage without clipboard polling or key logging.
- Add accessibility checks for keyboard navigation, focus order, labels, and
  high-contrast themes.
- Keep dependency and GitHub Action updates automated through Dependabot.
- Evaluate Authenticode signing when a suitable certificate is available.

The roadmap intentionally excludes telemetry, hidden routing modes, duplicate
model servers, and background upload of user content.
