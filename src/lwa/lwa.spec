# -*- mode: python ; coding: utf-8 -*-

import os

from PyInstaller.utils.hooks import collect_dynamic_libs, collect_submodules

hiddenimports = (collect_submodules("sounddevice") + collect_submodules("soxr")
                 + collect_submodules("report_corrector")
                 + collect_submodules("google.genai"))
binaries = collect_dynamic_libs("sounddevice") + collect_dynamic_libs("soxr")

a = Analysis(
    ["lwa.py"],
    pathex=[],
    binaries=binaries,
    datas=[("assets", "assets"),
           ("report_corrector/LICENSE.report-corrector", "report_corrector")],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=1,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="LWA",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    version=os.environ.get("LWA_VERSION_FILE"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="LWA",
)
