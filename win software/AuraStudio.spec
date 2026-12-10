# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules

hiddenimports = ['win32com.client', 'pythoncom', 'hid', 'pyaudiowpatch', 'PIL']
hiddenimports += collect_submodules('pynput')


a = Analysis(
    ['C:/Users/zishan/Desktop/Keyboard/main.py'],
    pathex=['C:/Users/zishan/Desktop/Keyboard'],
    binaries=[],
    datas=[('C:/Users/zishan/Desktop/Keyboard/win software/assets/aura_studio.ico', '.')],
    hiddenimports=hiddenimports,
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
    name='AuraStudio',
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
