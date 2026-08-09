## Summary

<!-- What changed and why? -->

## Privacy and licensing checklist

- [ ] No user text, clipboard, audio, documents, prompts, keys, or runtime data was added.
- [ ] Local-only behavior is preserved, or the explicit online exception is documented.
- [ ] New source is GPL-3.0-only or has a separate attribution and license notice.
- [ ] New packaged dependencies are listed in `THIRD_PARTY_NOTICES.md`.

## Verification

- [ ] `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\test.ps1`
- [ ] Build/package smoke was run when packaging or installer files changed.
- [ ] Manual Windows behavior was checked when shortcuts, clipboard, focus, or secure fields changed.
