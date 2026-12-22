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


def build_app_exe() -> None:
    pyinstaller = str(Path(sys.executable).parent / "pyinstaller.exe")
    cmd = [
        pyinstaller,
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name", "AuraStudio",
        "--icon", str(ICO_PATH),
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
    cmd = [
        pyinstaller,
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name", "AuraStudio_Setup",
        "--icon", str(ICO_PATH),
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
