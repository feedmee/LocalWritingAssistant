# Third-party notices

LWA's own source is GPL-3.0-only. This file records the direct runtime/build
dependencies and integrated source components used by the Windows package.
Direct requirements are declared in `src/lwa/requirements-windows.txt` and
resolved with hashes in `src/lwa/requirements-windows.lock` and
`src/lwa/requirements-build.lock`; the release SBOM is published with binary
assets.

| Component | Version | License | Source |
| --- | --- | --- | --- |
| PyQt6 | 6.11.0 | GPL-3.0-only | https://www.riverbankcomputing.com/software/pyqt |
| NumPy | 2.5.1 | BSD-3-Clause, 0BSD, MIT, Zlib, CC0-1.0 | https://numpy.org |
| sounddevice | 0.5.5 | MIT | https://github.com/spatialaudio/python-sounddevice |
| soxr | 1.1.0 | LGPL-2.1-or-later | https://github.com/dofuuz/python-soxr |
| psutil | 7.2.2 | BSD-3-Clause | https://github.com/giampaolo/psutil |
| python-docx | 1.2.0 | MIT | https://github.com/python-openxml/python-docx |
| lxml | 6.1.1 | BSD-3-Clause | https://github.com/lxml/lxml |
| google-genai | 2.17.0 | Apache-2.0 | https://github.com/googleapis/python-genai |
| PyInstaller | 6.21.0 | GPL-2.0-or-later with special exception | https://pyinstaller.org |

The Report Corrector adaptation is from
<https://github.com/feedmee/report-corrector> at commit
`07612028b20f584bf2c24134ce12f4e172b39f27` and remains MIT-licensed. Its license
is included at `src/lwa/report_corrector/LICENSE.report-corrector` and in the
installer's legal files.

PyQt6 wheels include Qt libraries under their applicable LGPL terms. The
installer keeps those libraries replaceable and includes the corresponding
notices collected from the build output. Native Whisper/llama.cpp downloads and
model files are not bundled; their upstream/model licenses apply separately.
