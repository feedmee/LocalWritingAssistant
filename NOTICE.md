# Upstream attribution

Copyright © 2026 Mustafa Yılmaz.

LWA includes and modifies code from the GPL-licensed **Dikte** project:
<https://github.com/yusufipk/dikte>. Dikte is the integrated dictation feature
inside the LWA product. The application, executable, CLI, shortcuts, IPC
identity, and per-user paths use the LWA name.

LWA also includes adapted report-correction algorithms from
**feedmee/report-corrector**, commit
`07612028b20f584bf2c24134ce12f4e172b39f27`, under the MIT License. The adapted
copy excludes its Tkinter application and separate online/Ollama/LM Studio
backends; it uses LWA's local model coordinator. Its MIT license is shipped as
`src/lwa/report_corrector/LICENSE.report-corrector` and in packaged legal files.

See [LICENSE](LICENSE) for LWA's GPL-3.0-only terms and
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for bundled dependency notices.
