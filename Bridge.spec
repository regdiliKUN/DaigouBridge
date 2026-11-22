# -*- mode: python ; coding: utf-8 -*-


import os
_ROOT = SPECPATH          # PyInstaller 执行 spec 时注入的 spec 所在目录

a = Analysis(
    [os.path.join(_ROOT, 'src', 'app.py')],
    pathex=[],
    binaries=[],
    datas=[(os.path.join(_ROOT, 'data', 'knowledge.json'), 'data'),
           (os.path.join(_ROOT, 'assets', 'icon.ico'), 'assets')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Bridge',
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
    icon=[os.path.join(_ROOT, 'assets', 'icon.ico')],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='Bridge',
)
