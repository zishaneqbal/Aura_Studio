"""Settings & Devices dialog for Aura Studio."""

import os
import threading
import webbrowser
from pathlib import Path
from collections.abc import Callable

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListView,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from aura_studio import __version__ as APP_VERSION
from aura_studio.config import AppConfig, save_config, set_windows_autostart
from aura_studio.hardware import RGBController
from aura_studio.hardware.controller import list_usb_hid_keyboards
from aura_studio.hardware.plugin_manager import (
    build_github_issue_url,
    download_plugin_for_device,
    has_curated_plugin,
)
from aura_studio.updater import (
    UpdateCheckResult,
    check_for_updates,
    download_update,
    launch_update_installer,
)

from .theme import LiquidComboBox, apply_expo_reveal, create_aura_logo_icon, get_aura_qss, show_glass_message

class SettingsDialog(QDialog):
    """Modal dialog for Devices, Hardware Plugins, and App Settings."""

    _updateChecked = Signal(object)
    _downloadProgress = Signal(int)
    _downloadFinished = Signal(str, str)

    def __init__(
        self,
        config: AppConfig,
        controller: RGBController,
        on_status_changed: Callable[[], None] | None = None,
        on_fps_changed: Callable[[int], None] | None = None,
        cached_update: UpdateCheckResult | None = None,
        downloaded_update_path: Path | None = None,
        downloading_update: bool = False,
        download_pct: int = 0,
        prompt_unsupported: bool = False,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.cfg = config
        self.controller = controller
        self._on_status_changed = on_status_changed
        self._on_fps_changed = on_fps_changed
        self._pending_update: UpdateCheckResult | None = None
        self._downloaded_update_path: Path | None = (
            downloaded_update_path if (downloaded_update_path and downloaded_update_path.exists()) else None
        )
        self._downloading_update: bool = bool(downloading_update)

        self._updateChecked.connect(self._on_update_checked)
        self._downloadProgress.connect(self._on_download_progress)
        self._downloadFinished.connect(self._on_download_finished)

        self.setWindowTitle("Aura Studio - Devices & Settings")
        self.setWindowIcon(create_aura_logo_icon(32))
        self.resize(980, 540)
        self.setMinimumSize(720, 440)
        self.setStyleSheet(get_aura_qss())

        self._build_ui()
        self.refresh_devices()
        for cb in (self.target_combo, self.fps_combo, self.layout_combo):
            try:
                cb.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                cb.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
                view = cb.view()
                if isinstance(view, QListView):
                    view.setSpacing(2)
            except Exception:
                pass
        if self._downloaded_update_path is not None:
            self._pending_update = cached_update
            ver = cached_update.latest_version if cached_update else "new"
            self._show_restart_to_update_btn(ver)
        elif self._downloading_update and cached_update is not None:
            self._pending_update = cached_update
            self.check_update_btn.setVisible(False)
            self.update_action_btn.setText("Downloading...")
            self.update_action_btn.setEnabled(False)
            self.update_action_btn.setVisible(True)
            self.update_status_lbl.setText(f"Downloading update... {download_pct}%")
        elif cached_update is not None:
            self._on_update_checked(cached_update)
        elif os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            self._on_check_updates_clicked()
        if prompt_unsupported and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            QTimer.singleShot(150, self._prompt_unsupported_device_dialog)
        apply_expo_reveal(self, duration_ms=900)

    def _build_ui(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(16)

        cols = QHBoxLayout()
        cols.setSpacing(16)
        cols.addWidget(self._build_devices_tab(), 3)
        cols.addWidget(self._build_app_settings_tab(), 2)
        lay.addLayout(cols, 1)

        foot = QHBoxLayout()
        diag_btn = QPushButton("Copy Diagnostics")
        diag_btn.clicked.connect(self._on_copy_diagnostics)
        foot.addWidget(diag_btn)
        foot.addStretch()
        close_btn = QPushButton("Done")
        close_btn.setObjectName("AccentBtn")
        close_btn.clicked.connect(self.accept)
        foot.addWidget(close_btn)
        lay.addLayout(foot)

    def _build_devices_tab(self) -> QWidget:
        tab = QWidget()
        tab.setStyleSheet("background: transparent;")
        lay = QVBoxLayout(tab)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        # Target + Built-in card
        top_card = QFrame()
        top_card.setObjectName("SubCard")
        top_lay = QVBoxLayout(top_card)
        top_lay.setContentsMargins(14, 12, 14, 12)
        top_lay.setSpacing(8)

        tgt_row = QHBoxLayout()
        tgt_row.addWidget(QLabel("Output Target:"))
        self.target_combo = LiquidComboBox()
        self.target_combo.addItem("All Devices (Built-in + External)", "all")
        self.target_combo.addItem("External RGB Keyboards Only", "external")
        self.target_combo.addItem("Built-in Laptop Only", "builtin")
        idx = self.target_combo.findData(self.cfg.device_target)
        if idx >= 0:
            self.target_combo.setCurrentIndex(idx)
        self.target_combo.currentIndexChanged.connect(self._on_target_changed)
        tgt_row.addWidget(self.target_combo, 1)

        rescan_btn = QPushButton("Re-scan Hardware")
        rescan_btn.setObjectName("CyanGlassBtn")
        rescan_btn.clicked.connect(self._on_rescan)
        tgt_row.addWidget(rescan_btn)
        top_lay.addLayout(tgt_row)

        self.builtin_lbl = QLabel("Built-in Backlight: Checking...")
        self.builtin_lbl.setStyleSheet("color:#C2CDE0; font-size:12px;")
        top_lay.addWidget(self.builtin_lbl)

        self.usb_lbl = QLabel("Connected Keyboards: Scanning...")
        self.usb_lbl.setWordWrap(True)
        self.usb_lbl.setStyleSheet("color:#8E9EBC; font-size:12px;")
        top_lay.addWidget(self.usb_lbl)
        lay.addWidget(top_card)

        # External RGB Keyboards & 1-Click Plugins card
        ext_card = QFrame()
        ext_card.setObjectName("SubCard")
        ext_lay = QVBoxLayout(ext_card)
        ext_lay.setContentsMargins(14, 12, 14, 12)
        ext_lay.setSpacing(8)

        hdr_row = QHBoxLayout()
        hdr = QLabel("EXTERNAL KEYBOARDS & PLUGINS (USB / 2.4GHz / BT)")
        hdr.setObjectName("SectionHeader")
        hdr_row.addWidget(hdr)
        hdr_row.addStretch()

        self.download_plugins_btn = QPushButton("Download Needed Plugins")
        self.download_plugins_btn.setObjectName("VioletGlassBtn")
        self.download_plugins_btn.clicked.connect(self._on_download_plugins)
        hdr_row.addWidget(self.download_plugins_btn)
        ext_lay.addLayout(hdr_row)

        self.device_list = QListWidget()
        self.device_list.setWordWrap(True)
        self.device_list.itemChanged.connect(self._on_device_item_toggled)
        ext_lay.addWidget(self.device_list, 1)

        tip = QLabel(
            "Aura Studio natively supports HID LampArray, QMK/VIA, Hydra 10, Logitech HID++, "
            "ASUS, Razer, Corsair, SteelSeries, and HyperX. Other devices can download their plugin in 1 click."
        )
        tip.setWordWrap(True)
        tip.setStyleSheet("color:#7E8CA8; font-size:11px;")
        ext_lay.addWidget(tip)

        lay.addWidget(ext_card, 1)
        return tab

    def _build_app_settings_tab(self) -> QWidget:
        tab = QWidget()
        tab.setStyleSheet("background: transparent;")
        lay = QVBoxLayout(tab)
        lay.setContentsMargins(0, 0, 0, 0)

        card = QFrame()
        card.setObjectName("SubCard")
        c_lay = QVBoxLayout(card)
        c_lay.setContentsMargins(16, 14, 16, 14)
        c_lay.setSpacing(10)

        hdr = QLabel(f"APPLICATION & STARTUP (v{APP_VERSION})")
        hdr.setObjectName("SectionHeader")
        c_lay.addWidget(hdr)

        self.autostart_chk = QCheckBox("Start Aura Studio automatically with Windows")
        self.autostart_chk.setChecked(self.cfg.auto_start)
        self.autostart_chk.toggled.connect(self._on_autostart_toggled)
        c_lay.addWidget(self.autostart_chk)

        self.tray_chk = QCheckBox("Minimize to System Tray when closing window")
        self.tray_chk.setChecked(self.cfg.minimize_to_tray)
        self.tray_chk.toggled.connect(self._on_tray_toggled)
        c_lay.addWidget(self.tray_chk)

        self.start_min_chk = QCheckBox("Start minimized to System Tray")
        self.start_min_chk.setChecked(self.cfg.start_minimized)
        self.start_min_chk.toggled.connect(self._on_start_min_toggled)
        c_lay.addWidget(self.start_min_chk)

        self.screen_power_chk = QCheckBox("Turn off keyboard lights when screen turns off / sleeps")
        self.screen_power_chk.setChecked(self.cfg.follow_screen_power)
        self.screen_power_chk.toggled.connect(self._on_screen_power_toggled)
        c_lay.addWidget(self.screen_power_chk)

        sep1 = QFrame()
        sep1.setFixedHeight(1)
        sep1.setStyleSheet("background: rgba(255, 255, 255, 22); border: none;")
        c_lay.addSpacing(2)
        c_lay.addWidget(sep1)
        c_lay.addSpacing(2)

        disp_hdr = QLabel("DISPLAY & PERFORMANCE")
        disp_hdr.setObjectName("SectionHeader")
        c_lay.addWidget(disp_hdr)

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)
        grid.setColumnStretch(1, 1)

        grid.addWidget(QLabel("Effect Refresh Rate:"), 0, 0)
        self.fps_combo = LiquidComboBox()
        for fps in (20, 30, 60, 120, 144):
            self.fps_combo.addItem(f"{fps} Hz", fps)
        f_idx = self.fps_combo.findData(self.cfg.fps_limit)
        if f_idx >= 0:
            self.fps_combo.setCurrentIndex(f_idx)
        self.fps_combo.currentIndexChanged.connect(self._on_fps_combo_changed)
        grid.addWidget(self.fps_combo, 0, 1)

        grid.addWidget(QLabel("Preview Keyboard Layout:"), 1, 0)
        self.layout_combo = LiquidComboBox()
        self.layout_combo.addItem("Auto-Detect (Recommended)", "Auto")
        for lid, lbl in (
            ("60%", "60% Mini (61-Key)"),
            ("65%", "65% Compact (68-Key)"),
            ("75%", "75% Compact (84-Key)"),
            ("TKL", "TKL 80% (87-Key)"),
            ("96%", "96% / Laptop Numpad (100-Key)"),
            ("100%", "Full-Size 100% (104-Key)"),
        ):
            self.layout_combo.addItem(lbl, lid)
        l_idx = max(0, self.layout_combo.findData(self.cfg.preview_layout))
        self.layout_combo.setCurrentIndex(l_idx)
        self.layout_combo.currentIndexChanged.connect(self._on_layout_combo_changed)
        grid.addWidget(self.layout_combo, 1, 1)
        c_lay.addLayout(grid)

        sep2 = QFrame()
        sep2.setFixedHeight(1)
        sep2.setStyleSheet("background: rgba(255, 255, 255, 22); border: none;")
        c_lay.addSpacing(2)
        c_lay.addWidget(sep2)
        c_lay.addSpacing(2)

        upd_hdr = QLabel("SOFTWARE UPDATES")
        upd_hdr.setObjectName("SectionHeader")
        c_lay.addWidget(upd_hdr)

        upd_row = QHBoxLayout()
        upd_row.setSpacing(12)
        self.check_update_btn = QPushButton("Check for Updates")
        self.check_update_btn.setObjectName("BlueGlassBtn")
        self.check_update_btn.clicked.connect(self._on_check_updates_clicked)
        self.update_action_btn = QPushButton("Restart to update")
        self.update_action_btn.setObjectName("UpdateReadyBtn")
        self.update_action_btn.setVisible(False)
        self.update_action_btn.clicked.connect(self._on_update_action_clicked)
        self.update_status_lbl = QLabel(f"Current: v{APP_VERSION}")
        self.update_status_lbl.setStyleSheet("color:#949BAA; font-size:12px;")
        upd_row.addWidget(self.check_update_btn)
        upd_row.addWidget(self.update_action_btn)
        upd_row.addWidget(self.update_status_lbl, 1)
        c_lay.addLayout(upd_row)

        c_lay.addStretch()
        lay.addWidget(card)
        return tab

    def refresh_devices(self) -> None:
        if self.controller.asus.connected:
            self.builtin_lbl.setText(
                f"Built-in Backlight: Connected ({self.controller.asus.backend_name})"
            )
        elif self.controller.asus.needs_admin:
            self.builtin_lbl.setText(
                "Built-in Backlight: Elevation needed (click 'Run as Admin' on main window)"
            )
        else:
            self.builtin_lbl.setText(
                "Built-in Backlight: Not detected (Preview / External mode)"
            )

        usb_kbs = list_usb_hid_keyboards()
        self.usb_lbl.setText(
            "Connected Keyboards (USB / 2.4GHz / BT): " + (", ".join(usb_kbs[:4]) if usb_kbs else "None")
        )

        self.device_list.blockSignals(True)
        self.device_list.clear()

        direct_devs = self.controller.get_direct_hid_devices()
        for dev in direct_devs:
            item = QListWidgetItem(f"{dev.name}  [{dev.transport} • {dev.protocol} • {dev.led_count} LEDs]")
            item.setData(Qt.ItemDataRole.UserRole, dev.name)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            checked = dev.name not in self.cfg.disabled_devices
            item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
            self.device_list.addItem(item)

        unsupported = self.controller.get_unsupported_keyboards()
        for udev in unsupported:
            item = QListWidgetItem(
                f"{udev.name} ({udev.vid:04X}:{udev.pid:04X}) [{udev.transport}] - Plugin needed (click Download Needed Plugins)"
            )
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.device_list.addItem(item)

        self.download_plugins_btn.setVisible(bool(unsupported))

        if self.device_list.count() == 0:
            item = QListWidgetItem(
                "No external RGB keyboards detected yet. Plug in or pair a keyboard and click Re-scan Hardware."
            )
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.device_list.addItem(item)

        self.device_list.blockSignals(False)

        if self._on_status_changed:
            self._on_status_changed()

    def _show_report_issue_popup(self, udev, message: str) -> None:
        confirmed = show_glass_message(
            parent=self,
            title="Compatible Plugin Not Available",
            subtitle=f"{udev.name} ({udev.vid:04X}:{udev.pid:04X}) via {udev.transport}",
            message=f"{message}\n\nClick 'Report Issue on GitHub' to request compatible support on the Aura Studio repo.",
            tone="warning",
            confirm_text="Report Issue on GitHub",
            confirm_role="AccentBtn",
            cancel_text="Close",
        )
        if confirmed:
            webbrowser.open(build_github_issue_url(udev.vid, udev.pid, udev.name, udev.transport))

    def _prompt_unsupported_device_dialog(self) -> None:
        unsupported = self.controller.get_unsupported_keyboards()
        if not unsupported:
            return
        udev = unsupported[0]
        if has_curated_plugin(udev.vid, udev.pid):
            confirmed = show_glass_message(
                parent=self,
                title="Compatible Hardware Plugin Available",
                subtitle=f"{udev.name} ({udev.vid:04X}:{udev.pid:04X}) via {udev.transport}",
                message="An exact compatible RGB plugin is available for this keyboard.\nClick 'Download Plugin' to install it.",
                tone="info",
                confirm_text="Download Plugin",
                confirm_role="VioletGlassBtn",
                cancel_text="Later",
            )
            if confirmed:
                ok, msg = download_plugin_for_device(udev.vid, udev.pid, udev.name)
                if ok:
                    self.controller.scan_direct_hid()
                    self.refresh_devices()
                    show_glass_message(
                        self,
                        "Plugin Installed",
                        msg,
                        tone="success",
                        confirm_role="UpdateReadyBtn",
                    )
                else:
                    self._show_report_issue_popup(udev, msg)
        else:
            self._show_report_issue_popup(
                udev,
                f"No compatible RGB plugin is available yet for {udev.name} ({udev.vid:04X}:{udev.pid:04X}).",
            )

    def _on_download_plugins(self) -> None:
        unsupported = self.controller.get_unsupported_keyboards()
        if not unsupported:
            return
        installed_msgs = []
        missing_devs = []
        for udev in unsupported:
            ok, msg = download_plugin_for_device(udev.vid, udev.pid, udev.name)
            if ok:
                installed_msgs.append(msg)
            else:
                missing_devs.append((udev, msg))
        self.controller.scan_direct_hid()
        self.refresh_devices()
        if installed_msgs:
            show_glass_message(
                self,
                "Aura Studio Plugins",
                "\n".join(installed_msgs),
                tone="success",
                confirm_role="UpdateReadyBtn",
            )
        for udev, msg in missing_devs[:1]:
            self._show_report_issue_popup(udev, msg)

    def _on_target_changed(self) -> None:
        target = self.target_combo.currentData()
        if target:
            self.cfg.device_target = target
            self.controller.set_device_target(target)
            save_config(self.cfg)
            self.refresh_devices()

    def _on_rescan(self) -> None:
        self.controller.asus.probe()
        self.controller.scan_direct_hid()
        self.refresh_devices()

    def _on_copy_diagnostics(self) -> None:
        lines = [
            f"Aura Studio v{APP_VERSION}",
            f"Manufacturer: {self.controller.asus.manufacturer}",
            f"Backend: {self.controller.asus.backend_name} (connected={self.controller.asus.connected}, needs_admin={self.controller.asus.needs_admin})",
            f"InsydeDCHU: {self.controller.asus._find_insyde_dchu_paths()}",
            f"LastError: {self.controller.asus.last_error or 'None'}",
        ]
        try:
            import win32com.client  # type: ignore

            wmi = win32com.client.GetObject(r"winmgmts:\\.\root\wmi")
            wmi_hits = []
            for cls_obj in wmi.SubclassesOf():
                cname = str(getattr(getattr(cls_obj, "Path_", None), "Class", "") or "")
                up_c = cname.upper()
                if any(tok in up_c for tok in ("KB", "LED", "RGB", "CLEVO", "ACER", "ALG", "CLV", "LIGHT", "ACPI")):
                    meths = [str(m.Name) for m in getattr(cls_obj, "Methods_", [])]
                    wmi_hits.append(f"{cname}({','.join(meths)})")
            lines.append("WMI Matches: " + ("; ".join(wmi_hits) if wmi_hits else "None"))
        except Exception as exc:
            lines.append(f"WMI Scan Error: {exc}")

        try:
            import hid  # type: ignore

            hid_hits = []
            for info in hid.enumerate():
                vid = int(info.get("vendor_id", 0))
                pid = int(info.get("product_id", 0))
                up = int(info.get("usage_page", 0))
                u = int(info.get("usage", 0))
                prod = (info.get("product_string") or "").strip()
                if up >= 0xFF00 or up == 0x59 or vid == 0x048D or "keyboard" in prod.lower():
                    hid_hits.append(f"{vid:04X}:{pid:04X} UP={up:04X} U={u:04X} '{prod}'")
            lines.append("HID Matches: " + ("; ".join(hid_hits[:20]) if hid_hits else "None"))
        except Exception as exc:
            lines.append(f"HID Scan Error: {exc}")

        QApplication.clipboard().setText("\n".join(lines))
        show_glass_message(
            self,
            "Diagnostics Copied",
            "Hardware diagnostics have been copied to your clipboard.",
            tone="success",
            confirm_role="UpdateReadyBtn",
        )

    def _on_device_item_toggled(self, item: QListWidgetItem) -> None:
        dev_name = item.data(Qt.ItemDataRole.UserRole)
        if not dev_name:
            return
        disabled = set(self.cfg.disabled_devices)
        if item.checkState() == Qt.CheckState.Checked:
            disabled.discard(dev_name)
        else:
            disabled.add(dev_name)
        self.cfg.disabled_devices = sorted(disabled)
        self.controller.set_disabled_devices(self.cfg.disabled_devices)
        save_config(self.cfg)
        if self._on_status_changed:
            self._on_status_changed()

    def _on_autostart_toggled(self, checked: bool) -> None:
        self.cfg.auto_start = checked
        set_windows_autostart(checked, start_minimized=self.cfg.start_minimized)
        save_config(self.cfg)

    def _on_tray_toggled(self, checked: bool) -> None:
        self.cfg.minimize_to_tray = checked
        save_config(self.cfg)

    def _on_start_min_toggled(self, checked: bool) -> None:
        self.cfg.start_minimized = checked
        if self.cfg.auto_start:
            set_windows_autostart(True, start_minimized=checked)
        save_config(self.cfg)

    def _on_screen_power_toggled(self, checked: bool) -> None:
        self.cfg.follow_screen_power = checked
        save_config(self.cfg)
        if not checked:
            sync_fn = getattr(self.parent(), "ensure_screen_sync_active", None)
            if callable(sync_fn):
                sync_fn()

    def _on_fps_combo_changed(self) -> None:
        fps = self.fps_combo.currentData()
        if fps:
            self.cfg.fps_limit = int(fps)
            save_config(self.cfg)
            if self._on_fps_changed:
                self._on_fps_changed(int(fps))

    def _on_layout_combo_changed(self) -> None:
        lid = self.layout_combo.currentData()
        if lid:
            self.cfg.preview_layout = str(lid)
            save_config(self.cfg)
            if self._on_status_changed:
                self._on_status_changed()

    def _on_check_updates_clicked(self) -> None:
        self.check_update_btn.setEnabled(False)
        self.check_update_btn.setVisible(True)
        self.update_action_btn.setVisible(False)
        self._downloaded_update_path = None
        self.update_status_lbl.setText("Checking GitHub for updates...")
        threading.Thread(
            target=lambda: self._updateChecked.emit(check_for_updates(APP_VERSION)),
            daemon=True,
        ).start()

    def _show_restart_to_update_btn(self, ver: str) -> None:
        self.check_update_btn.setVisible(False)
        self.update_action_btn.setObjectName("UpdateReadyBtn")
        self.update_action_btn.style().unpolish(self.update_action_btn)
        self.update_action_btn.style().polish(self.update_action_btn)
        self.update_action_btn.setText("Restart to update")
        self.update_action_btn.setToolTip(f"Install Aura Studio v{ver} and restart")
        self.update_action_btn.setEnabled(True)
        self.update_action_btn.setVisible(True)
        self.update_status_lbl.setText(f"Update v{ver} ready to install")

    def _on_update_checked(self, res: UpdateCheckResult) -> None:
        self.check_update_btn.setEnabled(True)
        self._pending_update = res
        if res.error:
            self.check_update_btn.setVisible(True)
            self.update_action_btn.setVisible(False)
            self.update_status_lbl.setText(res.error)
            return
        if res.available:
            if self._downloaded_update_path is not None and self._downloaded_update_path.exists():
                self._show_restart_to_update_btn(res.latest_version)
                return
            self.check_update_btn.setVisible(False)
            self.update_status_lbl.setText(f"Update v{res.latest_version} found, downloading...")
            self.update_action_btn.setText("Downloading...")
            self.update_action_btn.setEnabled(False)
            self.update_action_btn.setVisible(True)
            if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
                self._start_update_download()
        else:
            self.check_update_btn.setVisible(True)
            self.update_action_btn.setVisible(False)
            self.update_status_lbl.setText(f"Up to date (v{res.latest_version})")

    def _start_update_download(self) -> None:
        if self._downloading_update or not self._pending_update or not self._pending_update.download_url:
            return
        url = self._pending_update.download_url
        asset_name = self._pending_update.asset_name or "AuraStudio_Setup.exe"
        self._downloading_update = True
        self.update_action_btn.setText("Downloading...")
        self.update_action_btn.setEnabled(False)
        self.check_update_btn.setEnabled(False)
        self.update_status_lbl.setText("Downloading update... 0%")

        def _worker() -> None:
            try:
                dest = download_update(url, asset_name, progress_cb=self._downloadProgress.emit)
                self._downloadFinished.emit(str(dest), "")
            except Exception as exc:
                self._downloadFinished.emit("", str(exc))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_update_action_clicked(self) -> None:
        if self._downloaded_update_path is not None and self._downloaded_update_path.exists():
            launch_update_installer(self._downloaded_update_path)
            p = self.parent()
            force_quit = getattr(p, "force_quit", None)
            if callable(force_quit):
                force_quit()
            exit_cb = getattr(p, "_on_exit_requested", None)
            if callable(exit_cb):
                exit_cb()
            else:
                app = QApplication.instance()
                if app is not None:
                    app.quit()
            return
        self._start_update_download()

    def _on_download_progress(self, pct: int) -> None:
        self.update_status_lbl.setText(f"Downloading update... {pct}%")

    def _on_download_finished(self, path_str: str, err: str) -> None:
        self._downloading_update = False
        if err or not path_str:
            self.update_action_btn.setObjectName("AccentBtn")
            self.update_action_btn.style().unpolish(self.update_action_btn)
            self.update_action_btn.style().polish(self.update_action_btn)
            self.update_action_btn.setText("Retry Download")
            self.update_action_btn.setEnabled(True)
            self.check_update_btn.setEnabled(True)
            self.update_status_lbl.setText(f"Download failed: {err}")
            return
        self._downloaded_update_path = Path(path_str)
        ver = self._pending_update.latest_version if self._pending_update else "new"
        self._show_restart_to_update_btn(ver)
