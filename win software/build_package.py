"""Build script to package AuraStudio.exe and AuraStudio_Setup.exe."""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROJ_ROOT = ROOT.parent
ASSETS = ROOT / "assets"
ICO_PATH = ASSETS / "aura_studio.ico"
DIST = ROOT / "dist"


def generate_icon() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    if str(PROJ_ROOT) not in sys.path:
        sys.path.insert(0, str(PROJ_ROOT))
    from PIL import Image
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtWidgets import QApplication

    from aura_studio.ui.theme import create_aura_logo_pixmap

    app = QApplication.instance() or QApplication([])
    ASSETS.mkdir(parents=True, exist_ok=True)

    import io
    frames = []
    for s in (16, 24, 32, 48, 64, 128, 256):
        pm = create_aura_logo_pixmap(s)
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        pm.save(buf, "PNG")
        buf.close()
        frames.append(Image.open(io.BytesIO(buf.data().data())))

    frames[-1].save(
        ICO_PATH,
        format="ICO",
        append_images=frames[:-1],
    )
    print(f"Generated multi-size icon: {ICO_PATH}")


def _write_version_file(
    out_path: Path,
    file_desc: str,
    internal_name: str,
    original_filename: str,
) -> Path:
    """Write a PyInstaller VSVersionInfo metadata file for Windows Explorer & AV scanners."""
    if str(PROJ_ROOT) not in sys.path:
        sys.path.insert(0, str(PROJ_ROOT))
    from aura_studio import __version__

    parts = [int(p) for p in __version__.split(".") if p.isdigit()]
    while len(parts) < 4:
        parts.append(0)
    ver_tuple = tuple(parts[:4])
    ver_str = ".".join(str(p) for p in ver_tuple)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    content = f"""# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={ver_tuple},
    prodvers={ver_tuple},
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable(
        '040904B0',
        [
          StringStruct('CompanyName', 'Black_Shark'),
          StringStruct('FileDescription', '{file_desc}'),
          StringStruct('FileVersion', '{ver_str}'),
          StringStruct('InternalName', '{internal_name}'),
          StringStruct('LegalCopyright', 'Copyright (c) 2026 Mohammad Zishan Eqbal (MIT License)'),
          StringStruct('OriginalFilename', '{original_filename}'),
          StringStruct('ProductName', 'Aura Studio'),
          StringStruct('ProductVersion', '{__version__}')
        ]
      )
    ]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""
    out_path.write_text(content, encoding="utf-8")
    return out_path


_TRIM_PATTERNS = (
    "opengl32sw.dll",
    "qt6network.dll",
    "qtnetwork.pyd",
    "qt6svg.dll",
    "pyside6\\translations\\",
    "pyside6/translations/",
    "qsvgicon.dll",
    "qsvg.dll",
    "qdirect2d.dll",
    "qtiff.dll",
    "pythonwin\\",
    "pythonwin/",
    "win32ui.pyd",
    "numpy\\",
    "numpy/",
    "numpy.libs\\",
    "numpy.libs/",
    "pil\\",
    "pil/",
    "_avif",
)


def _write_trimmed_spec(spec_path: Path, ver_file: Path, onefile: bool) -> Path:
    """Write a PyInstaller .spec file that excludes unused Qt modules/assets."""
    ico_posix = ICO_PATH.as_posix()
    main_posix = (PROJ_ROOT / "main.py").as_posix()
    proj_posix = PROJ_ROOT.as_posix()
    ver_posix = ver_file.as_posix()
    trim_repr = repr(_TRIM_PATTERNS)

    if onefile:
        bundle_block = f"""exe = EXE(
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
    version='{ver_posix}',
    icon=['{ico_posix}'],
)"""
    else:
        bundle_block = f"""exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='AuraStudio',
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
    version='{ver_posix}',
    icon=['{ico_posix}'],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='AuraStudio',
)"""

    spec_text = f"""# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules

hiddenimports = ['win32com.client', 'pythoncom', 'hid', 'pyaudiowpatch']
hiddenimports += collect_submodules('pynput')

