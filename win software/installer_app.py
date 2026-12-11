"""Modern Liquid Glass Windows Installer & Uninstaller for Aura Studio."""

from __future__ import annotations

import ctypes
import json
import os
import shutil
import subprocess
import sys
import winreg
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
)

from aura_studio import __version__ as APP_VERSION
from aura_studio.ui.theme import create_aura_logo_icon, create_aura_logo_pixmap, get_aura_qss

APP_NAME = "Aura Studio"
PUBLISHER = "Aura Studio"
DEFAULT_INSTALL_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Programs" / "Aura Studio"
UNINSTALL_REG = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\AuraStudio"
RUN_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE_NAME = "AuraStudio"


def _resource_path(name: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / name


def _create_shortcut(lnk_path: Path, target: Path, icon_path: Path, work_dir: Path) -> None:
    import win32com.client  # type: ignore

    lnk_path.parent.mkdir(parents=True, exist_ok=True)
    shell = win32com.client.Dispatch("WScript.Shell")
    shortcut = shell.CreateShortCut(str(lnk_path))
    shortcut.Targetpath = str(target)
    shortcut.WorkingDirectory = str(work_dir)
    shortcut.IconLocation = str(icon_path) if icon_path.suffix.lower() == ".ico" else f"{icon_path},0"
    shortcut.Description = "Aura Studio - Universal RGB Controller"
    shortcut.save()


def _refresh_shell_icons() -> None:
    try:
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0x0000, None, None)
    except Exception:
        pass
    try:
        subprocess.run(
            ["ie4uinit.exe", "-show"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception:
        pass


def _register_uninstall(exe_path: Path, uninstaller_path: Path) -> None:
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_REG) as key:
        winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, APP_NAME)
        winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, APP_VERSION)
        winreg.SetValueEx(key, "Publisher", 0, winreg.REG_SZ, PUBLISHER)
        winreg.SetValueEx(key, "DisplayIcon", 0, winreg.REG_SZ, str(exe_path))
        winreg.SetValueEx(key, "InstallLocation", 0, winreg.REG_SZ, str(exe_path.parent))
        winreg.SetValueEx(key, "UninstallString", 0, winreg.REG_SZ, f'"{uninstaller_path}" --uninstall')
        winreg.SetValueEx(key, "NoModify", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(key, "NoRepair", 0, winreg.REG_DWORD, 1)


def _set_autostart(exe_path: Path, enabled: bool) -> None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, RUN_VALUE_NAME, 0, winreg.REG_SZ, f'"{exe_path}" --minimized')
            else:
                try:
                    winreg.DeleteValue(key, RUN_VALUE_NAME)
                except FileNotFoundError:
                    pass
    except OSError:
        pass


def _write_initial_prefs(auto_start: bool) -> None:
    cfg_dir = Path(os.environ.get("APPDATA", Path.home())) / "AuraStudio"
    cfg_path = cfg_dir / "config.json"
    try:
        cfg_dir.mkdir(parents=True, exist_ok=True)
        data = {}
        if cfg_path.exists():
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
        data["auto_start"] = auto_start
        cfg_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except Exception:
        pass


def _run_uninstall() -> None:
    try:
        subprocess.run(
            ["taskkill", "/F", "/IM", "AuraStudio.exe"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception:
        pass

    desktop_lnk = Path(os.environ.get("USERPROFILE", Path.home())) / "Desktop" / "Aura Studio.lnk"
    start_lnk = (
        Path(os.environ.get("APPDATA", Path.home()))
        / "Microsoft"
        / "Windows"
        / "Start Menu"
        / "Programs"
        / "Aura Studio.lnk"
    )
    for lnk in (desktop_lnk, start_lnk):
        try:
            lnk.unlink(missing_ok=True)
        except Exception:
            pass

    _set_autostart(DEFAULT_INSTALL_DIR / "AuraStudio.exe", False)

    install_dir = DEFAULT_INSTALL_DIR
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_REG) as key:
            loc, _ = winreg.QueryValueEx(key, "InstallLocation")
            if loc:
                install_dir = Path(loc)
    except Exception:
        pass

    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_REG)
    except Exception:
        pass

    try:
        (install_dir / "AuraStudio.exe").unlink(missing_ok=True)
    except Exception:
        pass

    app = QApplication.instance() or QApplication(sys.argv)
    QMessageBox.information(None, APP_NAME, "Aura Studio has been uninstalled.")


