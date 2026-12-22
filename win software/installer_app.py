"""Standard Windows Setup Wizard & Uninstaller for Aura Studio."""

import ctypes
import json
import os
import shutil
import subprocess
import sys
import winreg
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWizard,
    QWizardPage,
)

if not getattr(sys, "frozen", False):
    _proj_root = str(Path(__file__).resolve().parent.parent)
    if _proj_root not in sys.path:
        sys.path.insert(0, _proj_root)

from aura_studio import __version__ as APP_VERSION
from aura_studio.ui.theme import create_aura_logo_icon, create_aura_logo_pixmap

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

DEFAULT_MIT_LICENSE = """MIT License

Copyright (c) 2026 Mohammad Zishan Eqbal

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE."""


def _format_license_paragraphs(raw_text: str) -> str:
    """Unwrap hard line breaks inside paragraphs so QPlainTextEdit wraps cleanly."""
    normalized = raw_text.replace("\r\n", "\n").strip()
    paragraphs = [
        " ".join(line.strip() for line in para.splitlines() if line.strip())
        for para in normalized.split("\n\n")
    ]
    return "\n\n".join(p for p in paragraphs if p)


def _load_license_text() -> str:
    for candidate in (
        _resource_path("LICENSE"),
        Path(__file__).resolve().parent.parent / "LICENSE",
    ):
        if candidate.is_file():
            try:
                return _format_license_paragraphs(candidate.read_text(encoding="utf-8"))
            except Exception:
                pass
    return _format_license_paragraphs(DEFAULT_MIT_LICENSE)


class LicensePage(QWizardPage):
    """Standard MIT License Agreement page requiring explicit acceptance."""

    def __init__(self) -> None:
        super().__init__()
        self.setTitle("License Agreement")
        self.setSubTitle("Please read the following important information before continuing.")

        lay = QVBoxLayout(self)
        lay.setSpacing(10)

        prompt = QLabel(
            "Please read the following License Agreement. You must accept the terms of "
            "this agreement before continuing with the installation."
        )
        prompt.setWordWrap(True)
        lay.addWidget(prompt)

        self.license_view = QPlainTextEdit()
        self.license_view.setReadOnly(True)
        self.license_view.setFont(QFont("Segoe UI", 9))
        self.license_view.document().setDocumentMargin(10)
        self.license_view.setPlainText(_load_license_text())
        lay.addWidget(self.license_view, 1)

        self.accept_radio = QRadioButton("I accept the agreement")
        self.decline_radio = QRadioButton("I do not accept the agreement")
        self.decline_radio.setChecked(True)
        self.accept_radio.toggled.connect(self.completeChanged)
        lay.addWidget(self.accept_radio)
        lay.addWidget(self.decline_radio)

    def isComplete(self) -> bool:
        return self.accept_radio.isChecked()


class DestinationPage(QWizardPage):
    """Standard install folder selection page."""

    def __init__(self) -> None:
        super().__init__()
        self.setTitle("Select Destination Location")
        self.setSubTitle(f"Where should {APP_NAME} be installed?")

        lay = QVBoxLayout(self)
        lay.setSpacing(10)

        info = QLabel(
            f"Setup will install {APP_NAME} into the following folder.\n\n"
            "To continue, click Next. If you would like to select a different folder, click Browse."
        )
        info.setWordWrap(True)
        lay.addWidget(info)

        row = QHBoxLayout()
        self.path_edit = QLineEdit(str(DEFAULT_INSTALL_DIR))
        browse_btn = QPushButton("Browse...")
        browse_btn.clicked.connect(self._browse_dir)
        row.addWidget(self.path_edit, 1)
        row.addWidget(browse_btn)
        lay.addLayout(row)
        lay.addStretch()

    def _browse_dir(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self, "Select Install Folder", self.path_edit.text()
        )
        if chosen:
            p = Path(chosen)
            if p.name.lower() != "aura studio":
                p = p / "Aura Studio"
            self.path_edit.setText(str(p))


class TasksPage(QWizardPage):
    """Standard additional installation tasks page."""

    def __init__(self) -> None:
        super().__init__()
        self.setTitle("Select Additional Tasks")
        self.setSubTitle("Which additional tasks should be performed?")

        lay = QVBoxLayout(self)
        lay.setSpacing(10)

        info = QLabel(
            f"Select the additional tasks you would like Setup to perform while installing {APP_NAME}, "
            "then click Next."
        )
        info.setWordWrap(True)
        lay.addWidget(info)

        self.desktop_chk = QCheckBox("Create a desktop shortcut")
        self.desktop_chk.setChecked(True)
        self.start_chk = QCheckBox("Create a Start Menu shortcut")
        self.start_chk.setChecked(True)
        self.autostart_chk = QCheckBox("Start Aura Studio automatically with Windows")
        self.autostart_chk.setChecked(True)
        lay.addWidget(self.desktop_chk)
        lay.addWidget(self.start_chk)
        lay.addWidget(self.autostart_chk)
        lay.addStretch()