_TRIM = {trim_repr}

def _keep_entry(entry):
    name = (entry[0] or '').lower()
    src = (entry[1] or '').lower() if len(entry) > 1 else ''
    return not any(p in name or p in src for p in _TRIM)

a = Analysis(
    ['{main_posix}'],
    pathex=['{proj_posix}'],
    binaries=[],
    datas=[('{ico_posix}', '.')],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={{}},
    runtime_hooks=[],
    excludes=[
        'PySide6.QtNetwork',
        'PySide6.QtSvg',
        'PySide6.QtSvgWidgets',
        'PySide6.QtOpenGL',
        'PySide6.QtOpenGLWidgets',
        'numpy',
        'PIL',
        'Pillow',
        'pythonwin',
        'win32ui',
    ],
    noarchive=False,
    optimize=0,
)
a.binaries = [b for b in a.binaries if _keep_entry(b)]
a.datas = [d for d in a.datas if _keep_entry(d)]
pyz = PYZ(a.pure)

{bundle_block}
"""
    spec_path.write_text(spec_text, encoding="utf-8")
    return spec_path


def build_app_exe() -> None:
    """Build trimmed portable single-file dist/AuraStudio.exe."""
    pyinstaller = str(Path(sys.executable).parent / "pyinstaller.exe")
    ver_file = _write_version_file(
        ROOT / "build" / "version_app.txt",
        "Aura Studio - Universal RGB & Ambilight Studio",
        "AuraStudio",
        "AuraStudio.exe",
    )
    spec_path = _write_trimmed_spec(ROOT / "AuraStudio.spec", ver_file, onefile=True)
    cmd = [pyinstaller, "--noconfirm", "--clean", "--distpath", str(DIST), str(spec_path)]
    subprocess.check_call(cmd, cwd=str(ROOT))


def build_app_onedir() -> None:
    """Build trimmed unpacked dist/AuraStudio_App/AuraStudio for Inno Setup."""
    import shutil

    pyinstaller = str(Path(sys.executable).parent / "pyinstaller.exe")
    ver_file = _write_version_file(
        ROOT / "build" / "version_app.txt",
        "Aura Studio - Universal RGB & Ambilight Studio",
        "AuraStudio",
        "AuraStudio.exe",
    )
    stage_dir = DIST / "AuraStudio_App"
    if stage_dir.exists():
        shutil.rmtree(stage_dir)
    spec_path = _write_trimmed_spec(ROOT / "build" / "AuraStudio_onedir.spec", ver_file, onefile=False)
    cmd = [pyinstaller, "--noconfirm", "--clean", "--distpath", str(stage_dir), str(spec_path)]
    subprocess.check_call(cmd, cwd=str(ROOT))

def _find_iscc() -> str:
    """Locate the Inno Setup compiler (ISCC.exe)."""
    import shutil

    found = shutil.which("ISCC")
    if found:
        return found
    for candidate in (
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe",
        Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
        Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
    ):
        if candidate.is_file():
            return str(candidate)
    raise FileNotFoundError(
        "Inno Setup 6 (ISCC.exe) not found. Install it with: winget install JRSoftware.InnoSetup"
    )


def build_setup_exe() -> None:
    if str(PROJ_ROOT) not in sys.path:
        sys.path.insert(0, str(PROJ_ROOT))
    from aura_studio import __version__

    iscc = _find_iscc()
    iss_path = ROOT / "AuraStudio_Setup.iss"
    cmd = [
        iscc,
        f"/DMyAppVersion={__version__}",
        str(iss_path),
    ]
    subprocess.check_call(cmd, cwd=str(ROOT))

if __name__ == "__main__":
    generate_icon()
    build_app_exe()
    build_app_onedir()
    build_setup_exe()
    print("Build complete:")
    print(f"  Portable EXE : {DIST / 'AuraStudio.exe'}")
    print(f"  Installer EXE: {DIST / 'AuraStudio_Setup.exe'}")
