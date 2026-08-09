# LWA — Local Writing Assistant

[![Tests](https://github.com/feedmee/LocalWritingAssistant/actions/workflows/test.yml/badge.svg)](https://github.com/feedmee/LocalWritingAssistant/actions/workflows/test.yml)
[![License: GPL-3.0-only](https://img.shields.io/badge/license-GPL--3.0--only-blue.svg)](LICENSE)
[![Windows](https://img.shields.io/badge/platform-Windows-0078d4.svg)](README.md#install)

LWA is a privacy-first Windows writing assistant. It combines local dictation,
selected-text correction, multimodal Chat, and DOCX report review in one
PyQt6 application and one local llama.cpp runtime.

[Türkçe README](README.tr.md)

![LWA logo](src/lwa/assets/lwa-logo.svg)
<img width="677" height="665" alt="image" src="https://github.com/user-attachments/assets/ac70c388-98df-4ec8-ac14-e66cd76ed7c9" />

<img width="800" height="653" alt="image" src="https://github.com/user-attachments/assets/71acf37a-831a-4500-9276-c5a8eaeaf6ae" />



## Highlights

- Dictation with local Whisper transcription and local cleanup.
- Selected-text analysis and correction with modifier-safe clipboard handling.
- Written and voice Chat with always-on local image and audio attachments.
- Report Corrector for DOCX correction, contradiction checks, diff output, and
  read-only analysis.
- One shared local Gemma/llama.cpp server for Chat, Typing Assistant, and local
  report work. Requests are serialized through a strict FIFO queue.
- No telemetry. User text, clipboard data, recordings, prompts, and report
  contents stay in memory unless the user explicitly saves an output.

Report Corrector's `Online` and `Auto` modes are the only documented cloud
exception. When configured, those modes can send report content to Google
Gemini. Normal LWA operation remains local.

## Language

LWA starts in Turkish. Open Settings → Dictation → Interface language to
choose Turkish or English; the selected language is saved for the next launch.

## Report Corrector

The integrated Report Corrector workflow accepts multiple DOCX files and keeps
each source unchanged. It can create corrected documents and HTML/text diff
reports, check contradictions, run both operations together, or produce a
read-only analysis report. Cross-reference conversion is an explicit optional
step. Local report work shares the single LWA-owned Gemma/llama.cpp server and
FIFO queue used by Chat and Typing Assistant.

`Online` and `Auto` are explicit Report Corrector modes. When selected and
configured, they may send report content to Google Gemini; no other LWA feature
uses that key or leaves the local boundary. The integrated code is adapted from
the upstream [feedmee/report-corrector](https://github.com/feedmee/report-corrector)
project under MIT; see [NOTICE.md](NOTICE.md) for attribution and licensing.

## Requirements

- Windows 10 or later (64-bit)
- Python 3.13 for development
- A local Whisper model and a Gemma-compatible llama.cpp model/projector for
  local AI features

Models and native runtimes are downloaded separately and are never committed
or bundled in this repository. Their own licenses apply.

## Install

Download the `LWA-Windows-1.0.0-Setup.exe` asset from the GitHub release, verify
the accompanying SHA256 file, and run the per-user installer. The installer is
currently unsigned, so Windows SmartScreen may show an initial warning; verify
the checksum before allowing it.

For development:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\test.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\build_windows.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\install-preview.ps1
```

## Shortcuts

| Action | Default shortcut |
| --- | --- |
| Dictation | `Ctrl+Shift+D` |
| Written Chat | `Ctrl+Alt+C` |
| Voice Chat | `Ctrl+Alt+A` |
| Analyze selected text | `Ctrl+Alt+Space` |
| Apply suggestion | `Ctrl+Alt+Enter` |
| Dismiss suggestion | `Ctrl+Alt+Backspace` |

The selected-text flow waits for physical modifiers to be released, rechecks
the focused target, and fails closed for password or unknown fields. This keeps
Analyze from accidentally becoming Chat when a shortcut is still held.

## Data and privacy

Application files, models, history, and settings use these per-user locations:

- `%LOCALAPPDATA%\Programs\LWA`
- `%LOCALAPPDATA%\LWA`
- `%APPDATA%\LWA`

See [PRIVACY.md](PRIVACY.md) for the complete processing boundary. Do not add
user text, documents, recordings, clipboard contents, API keys, or model files
to issues, logs, screenshots, or commits.

## Project layout

- `src/lwa/` — the Python/PyQt6 application, tests, packaging, and adapted
  Report Corrector engine.
- `scripts/` — reproducible Windows test, build, install, migration, and
  cleanup entrypoints.
- `ARCHITECTURE.md` — runtime ownership and data boundaries.
- `NOTICE.md` and `THIRD_PARTY_NOTICES.md` — upstream and dependency notices.

## License and attribution

LWA is licensed under [GPL-3.0-only](LICENSE). It includes and modifies the
GPL-licensed [Dikte](https://github.com/yusufipk/dikte) dictation code. The
integrated Report Corrector code is adapted from
[feedmee/report-corrector](https://github.com/feedmee/report-corrector) under
the MIT License. See [NOTICE.md](NOTICE.md) and
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

Copyright © 2026 Mustafa Yılmaz.

## Contributing

Bug reports and pull requests are welcome. Start with
[CONTRIBUTING.md](CONTRIBUTING.md), and never include private user content in
an issue or pull request. Security reports belong in
[SECURITY.md](SECURITY.md).