class InstallPage(QWizardPage):
    """Standard installation progress page."""

    def __init__(self, wizard: "SetupWizard") -> None:
        super().__init__()
        self._wizard = wizard
        self._done = False
        self.setTitle("Installing")
        self.setSubTitle(f"Please wait while Setup installs {APP_NAME} on your computer.")

        lay = QVBoxLayout(self)
        lay.setSpacing(10)

        self.status_lbl = QLabel(f"Preparing to install {APP_NAME}...")
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        lay.addWidget(self.status_lbl)
        lay.addWidget(self.progress)
        lay.addStretch()

    def isComplete(self) -> bool:
        return self._done

    def initializePage(self) -> None:
        self._done = False
        self.completeChanged.emit()
        self.progress.setValue(20)
        self.status_lbl.setText(f"Installing {APP_NAME}...")
        QTimer.singleShot(80, self._perform_install)

    def _perform_install(self) -> None:
        src_exe = _resource_path("AuraStudio.exe")
        if not src_exe.exists():
            QMessageBox.critical(self, "Error", f"Bundled AuraStudio.exe not found at {src_exe}")
            return

        install_dir = Path(self._wizard.dest_page.path_edit.text().strip() or str(DEFAULT_INSTALL_DIR))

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
        if self._wizard.tasks_page.desktop_chk.isChecked():
            desktop_lnk = Path(os.environ.get("USERPROFILE", Path.home())) / "Desktop" / "Aura Studio.lnk"
            _create_shortcut(desktop_lnk, dest_exe, icon_target, install_dir)

        if self._wizard.tasks_page.start_chk.isChecked():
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

        auto_start = self._wizard.tasks_page.autostart_chk.isChecked()
        _set_autostart(dest_exe, auto_start)
        _write_initial_prefs(auto_start=auto_start)
        _register_uninstall(dest_exe, uninstaller_exe)
        _refresh_shell_icons()

        self._wizard.installed_exe = dest_exe
        self._wizard.installed_dir = install_dir
        self.progress.setValue(100)
        self.status_lbl.setText("Installation complete.")
        self._done = True
        self.completeChanged.emit()
        self._wizard.next()


class FinishPage(QWizardPage):
    """Standard Setup completion page."""

    def __init__(self) -> None:
        super().__init__()
        self.setTitle(f"Completing the {APP_NAME} Setup Wizard")
        self.setSubTitle(f"Setup has finished installing {APP_NAME} on your computer.")

        lay = QVBoxLayout(self)
        lay.setSpacing(12)

        info = QLabel("Click Finish to exit Setup.")
        info.setWordWrap(True)
        lay.addWidget(info)

        self.launch_chk = QCheckBox(f"Launch {APP_NAME}")
        self.launch_chk.setChecked(True)
        lay.addWidget(self.launch_chk)
        lay.addStretch()


class SetupWizard(QWizard):
    """Default Windows-style Setup Wizard with MIT License Agreement."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"Setup - {APP_NAME} version {APP_VERSION}")
        self.setWindowIcon(create_aura_logo_icon(32))
        self.setWizardStyle(QWizard.WizardStyle.ModernStyle)
        self.setPixmap(QWizard.WizardPixmap.LogoPixmap, create_aura_logo_pixmap(44))
        self.setOption(QWizard.WizardOption.NoBackButtonOnStartPage, True)
        self.resize(560, 420)

        self.installed_exe: Path | None = None
        self.installed_dir: Path | None = None

        self.license_page = LicensePage()
        self.dest_page = DestinationPage()
        self.tasks_page = TasksPage()
        self.install_page = InstallPage(self)
        self.finish_page = FinishPage()

        self.addPage(self.license_page)
        self.addPage(self.dest_page)
        self.addPage(self.tasks_page)
        self.addPage(self.install_page)
        self.addPage(self.finish_page)

        self._header_aligned = False
        self.accepted.connect(self._on_finished)

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        if not self._header_aligned:
            self._header_aligned = True
            self._align_header()

    def _align_header(self) -> None:
        """Left-align title & subtitle in QWizard ModernStyle header and center the logo."""
        from PySide6.QtWidgets import QGridLayout

        for lbl in self.findChildren(QLabel):
            if lbl.text() == self.license_page.title():
                header = lbl.parentWidget()
                if header is None or not isinstance(header.layout(), QGridLayout):
                    return
                grid = header.layout()
                # Move subtitle label from col 2 to col 1 (matching title) and center logo
                if grid.count() >= 3:
                    sub_item = grid.itemAt(1)
                    logo_item = grid.itemAt(2)
                    if sub_item and sub_item.widget():
                        sub_w = sub_item.widget()
                        grid.removeWidget(sub_w)
                        grid.addWidget(sub_w, 4, 1, 1, 2)
                    if logo_item and logo_item.widget():
                        logo_item.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight)
                break

    def _on_finished(self) -> None:
        if (
            self.finish_page.launch_chk.isChecked()
            and self.installed_exe is not None
            and self.installed_exe.exists()
            and self.installed_dir is not None
        ):
            subprocess.Popen([str(self.installed_exe)], cwd=str(self.installed_dir))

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
    try:
        app.setStyle("windowsvista")
    except Exception:
        pass
    app.setWindowIcon(create_aura_logo_icon())
    if "--uninstall" in sys.argv:
        _run_uninstall()
        return 0
    dlg = SetupWizard()
    dlg.show()
    return app.exec()

if __name__ == "__main__":
    sys.exit(main())
