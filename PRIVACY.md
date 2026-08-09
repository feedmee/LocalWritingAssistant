# LWA privacy boundary

LWA is local-only during normal Windows operation except when the user selects
`Online AI` or `Otomatik` in Report Corrector. In that feature alone, a
configured Gemini key permits report prompts and document text to be sent to
Google Gemini. Auto uses Gemini when the key exists and otherwise stays local.

- Typed text, selections, clipboard contents, audio, transcripts, prompts, and
  focused-window metadata are processed in memory and are not telemetry.
- Whisper and llama.cpp run from `%LOCALAPPDATA%\LWA`.
- Legacy remote-provider selections are forced to local and API keys are
  ignored by the installed Windows runtime.
- Password and unknown text controls fail closed.
- Image and audio attachments are bounded, read-only, in-memory Chat input.
  They are sent only to the local multimodal Gemma endpoint and are not added
  to persisted conversation history.
- Coding/File source attachments are not accepted by Chat.
- Report DOCX content is sent either to LWA's loopback llama.cpp endpoint or,
  only under the Online/Auto rule above, to Google Gemini. Its dedicated key is
  stored in per-user `config.json`, masked by CLI output, and unavailable to
  Dikte, Chat, and Typing Assistant. Sources are never modified; complete
  versioned outputs are created beside them. Raw paths, document text, findings,
  and prompts are excluded from status JSON and persistent diagnostics.
- Logs and continuity documents contain counts, hashes, states, and redacted
  errors only—not raw user content.
- Models, settings, history, recordings, packages, logs, and secrets must not
  be committed.
