# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules

hiddenimports = ['win32com.client', 'pythoncom', 'hid', 'pyaudiowpatch', 'PIL']
hiddenimports += collect_submodules('pynput')

_TRIM = ('opengl32sw.dll', 'qt6network.dll', 'qtnetwork.pyd', 'qt6svg.dll', 'pyside6\\translations\\', 'pyside6/translations/', 'qsvgicon.dll', 'qsvg.dll')

def _keep_entry(entry):
    name = (entry[0] or '').lower()
    src = (entry[1] or '').lower() if len(entry) > 1 else ''
    return not any(p in name or p in src for p in _TRIM)

a = Analysis(
    ['C:/Users/zishan/Desktop/Keyboard/main.py'],
    pathex=['C:/Users/zishan/Desktop/Keyboard'],
    binaries=[],
    datas=[('C:/Users/zishan/Desktop/Keyboard/win software/assets/aura_studio.ico', '.')],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'PySide6.QtNetwork',
        'PySide6.QtSvg',
        'PySide6.QtSvgWidgets',
        'PySide6.QtOpenGL',
        'PySide6.QtOpenGLWidgets',
    ],
    noarchive=False,
    optimize=0,
)
a.binaries = [b for b in a.binaries if _keep_entry(b)]
a.datas = [d for d in a.datas if _keep_entry(d)]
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
    version='C:/Users/zishan/Desktop/Keyboard/win software/build/version_app.txt',
    icon=['C:/Users/zishan/Desktop/Keyboard/win software/assets/aura_studio.ico'],
)
