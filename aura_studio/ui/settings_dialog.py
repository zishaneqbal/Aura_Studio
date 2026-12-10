"""Settings & Devices dialog for Aura Studio."""

from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from aura_studio import __version__ as APP_VERSION
from aura_studio.config import AppConfig, save_config, set_windows_autostart
from aura_studio.hardware import RGBController
from aura_studio.hardware.controller import list_usb_hid_keyboards
from aura_studio.hardware.plugin_manager import download_plugin_for_device

from .theme import create_aura_logo_icon, get_aura_qss


class SettingsDialog(QDialog):
    """Modal dialog for Devices, Hardware Plugins, and App Settings."""

    def __init__(
        self,
        config: AppConfig,
        controller: RGBController,
        on_status_changed: Optional[Callable[[], None]] = None,
        on_fps_changed: Optional[Callable[[int], None]] = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.cfg = config
        self.controller = controller
        self._on_status_changed = on_status_changed
        self._on_fps_changed = on_fps_changed

        self.setWindowTitle("Aura Studio - Devices & Settings")
        self.setWindowIcon(create_aura_logo_icon(32))
        self.resize(900, 520)
        self.setMinimumSize(680, 420)
        self.setStyleSheet(get_aura_qss())

        self._build_ui()
        self.refresh_devices()

    def _build_ui(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 14)
        lay.setSpacing(12)

        cols = QHBoxLayout()
        cols.setSpacing(12)
        cols.addWidget(self._build_devices_tab(), 3)
        cols.addWidget(self._build_app_settings_tab(), 2)
        lay.addLayout(cols, 1)

        foot = QHBoxLayout()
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
        self.target_combo = QComboBox()
        self.target_combo.addItem("All Devices (Built-in + External)", "all")
        self.target_combo.addItem("External RGB Keyboards Only", "external")
        self.target_combo.addItem("Built-in Laptop Only", "builtin")
        idx = self.target_combo.findData(self.cfg.device_target)
        if idx >= 0:
            self.target_combo.setCurrentIndex(idx)
        self.target_combo.currentIndexChanged.connect(self._on_target_changed)
        tgt_row.addWidget(self.target_combo, 1)

        rescan_btn = QPushButton("Re-scan Hardware")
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
        self.download_plugins_btn.setStyleSheet(
            "background-color: #00D2FF; color: #071018; border: none; "
            "border-radius: 8px; padding: 5px 12px; font-weight: 700;"
        )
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
        c_lay.setSpacing(12)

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

        fps_row = QHBoxLayout()
        fps_row.addWidget(QLabel("Effect Refresh Rate:"))
        self.fps_combo = QComboBox()
        for fps in (20, 30, 60, 120, 144):
            self.fps_combo.addItem(f"{fps} Hz", fps)
        f_idx = self.fps_combo.findData(self.cfg.fps_limit)
        if f_idx >= 0:
            self.fps_combo.setCurrentIndex(f_idx)
        self.fps_combo.currentIndexChanged.connect(self._on_fps_combo_changed)
        fps_row.addWidget(self.fps_combo)
        fps_row.addStretch()
        c_lay.addLayout(fps_row)

        layout_row = QHBoxLayout()
        layout_row.addWidget(QLabel("Preview Keyboard Layout:"))
        self.layout_combo = QComboBox()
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
        layout_row.addWidget(self.layout_combo)
        layout_row.addStretch()
        c_lay.addLayout(layout_row)

        c_lay.addStretch()
        lay.addWidget(card)
        return tab

    def refresh_devices(self) -> None:
        if self.controller.asus.connected:
            self.builtin_lbl.setText(
                f"Built-in Backlight: Connected ({self.controller.asus.backend_name})"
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
            item.setData(Qt.UserRole, dev.name)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            checked = dev.name not in self.cfg.disabled_devices
            item.setCheckState(Qt.Checked if checked else Qt.Unchecked)
            self.device_list.addItem(item)

        unsupported = self.controller.get_unsupported_keyboards()
        for udev in unsupported:
            item = QListWidgetItem(
                f"{udev.name} ({udev.vid:04X}:{udev.pid:04X}) [{udev.transport}] - Plugin needed (click Download Needed Plugins)"
            )
            item.setFlags(Qt.NoItemFlags)
            self.device_list.addItem(item)

        self.download_plugins_btn.setVisible(bool(unsupported))

        if self.device_list.count() == 0:
            item = QListWidgetItem(
                "No external RGB keyboards detected yet. Plug in or pair a keyboard and click Re-scan Hardware."
            )
            item.setFlags(Qt.NoItemFlags)
            self.device_list.addItem(item)

        self.device_list.blockSignals(False)

        if self._on_status_changed:
            self._on_status_changed()

    def _on_download_plugins(self) -> None:
        unsupported = self.controller.get_unsupported_keyboards()
        if not unsupported:
            return
        msgs = []
        for udev in unsupported:
            ok, msg = download_plugin_for_device(udev.vid, udev.pid, udev.name)
            msgs.append(msg)
        self.controller.scan_direct_hid()
        self.refresh_devices()
        QMessageBox.information(self, "Aura Studio Plugins", "\n".join(msgs))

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

    def _on_device_item_toggled(self, item: QListWidgetItem) -> None:
        dev_name = item.data(Qt.UserRole)
        if not dev_name:
            return
        disabled = set(self.cfg.disabled_devices)
        if item.checkState() == Qt.Checked:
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
        if not checked and self.parent() is not None and hasattr(self.parent(), "ensure_screen_sync_active"):
            self.parent().ensure_screen_sync_active()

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