class InstallerDialog(QDialog):
    """Modern dark-glass installer window for Aura Studio."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Aura Studio Setup")
        self.setWindowIcon(create_aura_logo_icon(40))
        self.setFixedSize(560, 460)
        self.setStyleSheet(get_aura_qss())

        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 18)
        root.setSpacing(14)

        # Header with Logo
        hdr = QHBoxLayout()
        hdr.setSpacing(12)
        logo = QLabel()
        logo.setPixmap(create_aura_logo_pixmap(44))
        hdr.addWidget(logo)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        t_lbl = QLabel("AURA STUDIO SETUP")
        t_lbl.setObjectName("Title")
        s_lbl = QLabel(f"Version {APP_VERSION}  -  Universal RGB & External Keyboard Studio")
        s_lbl.setObjectName("Subtitle")
        title_col.addWidget(t_lbl)
        title_col.addWidget(s_lbl)
        hdr.addLayout(title_col)
        hdr.addStretch()
        root.addLayout(hdr)

        # Install Location Card
        loc_card = QFrame()
        loc_card.setObjectName("SubCard")
        loc_lay = QVBoxLayout(loc_card)
        loc_lay.setContentsMargins(14, 12, 14, 12)
        loc_lay.setSpacing(8)

        loc_hdr = QLabel("INSTALL LOCATION")
        loc_hdr.setObjectName("SectionHeader")
        loc_lay.addWidget(loc_hdr)

        path_row = QHBoxLayout()
        self.path_edit = QLineEdit(str(DEFAULT_INSTALL_DIR))
        browse_btn = QPushButton("Browse...")
        browse_btn.clicked.connect(self._browse_dir)
        path_row.addWidget(self.path_edit, 1)
        path_row.addWidget(browse_btn)
        loc_lay.addLayout(path_row)
        root.addWidget(loc_card)

        # Installation Options Card (all ticked by default)
        opt_card = QFrame()
        opt_card.setObjectName("SubCard")
        opt_lay = QVBoxLayout(opt_card)
        opt_lay.setContentsMargins(14, 12, 14, 12)
        opt_lay.setSpacing(9)

        opt_hdr = QLabel("INSTALLATION OPTIONS")
        opt_hdr.setObjectName("SectionHeader")
        opt_lay.addWidget(opt_hdr)

        self.desktop_chk = QCheckBox("Create Desktop shortcut")
        self.start_chk = QCheckBox("Create Start Menu shortcut")
        self.autostart_chk = QCheckBox("Start Aura Studio automatically with Windows")
        self.launch_chk = QCheckBox("Launch Aura Studio after installation")

        for chk in (
            self.desktop_chk,
            self.start_chk,
            self.autostart_chk,
            self.launch_chk,
        ):
            chk.setChecked(True)
            opt_lay.addWidget(chk)

        root.addWidget(opt_card)

        # Progress bar
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(8)
        root.addWidget(self.progress)

        # Action Buttons
        btns = QHBoxLayout()
        self.status_lbl = QLabel("Ready to install")
        self.status_lbl.setStyleSheet("color:#8E9EBC; font-size:12px;")
        btns.addWidget(self.status_lbl)
        btns.addStretch()

        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        btns.addWidget(cancel_btn)

        self.install_btn = QPushButton("Install Now")
        self.install_btn.setObjectName("AccentBtn")
        self.install_btn.setMinimumWidth(120)
        self.install_btn.clicked.connect(self._start_install)
        btns.addWidget(self.install_btn)
        root.addLayout(btns)

    def _browse_dir(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self, "Select Install Folder", self.path_edit.text()
        )
        if chosen:
            p = Path(chosen)
            if p.name.lower() != "aura studio":
                p = p / "Aura Studio"
            self.path_edit.setText(str(p))

    def _start_install(self) -> None:
        self.install_btn.setEnabled(False)
        self.status_lbl.setText("Installing Aura Studio...")
        self.progress.setValue(25)
        QTimer.singleShot(80, self._perform_install)

    def _perform_install(self) -> None:
        src_exe = _resource_path("AuraStudio.exe")
        if not src_exe.exists():
            QMessageBox.critical(self, "Error", f"Bundled AuraStudio.exe not found at {src_exe}")
            self.install_btn.setEnabled(True)
            return

        install_dir = Path(self.path_edit.text().strip() or str(DEFAULT_INSTALL_DIR))

        try:
            subprocess.run(
                ["taskkill", "/F", "/IM", "AuraStudio.exe"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except Exception:
            pass

        self.progress.setValue(50)
        install_dir.mkdir(parents=True, exist_ok=True)
        dest_exe = install_dir / "AuraStudio.exe"
        shutil.copy2(src_exe, dest_exe)

        src_ico = _resource_path("aura_studio.ico")
        icon_target = dest_exe
        if src_ico.exists():
            dest_ico = install_dir / "aura_studio.ico"
            shutil.copy2(src_ico, dest_ico)
            icon_target = dest_ico

        uninstaller_exe = install_dir / "AuraStudio_Setup.exe"
        if getattr(sys, "frozen", False):
            shutil.copy2(sys.executable, uninstaller_exe)

        self.progress.setValue(75)
        if self.desktop_chk.isChecked():
            desktop_lnk = Path(os.environ.get("USERPROFILE", Path.home())) / "Desktop" / "Aura Studio.lnk"
            _create_shortcut(desktop_lnk, dest_exe, icon_target, install_dir)

        if self.start_chk.isChecked():
            start_lnk = (
                Path(os.environ.get("APPDATA", Path.home()))
                / "Microsoft"
                / "Windows"
                / "Start Menu"
                / "Programs"
                / "Aura Studio.lnk"
            )
            _create_shortcut(start_lnk, dest_exe, icon_target, install_dir)

        taskbar_lnk = (
            Path(os.environ.get("APPDATA", Path.home()))
            / "Microsoft"
            / "Internet Explorer"
            / "Quick Launch"
            / "User Pinned"
            / "TaskBar"
            / "Aura Studio.lnk"
        )
        if taskbar_lnk.exists():
            _create_shortcut(taskbar_lnk, dest_exe, icon_target, install_dir)

        auto_start = self.autostart_chk.isChecked()
        _set_autostart(dest_exe, auto_start)
        _write_initial_prefs(auto_start=auto_start)
        _register_uninstall(dest_exe, uninstaller_exe)
        _refresh_shell_icons()

        self.progress.setValue(100)
        self.status_lbl.setText("Installation complete!")

        if self.launch_chk.isChecked():
            subprocess.Popen([str(dest_exe)], cwd=str(install_dir))

        QMessageBox.information(self, "Aura Studio Setup", "Aura Studio has been installed successfully!")
        self.accept()


def _run_silent_update() -> None:
    """Silently update an existing Aura Studio installation and relaunch it."""
    import time

    install_dir = DEFAULT_INSTALL_DIR
    if "--target-dir" in sys.argv:
        try:
            idx = sys.argv.index("--target-dir")
            if idx + 1 < len(sys.argv) and sys.argv[idx + 1].strip():
                install_dir = Path(sys.argv[idx + 1].strip())
        except Exception:
            pass
    else:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_REG) as key:
                loc, _ = winreg.QueryValueEx(key, "InstallLocation")
                if isinstance(loc, str) and loc.strip():
                    install_dir = Path(loc.strip())
        except OSError:
            pass

    time.sleep(0.8)
    try:
        subprocess.run(
            ["taskkill", "/F", "/IM", "AuraStudio.exe"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        time.sleep(0.4)
    except Exception:
        pass

    src_exe = _resource_path("AuraStudio.exe")
    if not src_exe.exists():
        return

    install_dir.mkdir(parents=True, exist_ok=True)
    dest_exe = install_dir / "AuraStudio.exe"
    shutil.copy2(src_exe, dest_exe)

    src_ico = _resource_path("aura_studio.ico")
    if src_ico.exists():
        shutil.copy2(src_ico, install_dir / "aura_studio.ico")

    uninstaller_exe = install_dir / "AuraStudio_Setup.exe"
    if getattr(sys, "frozen", False):
        try:
            shutil.copy2(sys.executable, uninstaller_exe)
        except Exception:
            pass

    _register_uninstall(dest_exe, uninstaller_exe)
    _refresh_shell_icons()
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen([str(dest_exe)], cwd=str(install_dir), creationflags=flags)


def main() -> int:
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("AuraStudio.Setup.2")
    except Exception:
        pass
    if "--silent-update" in sys.argv:
        _run_silent_update()
        return 0
    app = QApplication(sys.argv)
    app.setWindowIcon(create_aura_logo_icon())
    if "--uninstall" in sys.argv:
        _run_uninstall()
        return 0
    dlg = InstallerDialog()
    dlg.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
