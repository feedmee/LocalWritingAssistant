# LWA architecture

Copyright © 2026 Mustafa Yılmaz.

## Product boundary

LWA has one active Python/PyQt application under `src/lwa`. The previous WPF
prototype is not part of the active product and is not built or installed.

The tray application owns microphone capture, Whisper, llama.cpp, global
shortcuts, Chat, Typing Assistant, clipboard delivery, and local attachment
routing. It does not launch a second assistant shell or duplicate the 12B model.

## Local runtime

- Whisper performs dictation and audio attachment transcription.
- llama.cpp hosts cleanup, Typing Assistant, and Chat.
- Normal Windows configuration forces runtime providers to `local` and ignores
  API keys.
- IPC is per-user and named `lwa-<user-token>`.
- Raw typed text, clipboard contents, audio, transcripts, and prompts are not
  written to diagnostics or Git.

## Report processing

Report Corrector validates DOCX ZIP bounds before parsing. Local report work,
Chat, and Typing Assistant share one strict FIFO coordinator and one
LWA-owned llama.cpp process. Online Gemini is an explicit Report Corrector-only
exception.

## Data and installation

- Application: `%LOCALAPPDATA%\Programs\LWA`
- Runtime, models, history: `%LOCALAPPDATA%\LWA`
- Settings: `%APPDATA%\LWA`
- Startup value and Start Menu group: `LWA`

Migration and cleanup scripts default to dry-run, validate resolved target
roots, and require explicit execution. Cleanup uses a manifest-derived SHA-256
confirmation token.
