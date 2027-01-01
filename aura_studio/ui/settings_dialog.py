"""Settings & Devices dialog for Aura Studio."""

import json
import os
import threading
import webbrowser
from dataclasses import asdict
from pathlib import Path
from collections.abc import Callable

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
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
from aura_studio.config import AppConfig, Profile, save_config, set_windows_autostart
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

from .theme import LiquidComboBox, LiquidGlassDialog, show_glass_message

class SettingsDialog(LiquidGlassDialog):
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
        on_config_imported: Callable[[], None] | None = None,
        cached_update: UpdateCheckResult | None = None,
        downloaded_update_path: Path | None = None,
        downloading_update: bool = False,
        download_pct: int = 0,
        prompt_unsupported: bool = False,
        parent=None,
    ) -> None:
        super().__init__(parent, title="Aura Studio - Devices & Settings")
        self.cfg = config
        self.controller = controller
        self._on_status_changed = on_status_changed
        self._on_fps_changed = on_fps_changed
        self._on_config_imported = on_config_imported
        self._pending_update: UpdateCheckResult | None = None
        self._downloaded_update_path: Path | None = (
            downloaded_update_path if (downloaded_update_path and downloaded_update_path.exists()) else None
        )
        self._downloading_update: bool = bool(downloading_update)

        self._updateChecked.connect(self._on_update_checked)
        self._downloadProgress.connect(self._on_download_progress)
        self._downloadFinished.connect(self._on_download_finished)

        self.resize(960, 600)
        self.setMinimumSize(780, 500)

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
        elif cached_update is not None and not cached_update.error:
            self._on_update_checked(cached_update)
        elif os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            self._on_check_updates_clicked()
        if prompt_unsupported and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            QTimer.singleShot(150, self._prompt_unsupported_device_dialog)

    @staticmethod
    def _make_divider() -> QFrame:
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet("background: rgba(255, 255, 255, 18); border: none;")
        return line

    def _build_ui(self) -> None:
        lay = self.body_layout
        lay.setContentsMargins(18, 12, 18, 16)
        lay.setSpacing(14)

        panel = QFrame()
        panel.setObjectName("SubCard")
        panel_lay = QHBoxLayout(panel)
        panel_lay.setContentsMargins(22, 18, 22, 18)
        panel_lay.setSpacing(24)

        panel_lay.addWidget(self._build_devices_tab(), 1)

        v_div = QFrame()
        v_div.setFixedWidth(1)
        v_div.setStyleSheet("background: rgba(255, 255, 255, 18); border: none;")
        panel_lay.addWidget(v_div)

        panel_lay.addWidget(self._build_app_settings_tab(), 1)
        lay.addWidget(panel, 1)

        foot = QHBoxLayout()
        foot.setSpacing(12)
        diag_btn = QPushButton("Copy Diagnostics")
        diag_btn.setObjectName("OrangeGlassBtn")
        diag_btn.setFixedHeight(34)
        diag_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        diag_btn.clicked.connect(self._on_copy_diagnostics)
        foot.addWidget(diag_btn)
        ver_lbl = QLabel(f"Aura Studio v{APP_VERSION}")
        ver_lbl.setStyleSheet("color: #7E8CA8; font-size: 11.5px; font-weight: 600;")
        foot.addWidget(ver_lbl)
        foot.addStretch()
        close_btn = QPushButton("Done")
        close_btn.setObjectName("AccentBtn")
        close_btn.setFixedHeight(34)
        close_btn.setMinimumWidth(104)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.accept)
        foot.addWidget(close_btn)
        lay.addLayout(foot)

        # Ensure consistent pointing-hand hover feedback across all Settings action buttons
        for btn in self.findChildren(QPushButton):
            btn.setCursor(Qt.CursorShape.PointingHandCursor)

    def _build_devices_tab(self) -> QWidget:
        tab = QWidget()
        tab.setStyleSheet("background: transparent;")
        lay = QVBoxLayout(tab)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        # Section 1: Hardware & Output
        top_hdr_row = QHBoxLayout()
        top_hdr = QLabel("HARDWARE & OUTPUT")
        top_hdr.setObjectName("SectionHeader")
        top_hdr_row.addWidget(top_hdr)
        top_hdr_row.addStretch()
        rescan_btn = QPushButton("Re-scan Hardware")
        rescan_btn.setObjectName("CyanGlassBtn")
        rescan_btn.setFixedHeight(28)
        rescan_btn.setStyleSheet("QPushButton#CyanGlassBtn { border-radius: 13px; padding: 0px 12px; font-size: 11px; }")
        rescan_btn.clicked.connect(self._on_rescan)
        top_hdr_row.addWidget(rescan_btn)
        lay.addLayout(top_hdr_row)

        tgt_row = QHBoxLayout()
        tgt_row.setSpacing(10)
        tgt_lbl = QLabel("Output Target:")
        tgt_lbl.setFixedWidth(96)
        self.target_combo = LiquidComboBox()
        self.target_combo.addItem("All Devices (Built-in + External)", "all")
        self.target_combo.addItem("External RGB Keyboards Only", "external")
        self.target_combo.addItem("Built-in Laptop Only", "builtin")
        idx = self.target_combo.findData(self.cfg.device_target)
        if idx >= 0:
            self.target_combo.setCurrentIndex(idx)
        self.target_combo.currentIndexChanged.connect(self._on_target_changed)
        tgt_row.addWidget(tgt_lbl)
        tgt_row.addWidget(self.target_combo, 1)
        lay.addLayout(tgt_row)

        self.builtin_lbl = QLabel("Built-in Backlight: Checking...")
        self.builtin_lbl.setStyleSheet("color:#DCE4F2; font-size:12px;")
        lay.addWidget(self.builtin_lbl)
        self.usb_lbl = QLabel("Connected Keyboards: Scanning...")
        self.usb_lbl.setWordWrap(True)
        self.usb_lbl.setStyleSheet("color:#8E9EBC; font-size:11.5px;")
        lay.addWidget(self.usb_lbl)

        lay.addSpacing(2)
        lay.addWidget(self._make_divider())
        lay.addSpacing(2)

        # Section 2: External Keyboards & Plugins
        hdr_row = QHBoxLayout()
        hdr = QLabel("EXTERNAL KEYBOARDS & PLUGINS")
        hdr.setObjectName("SectionHeader")
        hdr_row.addWidget(hdr)
        hdr_row.addStretch()

        self.download_plugins_btn = QPushButton("Download Plugins")
        self.download_plugins_btn.setObjectName("VioletGlassBtn")
        self.download_plugins_btn.setFixedHeight(26)
        self.download_plugins_btn.setStyleSheet("QPushButton#VioletGlassBtn { border-radius: 12px; padding: 0px 12px; font-size: 11px; }")
        self.download_plugins_btn.clicked.connect(self._on_download_plugins)
        hdr_row.addWidget(self.download_plugins_btn)
        lay.addLayout(hdr_row)

        self.device_list = QListWidget()
        self.device_list.setWordWrap(True)
        self.device_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.device_list.setMinimumHeight(140)
        self.device_list.setStyleSheet(
            "QListWidget { background: rgba(10, 14, 22, 130); border: 1px solid rgba(255, 255, 255, 16); "
            "border-radius: 10px; padding: 6px; color: #DCE4F2; font-size: 12px; }"
        )
        self.device_list.itemChanged.connect(self._on_device_item_toggled)
        lay.addWidget(self.device_list, 1)

        lay.addSpacing(2)
        lay.addWidget(self._make_divider())
        lay.addSpacing(2)

        # Section 3: Backup & Restore
        bak_hdr = QLabel("BACKUP & RESTORE")
        bak_hdr.setObjectName("SectionHeader")
        lay.addWidget(bak_hdr)

        bak_row = QHBoxLayout()
        bak_row.setSpacing(10)
        import_btn = QPushButton("Import Backup")
        import_btn.setFixedHeight(32)
        import_btn.setStyleSheet("QPushButton { border-radius: 15px; padding: 0px 18px; }")
        import_btn.setToolTip("Restore all settings and profiles from a .json backup")
        import_btn.clicked.connect(self._on_import_backup)
        export_btn = QPushButton("Export Backup")
        export_btn.setFixedHeight(32)
        export_btn.setStyleSheet("QPushButton { border-radius: 15px; padding: 0px 18px; }")
        export_btn.setToolTip("Save all settings and profiles to a .json backup")
        export_btn.clicked.connect(self._on_export_backup)
        bak_row.addWidget(import_btn)
        bak_row.addWidget(export_btn)
        bak_row.addStretch()
        lay.addLayout(bak_row)
        return tab

    def _build_app_settings_tab(self) -> QWidget:
        tab = QWidget()
        tab.setStyleSheet("background: transparent;")
        lay = QVBoxLayout(tab)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        # Section 1: Application & Startup
        hdr = QLabel("APPLICATION & STARTUP")
        hdr.setObjectName("SectionHeader")
        lay.addWidget(hdr)

        self.autostart_chk = QCheckBox("Start Aura Studio automatically with Windows")
        self.autostart_chk.setChecked(self.cfg.auto_start)
        self.autostart_chk.toggled.connect(self._on_autostart_toggled)
        lay.addWidget(self.autostart_chk)

        self.tray_chk = QCheckBox("Minimize to System Tray when closing window")
        self.tray_chk.setChecked(self.cfg.minimize_to_tray)
        self.tray_chk.toggled.connect(self._on_tray_toggled)
        lay.addWidget(self.tray_chk)

        self.start_min_chk = QCheckBox("Start minimized to System Tray")
        self.start_min_chk.setChecked(self.cfg.start_minimized)
        self.start_min_chk.toggled.connect(self._on_start_min_toggled)
        lay.addWidget(self.start_min_chk)

        self.screen_power_chk = QCheckBox("Turn off keyboard lights when screen turns off / sleeps")
        self.screen_power_chk.setChecked(self.cfg.follow_screen_power)
        self.screen_power_chk.toggled.connect(self._on_screen_power_toggled)
        lay.addWidget(self.screen_power_chk)

        self.app_switch_chk = QCheckBox("Auto-switch profile for linked apps / games")
        self.app_switch_chk.setChecked(self.cfg.app_auto_switch)
        self.app_switch_chk.toggled.connect(self._on_app_switch_toggled)
        lay.addWidget(self.app_switch_chk)

        lay.addSpacing(4)
        lay.addWidget(self._make_divider())
        lay.addSpacing(4)

        # Section 2: Display & Performance
        disp_hdr = QLabel("DISPLAY & PERFORMANCE")
        disp_hdr.setObjectName("SectionHeader")
        lay.addWidget(disp_hdr)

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
        lay.addLayout(grid)

        lay.addSpacing(4)
        lay.addWidget(self._make_divider())
        lay.addSpacing(4)

        # Section 3: Software Updates
        upd_hdr = QLabel("SOFTWARE UPDATES")
        upd_hdr.setObjectName("SectionHeader")
        lay.addWidget(upd_hdr)

        upd_row = QHBoxLayout()
        upd_row.setSpacing(12)
        self.check_update_btn = QPushButton("Check for Updates")
        self.check_update_btn.setObjectName("BlueGlassBtn")
        self.check_update_btn.setFixedHeight(32)
        self.check_update_btn.setStyleSheet("QPushButton#BlueGlassBtn { border-radius: 15px; padding: 0px 18px; }")
        self.check_update_btn.clicked.connect(self._on_check_updates_clicked)
        self.update_action_btn = QPushButton("Restart to update")
        self.update_action_btn.setObjectName("UpdateReadyBtn")
        self.update_action_btn.setFixedHeight(32)
        self.update_action_btn.setStyleSheet("QPushButton#UpdateReadyBtn { border-radius: 15px; padding: 0px 18px; }")
        self.update_action_btn.setVisible(False)
        self.update_action_btn.clicked.connect(self._on_update_action_clicked)
        self.update_status_lbl = QLabel(f"Current: v{APP_VERSION}")
        self.update_status_lbl.setWordWrap(True)
        self.update_status_lbl.setStyleSheet("color:#949BAA; font-size:12px;")
        upd_row.addWidget(self.check_update_btn)
        upd_row.addWidget(self.update_action_btn)
        upd_row.addWidget(self.update_status_lbl, 1)
        lay.addLayout(upd_row)

        lay.addStretch()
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
                f"{udev.name} ({udev.vid:04X}:{udev.pid:04X}) [{udev.transport}] - Plugin needed (click Download Plugins)"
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

    def _on_app_switch_toggled(self, checked: bool) -> None:
        self.cfg.app_auto_switch = checked
        save_config(self.cfg)

    def _on_export_backup(self) -> None:
        path_str, _ = QFileDialog.getSaveFileName(
            self, "Export All Settings & Profiles", "aura_studio_backup.json", "Aura Studio Backup (*.json)"
        )
        if not path_str:
            return
        try:
            Path(path_str).write_text(json.dumps(asdict(self.cfg), indent=2), encoding="utf-8")
            show_glass_message(
                self,
                "Backup Exported",
                f"Saved all settings and {len(self.cfg.profiles)} profiles to:\n{path_str}",
                tone="success",
            )
        except Exception as exc:
            show_glass_message(
                self, "Export Failed", f"Could not export backup:\n{exc}", tone="danger"
            )

    def _on_import_backup(self) -> None:
        path_str, _ = QFileDialog.getOpenFileName(
            self, "Import All Settings & Profiles", "", "Aura Studio Backup (*.json)"
        )
        if not path_str:
            return
        try:
            raw = json.loads(Path(path_str).read_text(encoding="utf-8"))
            if not isinstance(raw, dict) or not isinstance(raw.get("profiles"), dict) or not raw["profiles"]:
                raise ValueError("Invalid backup file (missing profiles).")

            new_profiles: dict[str, Profile] = {}
            for pname, pdata in raw["profiles"].items():
                if not isinstance(pdata, dict):
                    continue
                prof = Profile(**{k: v for k, v in pdata.items() if k in Profile.__dataclass_fields__})
                prof.name = str(pdata.get("name") or pname)
                prof.brightness = max(0, min(3, int(prof.brightness)))
                prof.speed = max(1, min(100, int(prof.speed)))
                new_profiles[prof.name] = prof

            if not new_profiles:
                raise ValueError("Backup file contained no valid profiles.")

            self.cfg.profiles = new_profiles
            active = str(raw.get("active_profile", ""))
            self.cfg.active_profile = active if active in new_profiles else next(iter(new_profiles))
            self.cfg.minimize_to_tray = bool(raw.get("minimize_to_tray", self.cfg.minimize_to_tray))
            self.cfg.start_minimized = bool(raw.get("start_minimized", self.cfg.start_minimized))
            self.cfg.auto_start = bool(raw.get("auto_start", self.cfg.auto_start))
            self.cfg.follow_screen_power = bool(raw.get("follow_screen_power", self.cfg.follow_screen_power))
            self.cfg.app_auto_switch = bool(raw.get("app_auto_switch", self.cfg.app_auto_switch))
            target = str(raw.get("device_target", self.cfg.device_target))
            if target in ("all", "builtin", "external"):
                self.cfg.device_target = target
            self.cfg.preview_layout = str(raw.get("preview_layout", self.cfg.preview_layout))
            if isinstance(raw.get("disabled_devices"), list):
                self.cfg.disabled_devices = [str(x) for x in raw["disabled_devices"]]
            self.cfg.fps_limit = int(raw.get("fps_limit", self.cfg.fps_limit))

            set_windows_autostart(self.cfg.auto_start, start_minimized=self.cfg.start_minimized)
            save_config(self.cfg)

            # Sync Settings dialog widgets to imported values without triggering redundant saves
            for w in (
                self.autostart_chk, self.tray_chk, self.start_min_chk,
                self.screen_power_chk, self.app_switch_chk,
                self.target_combo, self.fps_combo, self.layout_combo,
            ):
                w.blockSignals(True)
            try:
                self.autostart_chk.setChecked(self.cfg.auto_start)
                self.tray_chk.setChecked(self.cfg.minimize_to_tray)
                self.start_min_chk.setChecked(self.cfg.start_minimized)
                self.screen_power_chk.setChecked(self.cfg.follow_screen_power)
                self.app_switch_chk.setChecked(self.cfg.app_auto_switch)
                t_idx = self.target_combo.findData(self.cfg.device_target)
                if t_idx >= 0:
                    self.target_combo.setCurrentIndex(t_idx)
                f_idx = self.fps_combo.findData(self.cfg.fps_limit)
                if f_idx >= 0:
                    self.fps_combo.setCurrentIndex(f_idx)
                l_idx = self.layout_combo.findData(self.cfg.preview_layout)
                if l_idx >= 0:
                    self.layout_combo.setCurrentIndex(l_idx)
            finally:
                for w in (
                    self.autostart_chk, self.tray_chk, self.start_min_chk,
                    self.screen_power_chk, self.app_switch_chk,
                    self.target_combo, self.fps_combo, self.layout_combo,
                ):
                    w.blockSignals(False)
            self.refresh_devices()
            if self._on_config_imported:
                self._on_config_imported()

            show_glass_message(
                self,
                "Backup Imported",
                f"Restored all settings and {len(new_profiles)} profiles successfully.",
                tone="success",
            )
        except Exception as exc:
            show_glass_message(
                self, "Import Failed", f"Could not import backup:\n{exc}", tone="danger"
            )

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
            self.update_status_lbl.setToolTip(res.error)
            return
        self.update_status_lbl.setToolTip("")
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
