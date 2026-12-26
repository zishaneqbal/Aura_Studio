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


def build_app_exe() -> None:
    pyinstaller = str(Path(sys.executable).parent / "pyinstaller.exe")
    ver_file = _write_version_file(
        ROOT / "build" / "version_app.txt",
        "Aura Studio - Universal RGB & Ambilight Studio",
        "AuraStudio",
        "AuraStudio.exe",
    )
    cmd = [
        pyinstaller,
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name", "AuraStudio",
        "--icon", str(ICO_PATH),
        "--version-file", str(ver_file),
        "--paths", str(PROJ_ROOT),
        "--add-data", f"{ICO_PATH};.",
        "--collect-submodules", "pynput",
        "--hidden-import", "win32com.client",
        "--hidden-import", "pythoncom",
        "--hidden-import", "hid",
        "--hidden-import", "pyaudiowpatch",
        "--hidden-import", "PIL",
        str(PROJ_ROOT / "main.py"),
    ]
    subprocess.check_call(cmd, cwd=str(ROOT))

def build_setup_exe() -> None:
    pyinstaller = str(Path(sys.executable).parent / "pyinstaller.exe")
    app_exe = DIST / "AuraStudio.exe"
    ver_file = _write_version_file(
        ROOT / "build" / "version_setup.txt",
        "Aura Studio Setup Wizard",
        "AuraStudio_Setup",
        "AuraStudio_Setup.exe",
    )
    cmd = [
        pyinstaller,
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name", "AuraStudio_Setup",
        "--icon", str(ICO_PATH),
        "--version-file", str(ver_file),
        "--paths", str(PROJ_ROOT),
        "--add-data", f"{app_exe};.",
        "--add-data", f"{ICO_PATH};.",
        "--add-data", f"{PROJ_ROOT / 'LICENSE'};.",
        "--hidden-import", "win32com.client",
        "--hidden-import", "pythoncom",
        str(ROOT / "installer_app.py"),
    ]
    subprocess.check_call(cmd, cwd=str(ROOT))

if __name__ == "__main__":
    generate_icon()
    build_app_exe()
    build_setup_exe()
    print("Build complete:")
    print(f"  Portable EXE : {DIST / 'AuraStudio.exe'}")
    print(f"  Installer EXE: {DIST / 'AuraStudio_Setup.exe'}")
