# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['C:/Users/zishan/Desktop/Keyboard/win software/installer_app.py'],
    pathex=['C:/Users/zishan/Desktop/Keyboard'],
    binaries=[],
    datas=[('C:/Users/zishan/Desktop/Keyboard/win software/dist/AuraStudio.exe', '.'), ('C:/Users/zishan/Desktop/Keyboard/win software/assets/aura_studio.ico', '.'), ('C:/Users/zishan/Desktop/Keyboard/LICENSE', '.')],
    hiddenimports=['win32com.client', 'pythoncom'],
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
    a.binaries,
    a.datas,
    [],
    name='AuraStudio_Setup',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['C:/Users/zishan/Desktop/Keyboard/win software/assets/aura_studio.ico'],
)
