"""Modern Liquid Glass main dashboard window for Aura Studio."""

import ctypes
import ctypes.wintypes as wintypes
import math
import os
import struct
import sys
import threading
import time
from pathlib import Path
from collections.abc import Callable

import psutil

from PySide6.QtCore import QEvent, QObject, QPointF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap, QRadialGradient
from PySide6.QtWidgets import (
    QApplication,
    QColorDialog,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from aura_studio import __version__ as APP_VERSION
from aura_studio.config import (
    BRIGHTNESS_LABELS,
    DEFAULT_MODES,
    MODE_STYLE_OPTIONS,
    MUSIC_PALETTES,
    RELEASE_NOTES,
    AppConfig,
    Profile,
    save_config,
)
from aura_studio.effects import EffectEngine
from aura_studio.hardware import RGBController
from aura_studio.hardware.asus_acpi import is_admin, relaunch_as_admin
from aura_studio.hardware.controller import list_usb_hid_keyboards
from aura_studio.hardware.layout_detector import DetectedKeyboardLayout, detect_keyboard_layout
from aura_studio.updater import UpdateCheckResult, check_for_updates

from .keyboard_widget import KeyboardWidget
from .settings_dialog import SettingsDialog
from .theme import (
    LiquidComboBox,
    LiquidGlassDialog,
    OpticalSlider,
    SlidingModePill,
    apply_expo_reveal,
    build_glass_message_dialog,
    create_aura_logo_icon,
    create_aura_logo_pixmap,
    create_gear_icon,
    fade_in_widget,
    get_aura_qss,
    prompt_glass_text,
    show_glass_message,
    slide_transition_widget,
)

QUICK_PRESETS = [
    ("Cyan", [0, 212, 255]),
    ("Violet", [124, 92, 255]),
    ("Magenta", [255, 45, 146]),
    ("Crimson", [255, 59, 48]),
    ("Emerald", [0, 230, 118]),
    ("Amber", [255, 184, 0]),
    ("White", [245, 248, 255]),
]

PRIMARY_COLOR_MODES = {"Static", "Breathing", "Strobe", "Keystroke Reactive", "System Health"}
SECONDARY_COLOR_MODES = {"Keystroke Reactive", "System Health"}
SPEED_MODES = {"Breathing", "Color Cycle", "Strobe", "Rainbow Wave"}
DYNAMIC_SENSOR_MODES = {
    "Music Rhythm",
    "Wallpaper Sync",
    "Screen Ambilight",
    "System Health",
    "Keystroke Reactive",
}

MODE_COLOR_LABELS = {
    "Static": ("Static Color", "Secondary"),
    "Breathing": ("Breathing Color", "Secondary"),
    "Strobe": ("Strobe Color", "Secondary"),
    "Keystroke Reactive": ("Base Color", "Flash Color"),
    "System Health": ("Cool / Low", "Hot / High"),
}

def _color_dot_icon(rgb: list[int], size: int = 10) -> QIcon:
    pm = QPixmap(size, size)
    pm.fill(QColor(0, 0, 0, 0))
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(rgb[0], rgb[1], rgb[2]))
    p.drawEllipse(1, 1, size - 2, size - 2)
    p.end()
    return QIcon(pm)

class LiquidBackdrop(QWidget):
    """Lightweight animated liquid aurora backdrop using a low-res offscreen buffer."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._accent: tuple[int, int, int] = (0, 212, 255)
        self._brightness: float = 1.0
        self._t0 = time.monotonic()
        self._last_render = 0.0
        self._cache: QPixmap | None = None

    def set_accent(self, rgb: tuple[int, int, int], brightness: float = 1.0) -> bool:
        b = max(0.0, min(1.0, float(brightness)))
        changed = (rgb != self._accent) or (abs(b - self._brightness) >= 0.005)
        if changed:
            self._accent = rgb
            self._brightness = b
        return changed

    def _render_lowres(self) -> QPixmap:
        bw, bh = 96, 60
        if self._cache is None or self._cache.width() != bw or self._cache.height() != bh:
            self._cache = QPixmap(bw, bh)
        pm = self._cache
        pm.fill(QColor(8, 10, 18))
        if self._brightness <= 0.005:
            return pm
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = time.monotonic() - self._t0

        ar, ag, ab = self._accent
        b = self._brightness
        blobs = [
            (
                bw * (0.22 + 0.12 * math.sin(t * 0.35)),
                bh * (0.25 + 0.14 * math.cos(t * 0.28)),
                bw * 0.50,
                QColor(ar, ag, ab, int(52 * b)),
            ),
            (
                bw * (0.78 + 0.10 * math.cos(t * 0.31)),
                bh * (0.30 + 0.15 * math.sin(t * 0.24)),
                bw * 0.46,
                QColor(59, 130, 246, int(44 * b)),
            ),
            (
                bw * (0.52 + 0.16 * math.sin(t * 0.22 + 1.5)),
                bh * (0.82 + 0.10 * math.cos(t * 0.27)),
                bw * 0.46,
                QColor(37, 99, 235, int(38 * b)),
            ),
        ]

        for cx, cy, rad, col in blobs:
            grad = QRadialGradient(QPointF(cx, cy), rad)
            grad.setColorAt(0.0, col)
            grad.setColorAt(1.0, QColor(col.red(), col.green(), col.blue(), 0))
            p.setBrush(grad)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QPointF(cx, cy), rad, rad)
        p.end()
        return pm

    def paintEvent(self, event) -> None:
        now = time.monotonic()
        if self._cache is None or (now - self._last_render) >= 0.055:
            self._cache = self._render_lowres()
            self._last_render = now

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawPixmap(self.rect(), self._cache)


class MainWindow(QMainWindow):
    """Primary UI for Aura Studio - Universal RGB & Lighting Controller."""

    hardwareChanged = Signal()
    updateCheckFinished = Signal(object)
    updateDownloadProgress = Signal(int)
    updateDownloadFinished = Signal(str, str)
    _appsDiscovered = Signal(list)

    def __init__(
        self,
        config: AppConfig,
        controller: RGBController,
        engine: EffectEngine,
        on_profiles_changed: Callable[[list[str]], None] | None = None,
        on_exit_requested: Callable[[], None] | None = None,
    ) -> None:
        super().__init__()
        try:
            QApplication.setEffectEnabled(Qt.UIEffect.UI_AnimateCombo, False)
        except Exception:
            pass
        self.cfg = config
        self.controller = controller
        self.engine = engine
        self._on_profiles_changed = on_profiles_changed
        self._on_exit_requested = on_exit_requested
        self._force_quit = False

        self.setWindowTitle("Aura Studio - Universal RGB Controller")
        self.setWindowIcon(create_aura_logo_icon(40))
        self.resize(1080, 700)
        self.setMinimumSize(780, 560)
        self.setStyleSheet(get_aura_qss())
        self._win32_icon_applied = False

        self._mode_buttons: dict[str, QPushButton] = {}
        self._audio_bars: list[QProgressBar] = []
        self._palette_swatches: list[QLabel] = []
        self._discovering_hw = False
        self._last_usb_kbs: list[str] = []
        self._last_direct_count: int = -1
        self._last_backdrop_tick: float = 0.0
        self._last_power_check: float = 0.0
        self._on_battery: bool = False
        self._screen_on: bool = True
        self._power_notify_handle = None
        self._has_missing_plugin: bool = False
        self._detected_layout: DetectedKeyboardLayout | None = None
        self._last_ui_brightness_ts: float = 0.0
        self._last_hid_bright_event_ts: float = 0.0
        self._hid_preparsed_cache: dict[int, bytes] = {}
        self._last_device_snapshot: tuple = ()
        self._hw_poll_cycle: int = 0
        self._force_hw_rescan: bool = False
        self._available_update: UpdateCheckResult | None = None
        self._downloaded_update_path: Path | None = None
        self._downloading_update: bool = False
        self._update_download_pct: int = 0
        self._last_swatch_palette: tuple = ()
        self._last_stats_text: str = ""
        self._last_hw_zone_bright: tuple | None = None
        self._last_hw_per_key_map: dict[str, tuple[int, int, int]] | None = None
        self._last_lock_poll: float = 0.0
        self._last_panel_mode: str = ""
        self._audio_bar_levels: list[float] = []
        self._last_rendered_zone: tuple[int, int, int] | None = None
        self._last_rendered_per_key: dict[str, tuple[int, int, int]] = {}
        self._last_rendered_brightness: float = 1.0
        self._crossfade_from_zone: tuple[int, int, int] | None = None
        self._crossfade_from_per_key: dict[str, tuple[int, int, int]] = {}
        self._crossfade_from_brightness: float = 1.0
        self._crossfade_start: float = 0.0
        self._crossfade_duration: float = 0.32
        self._crossfade_active: bool = False
        self._static_settled: bool = False
        self._linked_rules_dirty: bool = True
        self._linked_rules_cache: tuple[dict[str, str], list[tuple[str, str]]] = ({}, [])
        self._last_fg_pid: int = 0
        self._last_fg_exe: str = ""
        self._save_dirty: bool = False
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(250)
        self._save_timer.timeout.connect(self._flush_pending_save)
        self._last_nonzero_brightness: int = max(1, int(self.active_profile.brightness))
        self._installed_apps_cache: list[tuple[str, str]] | None = None
        self._installed_apps_cache_ts: float = 0.0
        self._discovering_apps: bool = False
        self._pre_auto_profile: str | None = None
        self._auto_switched_to: str | None = None
        self._on_tray_state_changed: Callable[[], None] | None = None

        self.controller.set_device_target(self.cfg.device_target)
        self.controller.set_disabled_devices(self.cfg.disabled_devices)

        self._build_ui()
        self._rebuild_profile_combo()
        self._sync_detected_keyboard_layout()
        self._load_profile_into_ui(self.active_profile)

        self.hardwareChanged.connect(self._refresh_status_label)
        self.updateCheckFinished.connect(self._on_periodic_update_result)
        self.updateDownloadProgress.connect(self._on_bg_download_progress)
        self.updateDownloadFinished.connect(self._on_bg_download_finished)
        self._appsDiscovered.connect(self._on_apps_cache_updated)
        self._trigger_hardware_discovery()

        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._on_tick)
        self._sync_timer_interval()
        self._timer.start()

        self._disable_windows_power_throttling()
        self._register_display_power_notification()
        self._register_hid_consumer_raw_input()

        # Auto-detect external keyboards when plugged in or removed (WM_DEVICECHANGE handles instant events)
        self._discovery_timer = QTimer(self)
        self._discovery_timer.timeout.connect(self._trigger_hardware_discovery)
        self._discovery_timer.start(15000)

        # Sync UI brightness slider when hardware brightness buttons (Fn+F2/F3) are pressed
        self._hw_brightness_timer = QTimer(self)
        self._hw_brightness_timer.timeout.connect(self._poll_hardware_brightness)
        self._hw_brightness_timer.start(500)

        # Periodic GitHub update check (5s after startup + every 4 hours)
        self._update_check_timer = QTimer(self)
        self._update_check_timer.timeout.connect(self._trigger_update_check)
        self._update_check_timer.start(4 * 60 * 60 * 1000)
        QTimer.singleShot(5000, self._trigger_update_check)

        # Lightweight foreground app/game watcher for linked profiles (no-op unless enabled)
        self._app_switch_timer = QTimer(self)
        self._app_switch_timer.timeout.connect(self._poll_foreground_app_profile)
        self._app_switch_timer.start(1500)

        QTimer.singleShot(450, self._check_release_notes_popup)
        QTimer.singleShot(700, self._check_first_run_tip)
        apply_expo_reveal(self, duration_ms=280)

    @property
    def active_profile(self) -> Profile:
        return self.cfg.profiles[self.cfg.active_profile]

    def _build_ui(self) -> None:
        self._backdrop = LiquidBackdrop()
        self.setCentralWidget(self._backdrop)
        main_layout = QVBoxLayout(self._backdrop)
        main_layout.setContentsMargins(20, 16, 20, 16)
        main_layout.setSpacing(16)

        # --- Top Header Bar ---
        header = QHBoxLayout()
        header.setSpacing(10)

        logo_lbl = QLabel()
        logo_lbl.setPixmap(create_aura_logo_pixmap(38))
        header.addWidget(logo_lbl)

        title_box = QVBoxLayout()
        title_box.setSpacing(1)
        title_lbl = QLabel("AURA STUDIO")
        title_lbl.setObjectName("Title")
        sub_lbl = QLabel(f"v{APP_VERSION}  •  Universal RGB Studio  •  Laptops & External Keyboards")
        sub_lbl.setObjectName("Subtitle")
        sub_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        sub_lbl.setMinimumWidth(80)
        title_box.addWidget(title_lbl)
        title_box.addWidget(sub_lbl)
        header.addLayout(title_box)
        header.addStretch()

        self.status_lbl = QLabel()
        self.status_lbl.setStyleSheet(
            "font-family: 'Cascadia Mono', 'Consolas', monospace; "
            "background: transparent; "
            "border: 1px solid rgba(255, 255, 255, 22); "
            "border-radius: 16px; padding: 6px 14px; color: #C6CBD6; font-weight: 600; font-size: 11px;"
        )
        header.addWidget(self.status_lbl)

        self.admin_btn = QPushButton("Run as Admin")
        self.admin_btn.setObjectName("AccentBtn")
        self.admin_btn.clicked.connect(self._on_relaunch_admin)
        is_asus_hw = "asus" in self.controller.asus.manufacturer.lower()
        needs_admin = (is_asus_hw and not self.controller.asus.connected) or self.controller.asus.needs_admin
        self.admin_btn.setVisible(needs_admin and not is_admin())
        header.addWidget(self.admin_btn)

        self.settings_btn = QPushButton()
        self.settings_btn.setObjectName("IconBtn")
        self.settings_btn.setIcon(create_gear_icon(32))
        self.settings_btn.setIconSize(QSize(18, 18))
        self.settings_btn.setFixedSize(36, 36)
        self.settings_btn.setToolTip("Devices, External Keyboards & Settings")
        self.settings_btn.clicked.connect(self._on_open_settings)
        self._update_dot = QLabel(self.settings_btn)
        self._update_dot.setFixedSize(9, 9)
        self._update_dot.move(25, 2)
        self._update_dot.setStyleSheet(
            "background-color: #10B981; border: 1.5px solid #080A12; border-radius: 4px;"
        )
        self._update_dot.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._update_dot.hide()
        header.addWidget(self.settings_btn)

        main_layout.addLayout(header)

        # --- Body: Left Menu Bar (Profiles + Lighting Modes) + Right Workspace ---
        body = QHBoxLayout()
        body.setSpacing(16)

        sidebar = QFrame()
        sidebar.setObjectName("SidebarCard")
        sidebar.setMinimumWidth(190)
        sidebar.setMaximumWidth(245)
        side_lay = QVBoxLayout(sidebar)
        side_lay.setContentsMargins(16, 14, 16, 14)
        side_lay.setSpacing(8)

        # Profiles section in left menu (dropdown menu with color dots)
        prof_hdr = QLabel("PROFILES")
        prof_hdr.setObjectName("SectionHeader")
        side_lay.addWidget(prof_hdr)

        self.profile_combo = LiquidComboBox()
        self.profile_combo.currentTextChanged.connect(self._on_profile_changed)
        side_lay.addWidget(self.profile_combo)

        prof_grid = QGridLayout()
        prof_grid.setContentsMargins(0, 0, 0, 0)
        prof_grid.setHorizontalSpacing(6)
        prof_grid.setVerticalSpacing(6)
        self.del_profile_btn: QPushButton | None = None
        self.app_link_btn: QPushButton | None = None
        for idx, (txt, tip, slot, obj) in enumerate([
            ("+", "New profile", self._on_add_profile, None),
            ("Rename", "Rename profile", self._on_rename_profile, None),
            ("Delete", "Delete profile", self._on_delete_profile, "DangerBtn"),
            ("Apps", "Link installed app/game for auto-switch", self._on_link_profile_app, None),
        ]):
            b = QPushButton(txt)
            b.setToolTip(tip)
            b.setFixedHeight(28)
            b.setStyleSheet("padding: 0px 8px; font-size: 11px; border-radius: 14px;")
            if obj:
                b.setObjectName(obj)
            b.clicked.connect(slot)
            if txt == "Delete":
                self.del_profile_btn = b
            elif txt == "Apps":
                self.app_link_btn = b
            prof_grid.addWidget(b, idx // 2, idx % 2)
        side_lay.addLayout(prof_grid)

        side_lay.addSpacing(8)

        # Lighting Modes section in left menu (scrollable so pills never squish or overlap)
        mode_hdr = QLabel("LIGHTING MODES")
        mode_hdr.setObjectName("SectionHeader")
        side_lay.addWidget(mode_hdr)

        mode_scroll = QScrollArea()
        mode_scroll.setObjectName("ModeScroll")
        mode_scroll.setWidgetResizable(True)
        mode_scroll.setFrameShape(QFrame.Shape.NoFrame)
        mode_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        vp = mode_scroll.viewport()
        if vp is not None:
            vp.setAutoFillBackground(False)
        mode_container = QWidget()
        mode_container.setObjectName("ModeContainer")
        self._mode_container = mode_container
        self._mode_pill = SlidingModePill(mode_container)
        mode_lay = QVBoxLayout(mode_container)
        mode_lay.setContentsMargins(0, 0, 2, 0)
        mode_lay.setSpacing(6)

        for mode in DEFAULT_MODES:
            btn = QPushButton(mode)
            btn.setObjectName("ModeBtn")
            btn.setCheckable(True)
            btn.setFixedHeight(34)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda checked=False, m=mode: self._on_mode_selected(m))
            self._mode_buttons[mode] = btn
            mode_lay.addWidget(btn)

        mode_lay.addStretch()
        mode_container.installEventFilter(self)
        mode_scroll.setWidget(mode_container)
        side_lay.addWidget(mode_scroll, 1)
        body.addWidget(sidebar)

        # --- Right Workspace ---
        right_col = QVBoxLayout()
        right_col.setSpacing(16)

        # Live Keyboard Preview Card
        kb_card = QFrame()
        kb_card.setObjectName("GlassCard")
        kb_lay = QVBoxLayout(kb_card)
        kb_lay.setContentsMargins(18, 14, 18, 14)
        kb_lay.setSpacing(10)

        kb_top = QHBoxLayout()
        self.kb_hint_lbl = QLabel("LIVE KEYBOARD PREVIEW")
        self.kb_hint_lbl.setObjectName("SectionHeader")
        kb_top.addWidget(self.kb_hint_lbl)
        kb_top.addStretch()

        self.clear_perkey_btn = QPushButton("Clear Per-Key")
        self.clear_perkey_btn.clicked.connect(self._on_clear_perkey)
        kb_top.addWidget(self.clear_perkey_btn)
        kb_lay.addLayout(kb_top)

        self.keyboard_widget = KeyboardWidget()
        self.keyboard_widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.keyboard_widget.keyClicked.connect(self._on_key_painted)
        kb_lay.addWidget(self.keyboard_widget, 1)
        right_col.addWidget(kb_card, 3)

        # Single Unified Controls Card below Live Keyboard Preview
        self.controls_card = QFrame()
        self.controls_card.setObjectName("GlassCard")
        ctrl_card_lay = QHBoxLayout(self.controls_card)
        ctrl_card_lay.setContentsMargins(18, 14, 18, 14)
        ctrl_card_lay.setSpacing(16)

        # Left side of unified box: Brightness, Speed, Colors (equal 50% width)
        self.basic_panel = QWidget()
        self.basic_panel.setStyleSheet("background: transparent;")
        self.basic_panel.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        basic_col = QVBoxLayout(self.basic_panel)
        basic_col.setContentsMargins(0, 0, 0, 0)
        basic_col.setSpacing(11)

        c_hdr = QLabel("LIGHTING CONTROLS")
        c_hdr.setObjectName("SectionHeader")
        basic_col.addWidget(c_hdr)

        # Brightness (Fixed 4-step: Off, Low, Mid, Full)
        b_row = QHBoxLayout()
        b_row.setContentsMargins(0, 0, 0, 0)
        b_row.setSpacing(10)
        b_lbl = QLabel("Brightness")
        b_lbl.setFixedWidth(92)
        self.brightness_slider = OpticalSlider(Qt.Orientation.Horizontal)
        self.brightness_slider.setRange(0, 3)
        self.brightness_slider.valueChanged.connect(self._on_brightness_changed)
        self.brightness_val_lbl = QLabel("Full")
        self.brightness_val_lbl.setObjectName("ValueBadge")
        self.brightness_val_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.brightness_val_lbl.setFixedWidth(56)
        b_row.addWidget(b_lbl)
        b_row.addWidget(self.brightness_slider, 1)
        b_row.addWidget(self.brightness_val_lbl)
        basic_col.addLayout(b_row)

        # Effect Speed (Breathing, Color Cycle, Strobe, Rainbow Wave)
        self.speed_container = QWidget()
        self.speed_container.setStyleSheet("background: transparent;")
        s_row = QHBoxLayout(self.speed_container)
        s_row.setContentsMargins(0, 0, 0, 0)
        s_row.setSpacing(10)
        s_lbl = QLabel("Effect Speed")
        s_lbl.setFixedWidth(92)
        self.speed_slider = OpticalSlider(Qt.Orientation.Horizontal)
        self.speed_slider.setRange(1, 100)
        self.speed_slider.valueChanged.connect(self._on_speed_changed)
        self.speed_val_lbl = QLabel("60%")
        self.speed_val_lbl.setObjectName("ValueBadge")
        self.speed_val_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.speed_val_lbl.setFixedWidth(56)
        s_row.addWidget(s_lbl)
        s_row.addWidget(self.speed_slider, 1)
        s_row.addWidget(self.speed_val_lbl)
        basic_col.addWidget(self.speed_container)

        # Color Selection + Presets
        self.color_container = QWidget()
        self.color_container.setStyleSheet("background: transparent;")
        col_lay = QVBoxLayout(self.color_container)
        col_lay.setContentsMargins(0, 2, 0, 0)
        col_lay.setSpacing(10)

        color_btns = QHBoxLayout()
        self.primary_btn = QPushButton("Color")
        self.primary_btn.clicked.connect(lambda: self._pick_color(is_primary=True))
        self.secondary_btn = QPushButton("Secondary")
        self.secondary_btn.clicked.connect(lambda: self._pick_color(is_primary=False))
        color_btns.addWidget(self.primary_btn)
        color_btns.addWidget(self.secondary_btn)
        col_lay.addLayout(color_btns)

        preset_row = QHBoxLayout()
        preset_row.setSpacing(7)
        p_txt = QLabel("Presets:")
        p_txt.setStyleSheet("color:#93A2BE; font-size:12px;")
        preset_row.addWidget(p_txt)
        for pname, prgb in QUICK_PRESETS:
            dot = QPushButton()
            dot.setFixedSize(22, 22)
            dot.setCursor(Qt.CursorShape.PointingHandCursor)
            dot.setToolTip(f"Set Primary to {pname}")
            dot.setStyleSheet(
                f"QPushButton {{ background-color: rgb({prgb[0]},{prgb[1]},{prgb[2]}); "
                "border-radius: 11px; border: 2px solid rgba(255,255,255,50); padding: 0px; }"
            )
            dot.clicked.connect(lambda checked=False, col=prgb: self._apply_preset_color(col))
            preset_row.addWidget(dot)
        preset_row.addStretch()
        col_lay.addLayout(preset_row)

        basic_col.addWidget(self.color_container)
        basic_col.addStretch()
        ctrl_card_lay.addWidget(self.basic_panel, 1)

        # Subtle vertical divider centered between both equal columns
        self.ctrl_divider = QFrame()
        self.ctrl_divider.setFrameShape(QFrame.Shape.VLine)
        self.ctrl_divider.setStyleSheet("background-color: rgba(255, 255, 255, 22); max-width: 1px; border: none;")
        ctrl_card_lay.addWidget(self.ctrl_divider)

        # Right side of unified box: Dynamic Sensor & Mode Options (equal 50% width)
        self.dyn_panel = QWidget()
        self.dyn_panel.setStyleSheet("background: transparent;")
        self.dyn_panel.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        dyn_lay = QVBoxLayout(self.dyn_panel)
        dyn_lay.setContentsMargins(0, 0, 0, 0)
        dyn_lay.setSpacing(10)

        self.dyn_hdr = QLabel("MODE OPTIONS")
        self.dyn_hdr.setObjectName("SectionHeader")
        dyn_lay.addWidget(self.dyn_hdr)

        # Universal Mode Type / Sub-Style selector (shown for all modes with sub-styles)
        self.mode_style_panel = QWidget()
        self.mode_style_panel.setStyleSheet("background: transparent;")
        ms_lay = QHBoxLayout(self.mode_style_panel)
        ms_lay.setContentsMargins(0, 0, 0, 0)
        ms_lay.addWidget(QLabel("Mode Type:"))
        self.mode_style_combo = LiquidComboBox()
        self.mode_style_combo.currentTextChanged.connect(self._on_mode_style_changed)
        ms_lay.addWidget(self.mode_style_combo, 1)
        dyn_lay.addWidget(self.mode_style_panel)

        # Music Rhythm sub-panel
        self.music_panel = QWidget()
        self.music_panel.setStyleSheet("background: transparent;")
        m_lay = QVBoxLayout(self.music_panel)
        m_lay.setContentsMargins(0, 0, 0, 0)
        m_lay.setSpacing(8)

        music_row = QHBoxLayout()
        music_row.addWidget(QLabel("Music Style:"))
        self.music_style_combo = LiquidComboBox()
        self.music_style_combo.addItems(["Spectrum", "Bass Pulse", "Beat Flash"])
        self.music_style_combo.currentTextChanged.connect(self._on_music_style_changed)
        music_row.addWidget(self.music_style_combo, 1)
        m_lay.addLayout(music_row)

        pal_combo_row = QHBoxLayout()
        pal_combo_row.addWidget(QLabel("Color Palette:"))
        self.music_palette_combo = LiquidComboBox()
        self.music_palette_combo.addItems(list(MUSIC_PALETTES.keys()))
        self.music_palette_combo.currentTextChanged.connect(self._on_music_palette_changed)
        pal_combo_row.addWidget(self.music_palette_combo, 1)
        m_lay.addLayout(pal_combo_row)

        sens_row = QHBoxLayout()
        sens_row.addWidget(QLabel("Audio Gain:"))
        self.sens_slider = OpticalSlider(Qt.Orientation.Horizontal)
        self.sens_slider.setRange(30, 300)
        self.sens_slider.valueChanged.connect(self._on_sens_changed)
        sens_row.addWidget(self.sens_slider, 1)
        m_lay.addLayout(sens_row)

        bars_row = QHBoxLayout()
        bars_row.setSpacing(4)
        for _ in range(8):
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setTextVisible(False)
            bar.setFixedHeight(9)
            bar.setStyleSheet(
                "QProgressBar { background:rgba(16,19,29,215); border:1px solid rgba(255,255,255,28); border-radius:4px; } "
                "QProgressBar::chunk { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #2563EB, stop:1 #60A5FA); border-radius:4px; }"
            )
            self._audio_bars.append(bar)
            bars_row.addWidget(bar)
        m_lay.addLayout(bars_row)
        dyn_lay.addWidget(self.music_panel)

        # System Health sub-panel
        self.health_panel = QWidget()
        self.health_panel.setStyleSheet("background: transparent;")
        h_lay = QVBoxLayout(self.health_panel)
        h_lay.setContentsMargins(0, 0, 0, 0)
        h_lay.setSpacing(8)

        health_row = QHBoxLayout()
        health_row.addWidget(QLabel("Health Metric:"))
        self.health_combo = LiquidComboBox()
        self.health_combo.addItems(["GPU Temp", "CPU Load", "Battery"])
        self.health_combo.currentTextChanged.connect(self._on_health_changed)
        health_row.addWidget(self.health_combo, 1)
        h_lay.addLayout(health_row)

        self.stats_lbl = QLabel("CPU: --%  |  GPU: --°C  |  Power: --%")
        self.stats_lbl.setStyleSheet("color:#9EB0CC; font-size:12px;")
        h_lay.addWidget(self.stats_lbl)
        dyn_lay.addWidget(self.health_panel)

        # Wallpaper Sync sub-panel
        self.wallpaper_panel = QWidget()
        self.wallpaper_panel.setStyleSheet("background: transparent;")
        w_lay = QVBoxLayout(self.wallpaper_panel)
        w_lay.setContentsMargins(0, 0, 0, 0)
        w_lay.setSpacing(8)

        pal_row = QHBoxLayout()
        pal_row.addWidget(QLabel("Extracted Wallpaper Palette:"))
        for _ in range(4):
            sw = QLabel()
            sw.setFixedSize(28, 18)
            sw.setStyleSheet(
                "background:rgba(16,19,29,191); border-radius:5px; "
                "border:1px solid rgba(255,255,255,34); border-top:1px solid rgba(255,255,255,85);"
            )
            self._palette_swatches.append(sw)
            pal_row.addWidget(sw)
        pal_row.addStretch()
        w_lay.addLayout(pal_row)
        dyn_lay.addWidget(self.wallpaper_panel)

        # Screen Ambilight sub-panel
        self.ambilight_panel = QWidget()
        self.ambilight_panel.setStyleSheet("background: transparent;")
        a_lay = QHBoxLayout(self.ambilight_panel)
        a_lay.setContentsMargins(0, 0, 0, 0)
        a_lay.addWidget(QLabel("Ambilight Smoothing:"))
        self.ambilight_slider = OpticalSlider(Qt.Orientation.Horizontal)
        self.ambilight_slider.setRange(5, 95)
        self.ambilight_slider.valueChanged.connect(self._on_ambilight_changed)
        a_lay.addWidget(self.ambilight_slider, 1)
        dyn_lay.addWidget(self.ambilight_panel)

        # Keystroke Reactive sub-panel
        self.reactive_panel = QWidget()
        self.reactive_panel.setStyleSheet("background: transparent;")
        r_lay = QHBoxLayout(self.reactive_panel)
        r_lay.setContentsMargins(0, 0, 0, 0)
        r_lay.addWidget(QLabel("Key Fade Decay:"))
        self.reactive_slider = OpticalSlider(Qt.Orientation.Horizontal)
        self.reactive_slider.setRange(100, 1000)
        self.reactive_slider.valueChanged.connect(self._on_reactive_changed)
        self.reactive_val_lbl = QLabel("350ms")
        self.reactive_val_lbl.setObjectName("ValueBadge")
        r_lay.addWidget(self.reactive_slider, 1)
        r_lay.addWidget(self.reactive_val_lbl)
        dyn_lay.addWidget(self.reactive_panel)

        dyn_lay.addStretch()
        ctrl_card_lay.addWidget(self.dyn_panel, 1)

        right_col.addWidget(self.controls_card, 2)
        body.addLayout(right_col, 1)
        main_layout.addLayout(body, 1)

        # Prevent buttons from retaining focus so Spacebar never re-triggers clicked buttons
        for btn in self.findChildren(QPushButton):
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)

    # --- Profile & Mode Visibility ---

    def _rebuild_profile_combo(self) -> None:
        self.profile_combo.blockSignals(True)
        self.profile_combo.clear()
        for pname, prof in self.cfg.profiles.items():
            self.profile_combo.addItem(_color_dot_icon(prof.color), pname)
        self.profile_combo.setCurrentText(self.cfg.active_profile)
        self.profile_combo.blockSignals(False)

        if self.del_profile_btn is not None:
            can_del = len(self.cfg.profiles) > 1
            self.del_profile_btn.setEnabled(can_del)
            self.del_profile_btn.setToolTip(
                "Delete profile" if can_del else "At least one profile is required"
            )

        if self._on_profiles_changed:
            self._on_profiles_changed(list(self.cfg.profiles.keys()))

    def _update_mode_control_visibility(self, mode: str) -> None:
        self.speed_container.setVisible(mode in SPEED_MODES)
        self.color_container.setVisible(mode in PRIMARY_COLOR_MODES)
        sub_style = self.active_profile.get_mode_style(mode)
        uses_dual = sub_style in (
            "Dual Split (L/R)", "Gradient Sweep", "Dual Alternate",
            "Dual Strobe", "Police Split", "Sparkle",
        )
        self.secondary_btn.setVisible((mode in SECONDARY_COLOR_MODES) or uses_dual)

        has_styles = mode in MODE_STYLE_OPTIONS and mode not in ("Music Rhythm", "System Health")
        is_dyn = (mode in DYNAMIC_SENSOR_MODES) or has_styles
        self.ctrl_divider.setVisible(is_dyn)
        self.dyn_panel.setVisible(is_dyn)
        if is_dyn:
            self.dyn_hdr.setText(f"{mode.upper()} OPTIONS")
            self.mode_style_panel.setVisible(has_styles)
            if has_styles:
                self.mode_style_combo.blockSignals(True)
                self.mode_style_combo.clear()
                self.mode_style_combo.addItems(list(MODE_STYLE_OPTIONS[mode]))
                self.mode_style_combo.setCurrentText(sub_style)
                self.mode_style_combo.blockSignals(False)
            self.music_panel.setVisible(mode == "Music Rhythm")
            self.health_panel.setVisible(mode == "System Health")
            self.wallpaper_panel.setVisible(mode == "Wallpaper Sync")
            self.ambilight_panel.setVisible(mode == "Screen Ambilight")
            self.reactive_panel.setVisible(mode == "Keystroke Reactive")
            if self._last_panel_mode and self._last_panel_mode != mode and self.isVisible():
                active_sub = None
                if mode == "Music Rhythm":
                    active_sub = self.music_panel
                elif mode == "System Health":
                    active_sub = self.health_panel
                elif mode == "Wallpaper Sync":
                    active_sub = self.wallpaper_panel
                elif mode == "Screen Ambilight":
                    active_sub = self.ambilight_panel
                elif mode == "Keystroke Reactive":
                    active_sub = self.reactive_panel
                elif has_styles:
                    active_sub = self.mode_style_panel
                if active_sub is not None:
                    fade_in_widget(active_sub, duration_ms=200)
        if mode != "Music Rhythm":
            self._audio_bar_levels.clear()
        self._last_panel_mode = mode

    def _load_profile_into_ui(self, p: Profile) -> None:
        self.profile_combo.blockSignals(True)
        self.profile_combo.setCurrentText(p.name)
        self.profile_combo.blockSignals(False)

        for m, btn in self._mode_buttons.items():
            btn.setChecked(m == p.mode)
        active_btn = self._mode_buttons.get(p.mode)
        if active_btn is not None and hasattr(self, "_mode_pill"):
            animate_pill = self.isVisible() and not self.isMinimized()
            self._mode_pill.move_to(active_btn, animate=animate_pill)

        self._update_mode_control_visibility(p.mode)

        self.keyboard_widget.set_editable(p.mode == "Static")
        self.clear_perkey_btn.setVisible(p.mode == "Static")
        if self.app_link_btn is not None:
            linked = p.app_exe.strip()
            self.app_link_btn.setToolTip(
                f"Linked apps: {linked} (click to edit)"
                if linked
                else "Link foreground app/game .exe for auto-switch"
            )
            self.app_link_btn.setText("Apps*" if linked else "Apps")
        self._update_preview_hint()
        self._notify_tray_state()

        pri_lbl, sec_lbl = MODE_COLOR_LABELS.get(p.mode, ("Primary", "Secondary"))
        self._update_color_button(self.primary_btn, p.color, pri_lbl)
        self._update_color_button(self.secondary_btn, p.secondary_color, sec_lbl)

        b_idx = max(0, min(3, int(p.brightness)))
        self.brightness_slider.blockSignals(True)
        self.brightness_slider.setValue(b_idx)
        self.brightness_slider.blockSignals(False)
        self.brightness_val_lbl.setText(BRIGHTNESS_LABELS[b_idx])
        self.controller.set_brightness(b_idx)

        self.speed_slider.blockSignals(True)
        self.speed_slider.setValue(p.speed)
        self.speed_slider.blockSignals(False)
        self.speed_val_lbl.setText(f"{p.speed}%")

        self.music_style_combo.blockSignals(True)
        self.music_style_combo.setCurrentText(p.music_style)
        self.music_style_combo.blockSignals(False)

        self.music_palette_combo.blockSignals(True)
        self.music_palette_combo.setCurrentText(p.music_palette)
        self.music_palette_combo.blockSignals(False)

        self.sens_slider.blockSignals(True)
        self.sens_slider.setValue(int(p.music_sensitivity * 100))
        self.sens_slider.blockSignals(False)

        self.health_combo.blockSignals(True)
        self.health_combo.setCurrentText(p.health_source)
        self.health_combo.blockSignals(False)

        self.ambilight_slider.blockSignals(True)
        self.ambilight_slider.setValue(int(p.ambilight_smoothing * 100))
        self.ambilight_slider.blockSignals(False)

        self.reactive_slider.blockSignals(True)
        self.reactive_slider.setValue(p.reactive_decay_ms)
        self.reactive_slider.blockSignals(False)
        self.reactive_val_lbl.setText(f"{p.reactive_decay_ms}ms")

    @staticmethod
    def _update_color_button(btn: QPushButton, rgb: list[int], label: str) -> None:
        hx = f"#{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}"
        luma = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
        fg = "#080A10" if luma > 150 else "#FFFFFF"
        btn.setText(label)
        btn.setToolTip(f"{label} ({hx})")
        btn.setStyleSheet(
            f"QPushButton {{ background-color: {hx}; color: {fg}; border: 1px solid rgba(255,255,255,70); "
            "border-top: 1.5px solid rgba(255,255,255,145); border-radius: 17px; font-weight: 700; }"
        )

    def _update_preview_hint(self) -> None:
        layout_txt = ""
        if self._detected_layout is not None:
            layout_txt = f"  •  {self._detected_layout.display_name}"
        if self.active_profile.mode == "Static":
            self.kb_hint_lbl.setText(f"LIVE KEYBOARD PREVIEW{layout_txt}  •  Click keys to paint")
        else:
            dev_txt = ""
            if self._detected_layout is not None and self._detected_layout.source == "external":
                dev_txt = f"  •  {self._detected_layout.device_name}"
            self.kb_hint_lbl.setText(f"LIVE KEYBOARD PREVIEW{layout_txt}{dev_txt}")

    def _sync_detected_keyboard_layout(self) -> None:
        detected = detect_keyboard_layout(
            device_target=self.controller.device_target,
            direct_devices=self.controller.get_direct_hid_devices(),
            disabled_devices=self.controller.disabled_devices,
            usb_keyboard_names=self._last_usb_kbs,
            manufacturer=self.controller.asus.manufacturer,
            override_layout=self.cfg.preview_layout,
        )
        self._detected_layout = detected
        self.keyboard_widget.set_layout(detected.layout_id)
        self.engine.set_layout(detected.layout_id)
        self._update_preview_hint()

    def _refresh_status_label(self) -> None:
        self._sync_detected_keyboard_layout()
        summary = self.controller.status_summary()
        if not self.controller.direct_hid.devices and self._last_usb_kbs:
            summary += f"  •  Detected: {self._last_usb_kbs[0]}"
        self.status_lbl.setText(summary)
        is_asus_hw = "asus" in self.controller.asus.manufacturer.lower()
        needs_admin = (is_asus_hw and not self.controller.asus.connected) or self.controller.asus.needs_admin
        self.admin_btn.setVisible(needs_admin and not is_admin())
        self._has_missing_plugin = bool(self.controller.get_unsupported_keyboards())
        self._refresh_settings_badge()

    def _refresh_settings_badge(self) -> None:
        update_ready = bool(self._downloaded_update_path and self._downloaded_update_path.exists())
        target_obj = "UpdateIconBtn" if update_ready else "IconBtn"
        if self.settings_btn.objectName() != target_obj:
            self.settings_btn.setObjectName(target_obj)
            self.settings_btn.style().unpolish(self.settings_btn)
            self.settings_btn.style().polish(self.settings_btn)
            self.settings_btn.update()

        if self._has_missing_plugin:
            self._update_dot.setStyleSheet(
                "background-color: #F43F5E; border: 1.5px solid #080A12; border-radius: 4px;"
            )
            self._update_dot.setVisible(True)
        else:
            self._update_dot.setVisible(False)

        if update_ready and self._has_missing_plugin:
            self.settings_btn.setToolTip("Update ready to install (also external keyboard plugin needed)")
        elif update_ready:
            ver = self._available_update.latest_version if self._available_update else "new"
            self.settings_btn.setToolTip(f"Update v{ver} ready! Open Settings and click 'Restart to update'")
        elif self._has_missing_plugin:
            self.settings_btn.setToolTip("Devices & Settings (Plugin needed for external keyboard)")
        else:
            self.settings_btn.setToolTip("Devices, External Keyboards & Settings")

    def _trigger_update_check(self) -> None:
        threading.Thread(
            target=lambda: self.updateCheckFinished.emit(check_for_updates(APP_VERSION)),
            daemon=True,
        ).start()

    def _on_periodic_update_result(self, res: UpdateCheckResult) -> None:
        prev_ver = self._available_update.latest_version if self._available_update else ""
        self._available_update = res
        if res.available and res.download_url:
            need_download = (
                not self._downloading_update
                and (
                    self._downloaded_update_path is None
                    or not self._downloaded_update_path.exists()
                    or res.latest_version != prev_ver
                )
            )
            if need_download:
                self._start_background_update_download(res)
        self._refresh_settings_badge()

    def _start_background_update_download(self, res: UpdateCheckResult) -> None:
        if self._downloading_update or not res.download_url:
            return
        self._downloading_update = True
        self._update_download_pct = 0
        url = res.download_url
        asset_name = res.asset_name or "AuraStudio_Setup.exe"

        def _worker() -> None:
            try:
                from aura_studio.updater import download_update

                dest = download_update(url, asset_name, progress_cb=self.updateDownloadProgress.emit)
                self.updateDownloadFinished.emit(str(dest), "")
            except Exception as exc:
                self.updateDownloadFinished.emit("", str(exc))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_bg_download_progress(self, pct: int) -> None:
        self._update_download_pct = pct

    def _on_bg_download_finished(self, path_str: str, err: str) -> None:
        self._downloading_update = False
        if not err and path_str:
            self._downloaded_update_path = Path(path_str)
        self._refresh_settings_badge()

    def _trigger_hardware_discovery(self, force_rescan: bool = False) -> None:
        if force_rescan:
            self._force_hw_rescan = True
        if self._discovering_hw:
            return
        self._discovering_hw = True
        threading.Thread(target=self._discover_hardware_bg, daemon=True).start()

    def _discover_hardware_bg(self) -> None:
        try:
            self._hw_poll_cycle += 1
            force = self._force_hw_rescan
            self._force_hw_rescan = False

            usb_kbs = list_usb_hid_keyboards()
            changed = usb_kbs != self._last_usb_kbs
            self._last_usb_kbs = usb_kbs

            if force or changed or not self.controller.get_direct_hid_devices():
                self.controller.scan_direct_hid()

            devices = self.controller.get_direct_hid_devices()
            snapshot = tuple(
                (d.name, d.transport, d.protocol, d.vendor_id, d.product_id) for d in devices
            )
            if snapshot != self._last_device_snapshot:
                self._last_device_snapshot = snapshot
                changed = True

            cur_count = len(devices)
            if cur_count != self._last_direct_count:
                self._last_direct_count = cur_count
                changed = True

            if changed or force:
                self.hardwareChanged.emit()
        finally:
            self._discovering_hw = False

    def _check_release_notes_popup(self) -> None:
        """Show a What's New release notes popup once after updating to a new version."""
        if self.isHidden() or self.cfg.last_seen_version == APP_VERSION:
            return
        # Brand-new install: show the Welcome Tutorial instead of stacking two popups
        if not self.cfg.last_seen_version and not self.cfg.first_run_done:
            self.cfg.last_seen_version = APP_VERSION
            save_config(self.cfg)
            return
        # Existing user upgrading from an older version: skip beginner tutorial
        if self.cfg.last_seen_version and not self.cfg.first_run_done:
            self.cfg.first_run_done = True
        notes = RELEASE_NOTES.get(APP_VERSION)
        self.cfg.last_seen_version = APP_VERSION
        save_config(self.cfg)
        if not notes:
            return

        dlg = LiquidGlassDialog(self, title=f"What's New in Aura Studio v{APP_VERSION}")
        dlg.setMinimumWidth(490)

        lay = dlg.body_layout
        lay.setSpacing(12)

        hdr_row = QHBoxLayout()
        hdr_row.setContentsMargins(0, 0, 0, 0)
        hdr_row.setSpacing(12)
        logo = QLabel()
        logo.setFixedSize(40, 40)
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setPixmap(create_aura_logo_pixmap(38))
        hdr_row.addWidget(logo, 0, Qt.AlignmentFlag.AlignVCenter)

        title_col = QVBoxLayout()
        title_col.setContentsMargins(0, 0, 0, 0)
        title_col.setSpacing(2)
        t_lbl = QLabel(f"AURA STUDIO v{APP_VERSION}")
        t_lbl.setObjectName("Title")
        t_lbl.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        s_lbl = QLabel("Release Notes & What's New")
        s_lbl.setObjectName("Subtitle")
        s_lbl.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        title_col.addWidget(t_lbl)
        title_col.addWidget(s_lbl)
        hdr_row.addLayout(title_col)
        hdr_row.setAlignment(title_col, Qt.AlignmentFlag.AlignVCenter)
        hdr_row.addStretch()
        lay.addLayout(hdr_row)

        card = QFrame()
        card.setObjectName("SubCard")
        c_lay = QVBoxLayout(card)
        c_lay.setContentsMargins(14, 12, 14, 12)
        c_lay.setSpacing(8)
        for line in notes:
            lbl = QLabel(f"•  {line}")
            lbl.setWordWrap(True)
            lbl.setStyleSheet("color:#DCE4F2; font-size:12px;")
            c_lay.addWidget(lbl)
        lay.addWidget(card, 1)

        foot = QHBoxLayout()
        foot.addStretch()
        ok_btn = QPushButton("Awesome, Got It!")
        ok_btn.setObjectName("AccentBtn")
        ok_btn.clicked.connect(dlg.accept)
        foot.addWidget(ok_btn)
        lay.addLayout(foot)

        dlg.exec()

    def _schedule_save(self) -> None:
        self._save_dirty = True
        self._linked_rules_dirty = True
        self._save_timer.start()

    def _flush_pending_save(self) -> None:
        if self._save_timer.isActive():
            self._save_timer.stop()
        if self._save_dirty:
            self._save_dirty = False
            save_config(self.cfg)

    def _wake_effect_loop(self, run_now: bool = False) -> None:
        self._static_settled = False
        self._sync_timer_interval()
        if run_now:
            QTimer.singleShot(0, self._on_tick)

    def _start_crossfade(self, duration: float = 0.32, with_sweep: bool = False) -> None:
        self._static_settled = False
        if with_sweep and not self.isHidden() and not self.isMinimized():
            c = self.active_profile.color
            self.keyboard_widget.trigger_mode_sweep((int(c[0]), int(c[1]), int(c[2])))
        if self._last_rendered_zone is None:
            return
        self._crossfade_from_zone = self._last_rendered_zone
        self._crossfade_from_per_key = dict(self._last_rendered_per_key)
        self._crossfade_from_brightness = self._last_rendered_brightness
        self._crossfade_start = time.monotonic()
        self._crossfade_duration = max(0.08, float(duration))
        self._crossfade_active = True
        self._sync_timer_interval()

    # --- Effect Tick ---

    def _poll_lock_indicators(self, now: float) -> None:
        if (now - self._last_lock_poll) < 0.12:
            return
        self._last_lock_poll = now
        try:
            get_ks = ctypes.windll.user32.GetKeyState
            caps_on = bool(get_ks(0x14) & 1)
            num_on = bool(get_ks(0x90) & 1)
            self.keyboard_widget.set_lock_indicators(caps_on, num_on)
        except Exception:
            pass

    def _on_tick(self) -> None:
        if not self._screen_on:
            return
        now = time.monotonic()
        p = self.active_profile
        hidden = self.isHidden() or self.isMinimized()
        is_dormant = (p.mode == "Static") or (int(p.brightness) == 0)

        # In settled Static or Brightness=Off state, skip frame math & canvas repaints completely
        if is_dormant and not self._crossfade_active and self._static_settled:
            if hidden:
                self._sync_timer_interval()
                return
            self._poll_lock_indicators(now)
            return

        frame = self.engine.compute_frame(p)

        zone_color = frame.zone_color
        display_per_key = frame.per_key_map
        brightness = frame.brightness
        if self._crossfade_active and self._crossfade_from_zone is not None:
            prog = (now - self._crossfade_start) / self._crossfade_duration
            if prog >= 1.0:
                self._crossfade_active = False
                self._crossfade_from_zone = None
                self._crossfade_from_per_key.clear()
                self._sync_timer_interval()
            else:
                ease = 1.0 - (1.0 - max(0.0, prog)) ** 3
                fr, fg, fb = self._crossfade_from_zone
                tr, tg, tb = zone_color
                zone_color = (
                    int(fr + (tr - fr) * ease),
                    int(fg + (tg - fg) * ease),
                    int(fb + (tb - fb) * ease),
                )
                brightness = (
                    self._crossfade_from_brightness
                    + (brightness - self._crossfade_from_brightness) * ease
                )
                from_pk = self._crossfade_from_per_key
                to_pk = frame.per_key_map
                if from_pk or to_pk:
                    blended_pk: dict[str, tuple[int, int, int]] = {}
                    for k in from_pk.keys() | to_pk.keys():
                        c0 = from_pk.get(k, (fr, fg, fb))
                        c1 = to_pk.get(k, (tr, tg, tb))
                        blended_pk[k] = (
                            int(c0[0] + (c1[0] - c0[0]) * ease),
                            int(c0[1] + (c1[1] - c0[1]) * ease),
                            int(c0[2] + (c1[2] - c0[2]) * ease),
                        )
                    display_per_key = blended_pk

        self._last_rendered_zone = zone_color
        self._last_rendered_per_key = dict(display_per_key)
        self._last_rendered_brightness = brightness

        # Skip UI rendering when hidden or minimized to save CPU/GPU power
        if not hidden:
            # Adaptive battery-aware refresh: cap to ~25 FPS on battery to save power
            if (now - self._last_power_check) >= 5.0:
                self._last_power_check = now
                try:
                    batt = psutil.sensors_battery()
                    on_bat = bool(batt and not batt.power_plugged)
                    if on_bat != self._on_battery:
                        self._on_battery = on_bat
                        self._sync_timer_interval()
                        self._sync_background_timers()
                except Exception:
                    pass

            backdrop_interval = 0.10 if self._on_battery else 0.055
            accent_changed = self._backdrop.set_accent(zone_color, brightness)
            if accent_changed or (
                p.mode != "Static" and (now - self._last_backdrop_tick) >= backdrop_interval
            ):
                self._last_backdrop_tick = now
                self._backdrop.update()

            self.keyboard_widget.update_colors(
                zone_color, display_per_key, brightness=brightness
            )

            self._poll_lock_indicators(now)

            if p.mode == "Music Rhythm" and frame.audio:
                bands = frame.audio.bands
                if len(self._audio_bar_levels) != len(bands):
                    self._audio_bar_levels = [0.0] * len(bands)
                for idx, (bar, val) in enumerate(zip(self._audio_bars, bands)):
                    smoothed = max(val, self._audio_bar_levels[idx] * 0.84)
                    self._audio_bar_levels[idx] = smoothed
                    pct = int(min(100, smoothed * 100))
                    if bar.value() != pct:
                        bar.setValue(pct)

            if p.mode == "System Health" and frame.stats:
                st = frame.stats
                plug = "AC" if st.power_plugged else "Bat"
                if p.health_source == "GPU Temp":
                    stats_txt = (
                        f"CPU: {st.cpu_percent:.0f}%  |  GPU: {st.gpu_temp}°C ({st.gpu_load}%)  |  {plug}: {st.battery_percent}%"
                    )
                else:
                    stats_txt = (
                        f"CPU: {st.cpu_percent:.0f}%  |  {plug}: {st.battery_percent}%"
                    )
                if stats_txt != self._last_stats_text:
                    self._last_stats_text = stats_txt
                    self.stats_lbl.setText(stats_txt)

            if p.mode == "Wallpaper Sync":
                pal_key = tuple(frame.wallpaper_palette[:4])
                if pal_key != self._last_swatch_palette:
                    self._last_swatch_palette = pal_key
                    for idx, sw in enumerate(self._palette_swatches):
                        if idx < len(pal_key):
                            r, g, b = pal_key[idx]
                            sw.setStyleSheet(
                                f"background: rgb({r},{g},{b}); border-radius:5px; "
                                "border:1px solid rgba(255,255,255,45); border-top:1px solid rgba(255,255,255,115);"
                            )

        has_external = bool(self.controller.direct_hid.devices)
        if self.controller.asus.needs_admin and not is_admin() and not self.admin_btn.isVisible():
            self.admin_btn.setVisible(True)
        hw_zb = (zone_color, p.brightness)
        pk_changed = has_external and (display_per_key != self._last_hw_per_key_map)
        if hw_zb != self._last_hw_zone_bright or pk_changed:
            self._last_hw_zone_bright = hw_zb
            self._last_hw_per_key_map = dict(display_per_key) if has_external else None
            if has_external:
                if display_per_key is frame.per_key_map:
                    flat = self.engine.frame_to_flat_list(frame)
                else:
                    flat = [
                        display_per_key.get(k, zone_color)
                        for row in self.engine._active_rows
                        for k in row
                        if not k.startswith("__GAP")
                    ]
            else:
                flat = None
            self.controller.submit_frame(
                zone_color,
                per_key_colors=flat,
                per_key_map=display_per_key if has_external else None,
                brightness=p.brightness,
            )
        elif is_dormant and not self._crossfade_active:
            self._static_settled = True
            self._sync_timer_interval()

    # --- Slots ---

    def _on_open_settings(self) -> None:
        dlg = SettingsDialog(
            config=self.cfg,
            controller=self.controller,
            on_status_changed=self._refresh_status_label,
            on_fps_changed=self._update_fps,
            on_config_imported=self._reload_after_import,
            cached_update=self._available_update,
            downloaded_update_path=self._downloaded_update_path,
            downloading_update=self._downloading_update,
            download_pct=self._update_download_pct,
            prompt_unsupported=bool(self.controller.get_unsupported_keyboards()),
            parent=self,
        )
        self.hardwareChanged.connect(dlg.refresh_devices)
        self.updateDownloadProgress.connect(dlg._on_download_progress)
        self.updateDownloadFinished.connect(dlg._on_download_finished)
        try:
            dlg.exec()
        finally:
            if dlg._pending_update is not None:
                self._available_update = dlg._pending_update
            if dlg._downloaded_update_path is not None and dlg._downloaded_update_path.exists():
                self._downloaded_update_path = dlg._downloaded_update_path
            self._refresh_settings_badge()
            self.settings_btn.clearFocus()
            self.setFocus()
            try:
                self.hardwareChanged.disconnect(dlg.refresh_devices)
                self.updateDownloadProgress.disconnect(dlg._on_download_progress)
                self.updateDownloadFinished.disconnect(dlg._on_download_finished)
            except Exception:
                pass

    def _sync_background_timers(self) -> None:
        low_power = self.isHidden() or self.isMinimized() or self._on_battery
        if hasattr(self, "_discovery_timer"):
            self._discovery_timer.setInterval(30000 if low_power else 15000)
        if hasattr(self, "_hw_brightness_timer"):
            self._hw_brightness_timer.setInterval(1000 if low_power else 500)

    def _sync_timer_interval(self) -> None:
        if not hasattr(self, "_timer"):
            return
        mode = self.active_profile.mode
        is_dormant = (mode == "Static") or (int(self.active_profile.brightness) == 0)
        hidden = self.isHidden() or self.isMinimized()
        base_ms = max(6, int(1000 / max(10, self.cfg.fps_limit)))

        if is_dormant and not self._crossfade_active:
            if hidden and self._static_settled:
                self._timer.stop()
                return
            self._timer.setTimerType(Qt.TimerType.CoarseTimer)
            ms = 250 if self._static_settled else (140 if self._on_battery else 110)
        elif self._crossfade_active:
            self._static_settled = False
            self._timer.setTimerType(Qt.TimerType.CoarseTimer if hidden else Qt.TimerType.PreciseTimer)
            ms = max(25, base_ms) if self._on_battery else base_ms
        elif mode in ("System Health", "Wallpaper Sync"):
            self._static_settled = False
            self._timer.setTimerType(Qt.TimerType.CoarseTimer)
            ms = 65 if (self._on_battery or hidden) else 40
        else:
            self._static_settled = False
            self._timer.setTimerType(Qt.TimerType.CoarseTimer if hidden else Qt.TimerType.PreciseTimer)
            ms = max(40, base_ms) if (self._on_battery or hidden) else base_ms

        self._timer.setInterval(ms)
        if not self._timer.isActive():
            self._timer.start()

    def _update_fps(self, fps: int) -> None:
        self._sync_timer_interval()

    def _on_mode_selected(self, mode: str) -> None:
        self.active_profile.mode = mode
        self._start_crossfade(0.32, with_sweep=True)
        self._schedule_save()
        self._last_hw_zone_bright = None
        self._last_hw_per_key_map = None
        self._load_profile_into_ui(self.active_profile)
        self._wake_effect_loop(run_now=True)

    def _on_profile_changed(self, name: str) -> None:
        if name in self.cfg.profiles:
            self.cfg.active_profile = name
            self._start_crossfade(0.32, with_sweep=True)
            self._schedule_save()
            self._load_profile_into_ui(self.active_profile)
            self._wake_effect_loop(run_now=True)

    def select_profile_external(self, name: str) -> None:
        self._on_profile_changed(name)

    def _on_add_profile(self) -> None:
        name, ok = prompt_glass_text(self, "New Profile", "Profile name:", confirm_text="Create")
        name = name.strip()
        if not ok or not name:
            return
        if name in self.cfg.profiles:
            show_glass_message(
                self,
                "Profile Exists",
                f"A profile named '{name}' already exists.",
                tone="warning",
            )
            return
        cur = self.active_profile
        self.cfg.profiles[name] = Profile(
            name=name,
            mode=cur.mode,
            color=list(cur.color),
            secondary_color=list(cur.secondary_color),
            brightness=cur.brightness,
            speed=cur.speed,
        )
        self.cfg.active_profile = name
        self._linked_rules_dirty = True
        save_config(self.cfg)
        self._rebuild_profile_combo()
        self._load_profile_into_ui(self.active_profile)
        self._wake_effect_loop(run_now=True)

    def _on_rename_profile(self) -> None:
        old_name = self.cfg.active_profile
        new_name, ok = prompt_glass_text(
            self, "Rename Profile", "New profile name:", text=old_name, confirm_text="Rename"
        )
        new_name = new_name.strip()
        if not ok or not new_name or new_name == old_name:
            return
        if new_name in self.cfg.profiles:
            show_glass_message(
                self,
                "Profile Exists",
                f"A profile named '{new_name}' already exists.",
                tone="warning",
            )
            return
        prof = self.cfg.profiles.pop(old_name)
        prof.name = new_name
        self.cfg.profiles[new_name] = prof
        self.cfg.active_profile = new_name
        self._linked_rules_dirty = True
        save_config(self.cfg)
        self._rebuild_profile_combo()
        self._load_profile_into_ui(self.active_profile)
        self._wake_effect_loop()

    def _build_delete_profile_dialog(self, profile_name: str) -> QDialog:
        """Build a Dark Optical Liquid Glass confirmation dialog before deleting a profile."""
        return build_glass_message_dialog(
            parent=self,
            title="Delete Profile",
            subtitle=f"Confirm removal of '{profile_name}'",
            message=f"Are you sure you want to permanently delete \"{profile_name}\"?\nThis action cannot be undone.",
            tone="danger",
            confirm_text="Delete",
            confirm_role="DangerBtn",
            cancel_text="Cancel",
        )

    def _on_delete_profile(self) -> None:
        if len(self.cfg.profiles) <= 1:
            show_glass_message(
                self,
                "Profile Required",
                "At least one profile is required.",
                tone="info",
            )
            return
        cur_name = self.cfg.active_profile
        dlg = self._build_delete_profile_dialog(cur_name)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        del self.cfg.profiles[cur_name]
        next_name = next(iter(self.cfg.profiles))
        self.cfg.active_profile = next_name
        self._linked_rules_dirty = True
        save_config(self.cfg)
        self._rebuild_profile_combo()
        self._load_profile_into_ui(self.active_profile)
        self._wake_effect_loop(run_now=True)

    def _apply_preset_color(self, rgb: list[int]) -> None:
        self._start_crossfade(0.22)
        self.active_profile.color = list(rgb)
        pri_lbl, _ = MODE_COLOR_LABELS.get(self.active_profile.mode, ("Primary", "Secondary"))
        self._update_color_button(self.primary_btn, rgb, pri_lbl)
        self._rebuild_profile_combo()
        self._schedule_save()
        self._wake_effect_loop()

    def _pick_color(self, is_primary: bool) -> None:
        cur = self.active_profile.color if is_primary else self.active_profile.secondary_color
        dlg = QColorDialog(QColor(cur[0], cur[1], cur[2]), self)
        dlg.setWindowTitle("Pick RGB Color")
        dlg.setOption(QColorDialog.ColorDialogOption.DontUseNativeDialog, True)
        apply_expo_reveal(dlg, duration_ms=220)
        bbox = dlg.findChild(QDialogButtonBox)
        if bbox is not None:
            ok_btn = bbox.button(QDialogButtonBox.StandardButton.Ok)
            cancel_btn = bbox.button(QDialogButtonBox.StandardButton.Cancel)
            if ok_btn is not None:
                ok_btn.setObjectName("UpdateReadyBtn")
                ok_btn.style().unpolish(ok_btn)
                ok_btn.style().polish(ok_btn)
            if cancel_btn is not None:
                cancel_btn.setObjectName("DangerBtn")
                cancel_btn.style().unpolish(cancel_btn)
                cancel_btn.style().polish(cancel_btn)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            chosen = dlg.selectedColor()
            if chosen.isValid():
                rgb = [chosen.red(), chosen.green(), chosen.blue()]
                pri_lbl, sec_lbl = MODE_COLOR_LABELS.get(self.active_profile.mode, ("Primary", "Secondary"))
                if is_primary:
                    self._start_crossfade(0.22)
                    self.active_profile.color = rgb
                    self._update_color_button(self.primary_btn, rgb, pri_lbl)
                    self._rebuild_profile_combo()
                else:
                    self.active_profile.secondary_color = rgb
                    self._update_color_button(self.secondary_btn, rgb, sec_lbl)
                self._schedule_save()
                self._wake_effect_loop()

    def _on_key_painted(self, key_name: str) -> None:
        p = self.active_profile
        p.per_key_colors[key_name] = list(p.color)
        self._schedule_save()
        self._wake_effect_loop(run_now=True)

    def _on_clear_perkey(self) -> None:
        self.active_profile.per_key_colors.clear()
        self._schedule_save()
        self._wake_effect_loop(run_now=True)

    def _notify_tray_state(self) -> None:
        if self._on_tray_state_changed:
            self._on_tray_state_changed()

    def _reload_after_import(self) -> None:
        """Refresh UI, hardware target, layout, FPS, and tray after full settings backup import."""
        self.controller.set_device_target(self.cfg.device_target)
        self.controller.set_disabled_devices(self.cfg.disabled_devices)
        self._linked_rules_dirty = True
        self._update_fps(self.cfg.fps_limit)
        self._rebuild_profile_combo()
        self._sync_detected_keyboard_layout()
        self._load_profile_into_ui(self.active_profile)
        self._refresh_status_label()
        self._notify_tray_state()
        self._wake_effect_loop(run_now=True)

    @staticmethod
    def _read_cstr(data: bytes, offset: int, utf16: bool = False) -> str:
        if offset <= 0 or offset >= len(data):
            return ""
        if utf16:
            end = data.find(b"\x00\x00", offset)
            while end != -1 and (end - offset) % 2 != 0:
                end = data.find(b"\x00\x00", end + 1)
            return data[offset:end].decode("utf-16-le", errors="ignore") if end != -1 else ""
        end = data.find(b"\x00", offset)
        return data[offset:end].decode("mbcs", errors="ignore") if end != -1 else ""

    @classmethod
    def _read_lnk_info_binary(cls, lnk_path: Path) -> tuple[str, str]:
        """Pure-Python MS-SHLLINK .lnk reader returning (target_path, arguments) with zero COM."""
        try:
            data = lnk_path.read_bytes()
        except OSError:
            return "", ""
        if len(data) < 76 or struct.unpack_from("<I", data, 0)[0] != 0x4C:
            return "", ""
        flags = struct.unpack_from("<I", data, 0x14)[0]
        pos = 0x4C
        if flags & 0x01:  # HasLinkTargetIDList
            if pos + 2 > len(data):
                return "", ""
            pos += 2 + struct.unpack_from("<H", data, pos)[0]
        target = ""
        if flags & 0x02 and pos + 28 <= len(data):  # HasLinkInfo
            info_size, hdr_size, info_flags, _, base_off, _, common_off = struct.unpack_from("<7I", data, pos)
            if info_flags & 0x01:  # VolumeIDAndLocalBasePath
                base = cls._read_cstr(data, pos + base_off) if base_off else ""
                suffix = cls._read_cstr(data, pos + common_off) if common_off else ""
                if hdr_size >= 0x24 and pos + 36 <= len(data):
                    ubase_off, ucommon_off = struct.unpack_from("<2I", data, pos + 28)
                    if ubase_off:
                        base = cls._read_cstr(data, pos + ubase_off, True)
                    if ucommon_off:
                        suffix = cls._read_cstr(data, pos + ucommon_off, True)
                target = (base + suffix).strip()
            pos += info_size
        # Parse StringData sections (0x20 = COMMAND_LINE_ARGUMENTS)
        arguments = ""
        is_uni = bool(flags & 0x80)
        for bit in (0x04, 0x08, 0x10, 0x20, 0x40):
            if flags & bit:
                if pos + 2 > len(data):
                    break
                cnt = struct.unpack_from("<H", data, pos)[0]
                pos += 2
                byte_len = cnt * (2 if is_uni else 1)
                if pos + byte_len > len(data):
                    break
                if bit == 0x20:
                    raw_args = data[pos:pos + byte_len]
                    arguments = raw_args.decode("utf-16-le" if is_uni else "mbcs", errors="ignore").strip()
                pos += byte_len
        if not target:
            while pos + 8 <= len(data):
                bsize, bsig = struct.unpack_from("<2I", data, pos)
                if bsize < 4:
                    break
                if bsig == 0xA0000001 and bsize >= 788 and pos + 788 <= len(data):
                    raw = cls._read_cstr(data, pos + 268, True) or cls._read_cstr(data, pos + 8, False)
                    if raw:
                        target = os.path.expandvars(raw).strip()
                        break
                pos += bsize
        return target, arguments

    @staticmethod
    def _get_start_menu_dirs() -> list[Path]:
        """Return existing Windows Start Menu Programs directories (all-users + current user)."""
        candidates: list[Path] = []
        try:
            sh_get = ctypes.windll.shell32.SHGetFolderPathW
            buf = ctypes.create_unicode_buffer(260)
            for csidl in (0x0017, 0x0002):  # CSIDL_COMMON_PROGRAMS, CSIDL_PROGRAMS
                if sh_get(None, csidl, None, 0, buf) == 0 and buf.value:
                    candidates.append(Path(buf.value))
        except Exception:
            pass
        for env_name in ("ProgramData", "APPDATA"):
            base = os.environ.get(env_name, "")
            if base:
                candidates.append(Path(base) / "Microsoft" / "Windows" / "Start Menu" / "Programs")
        seen: set[str] = set()
        roots: list[Path] = []
        for cand in candidates:
            key = str(cand).lower()
            if key in seen:
                continue
            seen.add(key)
            try:
                if cand.is_dir():
                    roots.append(cand)
            except OSError:
                continue
        return roots

    @classmethod
    def _resolve_lnk_info(cls, lnk_path: Path, shell=None) -> tuple[str, str]:
        """Resolve a Windows .lnk shortcut to (target_path, arguments)."""
        target, args = cls._read_lnk_info_binary(lnk_path)
        if not target and shell is not None:
            try:
                sc = shell.CreateShortCut(str(lnk_path))
                target = str(sc.TargetPath or "").strip()
                if not args:
                    args = str(sc.Arguments or "").strip()
            except Exception:
                pass
        return target, args

    _PWA_PROXY_EXES = frozenset({"chrome_proxy.exe", "msedge_proxy.exe", "brave_proxy.exe"})
    _BROWSER_EXES = frozenset({
        "chrome.exe", "msedge.exe", "brave.exe", "chromium.exe", "opera.exe", "vivaldi.exe",
    })

    @classmethod
    def _shortcut_to_app_entry(cls, disp_name: str, target: str, args: str) -> tuple[str, str] | None:
        """Convert a Start Menu shortcut into (display_name, link_token) or None to skip."""
        if not target.lower().endswith(".exe"):
            return None
        target_path = Path(target)
        target_l = target.lower()
        if "\\windows\\system32\\" in target_l or "\\windows\\syswow64\\" in target_l:
            return None
        try:
            if not target_path.is_file():
                return None
        except OSError:
            return None

        exe = target_path.name
        exe_l = exe.lower()
        args_l = (args or "").lower()
        clean_disp = (disp_name or target_path.stem).strip()

        # Browser Web Apps / PWAs (e.g. YouTube Music, YouTube, WhatsApp Web, Chrome Remote Desktop)
        is_pwa = (exe_l in cls._PWA_PROXY_EXES) or (
            exe_l in cls._BROWSER_EXES and ("--app-id=" in args_l or "--app=" in args_l)
        )
        if is_pwa:
            clean_token = clean_disp.replace(",", " ").strip()
            if not clean_token:
                return None
            return clean_disp, f"app:{clean_token}"

        skip_exes = {
            "unins000.exe", "uninstall.exe", "cmd.exe", "powershell.exe", "pwsh.exe",
            "conhost.exe", "explorer.exe", "control.exe", "msiexec.exe", "setup.exe",
            "regedit.exe", "taskmgr.exe", "notepad.exe", "aurastudio.exe", "aurastudio_setup.exe",
            "isuninst.exe", "update.exe", "updater.exe", "crashpad_handler.exe",
        }
        if exe_l in skip_exes:
            return None
        return clean_disp, exe

    @classmethod
    def _discover_installed_apps(cls) -> list[tuple[str, str]]:
        """Discover installed apps/games and web apps strictly from Windows Start Menu shortcuts."""
        skip_name_words = (
            "uninstall", "readme", "license", "documentation", "manual",
            "release notes", "website", "homepage", "help", "update",
        )
        apps_by_token: dict[str, tuple[str, str]] = {}
        shell = None
        com_inited = False
        shell_attempted = False

        def _get_shell():
            nonlocal shell, com_inited, shell_attempted
            if not shell_attempted:
                shell_attempted = True
                try:
                    import pythoncom
                    import win32com.client.dynamic as _dyn
                    pythoncom.CoInitialize()
                    com_inited = True
                    shell = _dyn.Dispatch("WScript.Shell")
                except Exception:
                    shell = None
            return shell

        try:
            for root in cls._get_start_menu_dirs():
                try:
                    lnk_files = list(root.rglob("*.lnk"))
                except OSError:
                    continue
                for lnk in lnk_files:
                    stem_l = lnk.stem.strip().lower()
                    if any(w in stem_l for w in skip_name_words):
                        continue
                    try:
                        # Fast pure-Python MS-SHLLINK parse first; only spin up COM if target is empty
                        target, args = cls._read_lnk_info_binary(lnk)
                        if not target:
                            target, args = cls._resolve_lnk_info(lnk, shell=_get_shell())
                        entry = cls._shortcut_to_app_entry(lnk.stem.strip(), target, args)
                        if entry is None:
                            continue
                        disp, token = entry
                        tkey = token.lower()
                        if tkey not in apps_by_token:
                            apps_by_token[tkey] = (disp, token)
                    except Exception:
                        continue
        finally:
            if com_inited:
                try:
                    import pythoncom
                    pythoncom.CoUninitialize()
                except Exception:
                    pass

        return sorted(apps_by_token.values(), key=lambda x: x[0].lower())

    def _on_apps_cache_updated(self, apps: list) -> None:
        self._installed_apps_cache = apps
        self._installed_apps_cache_ts = time.monotonic()
        self._discovering_apps = False

    def _on_link_profile_app(self) -> None:
        prof = self.active_profile
        selected_exes = {
            part.strip().lower() for part in (prof.app_exe or "").split(",") if part.strip()
        }

        dlg = LiquidGlassDialog(self, title=f"Link App / Game - {prof.name}")
        dlg.setMinimumSize(470, 510)

        lay = dlg.body_layout
        lay.setSpacing(10)

        hdr = QLabel(f"LINK APPS TO '{prof.name.upper()}'")
        hdr.setObjectName("SectionHeader")
        lay.addWidget(hdr)

        desc = QLabel(
            "Select installed apps or games below (or browse for an .exe). "
            "Aura Studio switches to this profile while any linked app is active."
        )
        desc.setWordWrap(True)
        desc.setStyleSheet("color:#B0BACB; font-size:12px;")
        lay.addWidget(desc)

        search_box = QLineEdit()
        search_box.setPlaceholderText("Search installed apps or games...")
        lay.addWidget(search_box)

        app_list = QListWidget()
        app_list.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        app_list.setStyleSheet(
            "QListWidget { background: rgba(14,18,28,220); border: 1px solid rgba(255,255,255,26); "
            "border-radius: 10px; padding: 4px; color: #E2E8F0; font-size: 12px; outline: none; } "
            "QListWidget::item { padding: 6px 8px; border-radius: 8px; color: #E2E8F0; border: 1px solid transparent; } "
            "QListWidget::item:hover { background: rgba(255,255,255,14); color: #F8FAFC; } "
            "QListWidget::item:selected { background: rgba(56,189,248,42); color: #F8FAFC; "
            "border: 1px solid rgba(125,211,252,120); } "
            "QListWidget::item:selected:active { background: rgba(56,189,248,48); color: #FFFFFF; } "
            "QListWidget::item:selected:!active { background: rgba(56,189,248,30); color: #E2E8F0; }"
        )
        lay.addWidget(app_list, 1)

        exe_row = QHBoxLayout()
        exe_row.setSpacing(8)
        exe_input = QLineEdit(prof.app_exe)
        exe_input.setPlaceholderText("e.g. valorant.exe, vlc.exe, app:YouTube Music")
        browse_btn = QPushButton("Browse...")
        browse_btn.setFixedHeight(34)
        browse_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        browse_btn.setStyleSheet("QPushButton { border-radius: 16px; padding: 0px 16px; }")
        exe_row.addWidget(exe_input, 1)
        exe_row.addWidget(browse_btn)
        lay.addLayout(exe_row)

        def _select_first_visible() -> None:
            for i in range(app_list.count()):
                it = app_list.item(i)
                if it is not None and not it.isHidden() and (it.flags() & Qt.ItemFlag.ItemIsSelectable):
                    app_list.setCurrentRow(i)
                    app_list.scrollToItem(it)
                    return

        def _populate_apps(installed: list[tuple[str, str]]) -> None:
            cur_selected = {
                part.strip().lower() for part in exe_input.text().split(",") if part.strip()
            } or selected_exes
            cur_filter = search_box.text().strip().lower()
            app_list.blockSignals(True)
            app_list.clear()
            if not installed:
                empty_it = QListWidgetItem("No Start Menu app shortcuts found. Use Browse... below to pick an app or .exe.")
                empty_it.setFlags(Qt.ItemFlag.NoItemFlags)
                app_list.addItem(empty_it)
            for disp, token in installed:
                suffix = "Web App" if token.lower().startswith("app:") else token
                item = QListWidgetItem(f"{disp}  ({suffix})")
                item.setData(Qt.ItemDataRole.UserRole, token)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(
                    Qt.CheckState.Checked if token.lower() in cur_selected else Qt.CheckState.Unchecked
                )
                if cur_filter and cur_filter not in item.text().lower():
                    item.setHidden(True)
                app_list.addItem(item)
            app_list.blockSignals(False)
            _select_first_visible()

        if self._installed_apps_cache is not None:
            _populate_apps(self._installed_apps_cache)
        else:
            loading_it = QListWidgetItem("Loading installed apps from Start Menu...")
            loading_it.setFlags(Qt.ItemFlag.NoItemFlags)
            app_list.addItem(loading_it)

        def _move_selection(delta: int) -> None:
            visible_rows = [
                i for i in range(app_list.count())
                if (it := app_list.item(i)) is not None
                and not it.isHidden()
                and bool(it.flags() & Qt.ItemFlag.ItemIsSelectable)
            ]
            if not visible_rows:
                return
            cur_row = app_list.currentRow()
            if cur_row not in visible_rows:
                nxt = visible_rows[0] if delta >= 0 else visible_rows[-1]
            else:
                pos_idx = visible_rows.index(cur_row)
                nxt = visible_rows[max(0, min(len(visible_rows) - 1, pos_idx + delta))]
            app_list.setCurrentRow(nxt)
            app_list.scrollToItem(app_list.item(nxt))

        class _KeyNavFilter(QObject):
            def eventFilter(self, obj, event) -> bool:
                if event.type() == QEvent.Type.KeyPress:
                    key = event.key()
                    if obj is search_box and key in (Qt.Key.Key_Down, Qt.Key.Key_Up):
                        _move_selection(1 if key == Qt.Key.Key_Down else -1)
                        app_list.setFocus()
                        return True
                    if obj is app_list and key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                        it = app_list.currentItem()
                        if it is not None and (it.flags() & Qt.ItemFlag.ItemIsUserCheckable):
                            it.setCheckState(
                                Qt.CheckState.Unchecked
                                if it.checkState() == Qt.CheckState.Checked
                                else Qt.CheckState.Checked
                            )
                            return True
                return False

        nav_filter = _KeyNavFilter(dlg)
        search_box.installEventFilter(nav_filter)
        app_list.installEventFilter(nav_filter)
        _select_first_visible()

        def _sync_input_from_checks() -> None:
            known_tokens: set[str] = set()
            checked: list[str] = []
            for i in range(app_list.count()):
                it = app_list.item(i)
                if it is None:
                    continue
                tok = it.data(Qt.ItemDataRole.UserRole)
                if not tok:
                    continue
                tok_str = str(tok)
                known_tokens.add(tok_str.lower())
                if it.checkState() == Qt.CheckState.Checked:
                    checked.append(tok_str)
            manual = [
                p.strip() for p in exe_input.text().split(",")
                if p.strip() and p.strip().lower() not in known_tokens
            ]
            combined = list(dict.fromkeys(checked + manual))
            exe_input.setText(", ".join(combined))

        app_list.itemChanged.connect(lambda _it: _sync_input_from_checks())

        def _filter_list(text: str) -> None:
            q = text.strip().lower()
            for i in range(app_list.count()):
                it = app_list.item(i)
                it.setHidden(bool(q) and q not in it.text().lower())
            _select_first_visible()

        search_box.textChanged.connect(_filter_list)

        def _browse_exe() -> None:
            roots = self._get_start_menu_dirs()
            start_menu_dir = str(roots[0]) if roots else ""
            picked, _ = QFileDialog.getOpenFileName(
                dlg,
                "Select App / Game Shortcut or Executable",
                start_menu_dir,
                "Apps & Shortcuts (*.lnk *.exe);;Executables (*.exe);;Shortcuts (*.lnk)",
            )
            if not picked:
                return
            resolved_path = Path(picked)
            token_to_add = ""
            if resolved_path.suffix.lower() == ".lnk":
                shell = None
                try:
                    import pythoncom
                    import win32com.client.dynamic as _dyn
                    pythoncom.CoInitialize()
                    shell = _dyn.Dispatch("WScript.Shell")
                except Exception:
                    shell = None
                target, args = self._resolve_lnk_info(resolved_path, shell=shell)
                entry = self._shortcut_to_app_entry(resolved_path.stem.strip(), target, args)
                if entry is not None:
                    token_to_add = entry[1]
                elif target.lower().endswith(".exe"):
                    token_to_add = Path(target).name
            elif resolved_path.suffix.lower() == ".exe":
                token_to_add = resolved_path.name
            if not token_to_add:
                return
            cur = [p.strip() for p in exe_input.text().split(",") if p.strip()]
            if token_to_add.lower() not in {c.lower() for c in cur}:
                cur.append(token_to_add)
                exe_input.setText(", ".join(cur))
            for i in range(app_list.count()):
                it = app_list.item(i)
                tok = it.data(Qt.ItemDataRole.UserRole) if it is not None else None
                if tok and str(tok).lower() == token_to_add.lower():
                    it.setCheckState(Qt.CheckState.Checked)

        browse_btn.clicked.connect(_browse_exe)

        foot = QHBoxLayout()
        clear_btn = QPushButton("Clear")
        clear_btn.setObjectName("DangerBtn")
        clear_btn.clicked.connect(lambda: (
            [app_list.item(i).setCheckState(Qt.CheckState.Unchecked) for i in range(app_list.count())],
            exe_input.clear(),
        ))
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(dlg.reject)
        save_btn = QPushButton("Save")
        save_btn.setObjectName("UpdateReadyBtn")
        save_btn.clicked.connect(dlg.accept)
        foot.addWidget(clear_btn)
        foot.addStretch()
        foot.addWidget(cancel_btn)
        foot.addWidget(save_btn)
        lay.addLayout(foot)

        dlg_open = True

        def _on_apps_loaded(apps: list) -> None:
            if dlg_open:
                _populate_apps(apps)

        self._appsDiscovered.connect(_on_apps_loaded)

        def _maybe_refresh_apps() -> None:
            stale = (
                self._installed_apps_cache is None
                or (time.monotonic() - self._installed_apps_cache_ts) >= 60.0
            )
            if not stale or self._discovering_apps:
                return
            self._discovering_apps = True

            def _worker() -> None:
                try:
                    found = self._discover_installed_apps()
                except Exception:
                    found = []
                self._appsDiscovered.emit(found)

            threading.Thread(target=_worker, daemon=True).start()

        _maybe_refresh_apps()
        try:
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return
        finally:
            dlg_open = False
            try:
                self._appsDiscovered.disconnect(_on_apps_loaded)
            except Exception:
                pass
        prof.app_exe = exe_input.text().strip()
        self._linked_rules_dirty = True
        save_config(self.cfg)
        self._load_profile_into_ui(prof)
        if prof.app_exe and not self.cfg.app_auto_switch:
            self.cfg.app_auto_switch = True
            save_config(self.cfg)

    def _rebuild_linked_rules(self) -> tuple[dict[str, str], list[tuple[str, str]]]:
        if not self._linked_rules_dirty:
            return self._linked_rules_cache
        linked_exes: dict[str, str] = {}
        linked_titles: list[tuple[str, str]] = []
        for pname, prof in self.cfg.profiles.items():
            for raw_tok in (prof.app_exe or "").split(","):
                tok = raw_tok.strip().lower()
                if not tok:
                    continue
                if tok.startswith("app:"):
                    title_key = tok[4:].strip()
                    if title_key:
                        linked_titles.append((title_key, pname))
                else:
                    linked_exes[tok] = pname
        # Check longest title match first so "YouTube Music" beats "YouTube"
        linked_titles.sort(key=lambda x: len(x[0]), reverse=True)
        self._linked_rules_cache = (linked_exes, linked_titles)
        self._linked_rules_dirty = False
        return self._linked_rules_cache

    def _get_foreground_window_info(self, need_title: bool = False) -> tuple[str, str]:
        try:
            hwnd = ctypes.windll.user32.GetForegroundWindow()
            if not hwnd:
                return "", ""
            pid = wintypes.DWORD(0)
            ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            pid_val = int(pid.value)
            if not pid_val:
                exe = ""
            elif pid_val == self._last_fg_pid:
                exe = self._last_fg_exe
            else:
                exe = psutil.Process(pid_val).name().lower()
                self._last_fg_pid = pid_val
                self._last_fg_exe = exe
            title = ""
            if need_title and exe in self._BROWSER_EXES:
                buf = ctypes.create_unicode_buffer(512)
                ctypes.windll.user32.GetWindowTextW(hwnd, buf, 512)
                title = (buf.value or "").strip().lower()
            return exe, title
        except Exception:
            self._last_fg_pid = 0
            self._last_fg_exe = ""
            return "", ""

    def _poll_foreground_app_profile(self) -> None:
        if not self.cfg.app_auto_switch:
            return
        linked_exes, linked_titles = self._rebuild_linked_rules()
        if not linked_exes and not linked_titles:
            return

        fg_exe, fg_title = self._get_foreground_window_info(need_title=bool(linked_titles))
        if not fg_exe and not fg_title:
            return

        matched_profile = linked_exes.get(fg_exe)
        if not matched_profile and linked_titles and fg_title and fg_exe in self._BROWSER_EXES:
            for title_key, pname in linked_titles:
                if title_key in fg_title:
                    matched_profile = pname
                    break
        if matched_profile:
            if self.cfg.active_profile != matched_profile:
                if self._pre_auto_profile is None:
                    self._pre_auto_profile = self.cfg.active_profile
                self._auto_switched_to = matched_profile
                self.select_profile_external(matched_profile)
        elif self._auto_switched_to and self.cfg.active_profile == self._auto_switched_to:
            restore = self._pre_auto_profile
            self._auto_switched_to = None
            self._pre_auto_profile = None
            if restore and restore in self.cfg.profiles:
                self.select_profile_external(restore)

    def _build_tutorial_dialog(self) -> QDialog:
        """Build a step-by-step interactive onboarding tutorial dialog for new users."""
        steps = [
            (
                "1. Welcome to Aura Studio",
                "Profiles & App Linking",
                "Use the left sidebar to switch between lighting profiles (Default, Gaming, Chill, Cinema, Thermals, Focus).\n\n"
                "You can create (+), rename, delete, or click Apps to link installed Start Menu apps and games for automatic profile switching.",
            ),
            (
                "2. Lighting Modes & Controls",
                "Customize Your Keyboard",
                "Pick from 10 lighting modes in the sidebar - including Rainbow Wave, Music Rhythm, Wallpaper Sync, Screen Ambilight, System Health, and Keystroke Reactive.\n\n"
                "Adjust Brightness, Effect Speed, Colors, and Mode Type in the bottom panel.",
            ),
            (
                "3. Live Preview & Lock Indicators",
                "Real-Time Visual Feedback",
                "The center keyboard preview matches your detected keyboard size and updates live with your effects.\n\n"
                "In Static mode, click individual keys to paint custom colors. Green dots on CAPS and NUM always show when Caps Lock or Num Lock is active.",
            ),
            (
                "4. System Tray & Hardware Keys",
                "Quick Everyday Control",
                "Closing the window minimizes Aura Studio to your Windows system tray, where you can turn lights on/off, adjust brightness, or switch profiles anytime.\n\n"
                "Pressing your keyboard's Fn brightness keys keeps the slider in sync automatically.",
            ),
            (
                "5. Settings, Backup & Support",
                "Devices, Updates & Diagnostics",
                "Click the gear icon in the top-right to manage connected keyboards, install exact-match add-ons, set refresh rate, or import/export full backups of all settings and profiles.\n\n"
                "New updates download automatically in the background (the gear turns green when ready). If a keyboard isn't detected, use Copy Diagnostics.",
            ),
        ]

        dlg = LiquidGlassDialog(self, title="Welcome Tutorial - Aura Studio")
        dlg.setMinimumSize(520, 345)

        lay = dlg.body_layout
        lay.setSpacing(12)

        page_wrap = QWidget()
        page_wrap.setObjectName("TransparentPane")
        pw_lay = QVBoxLayout(page_wrap)
        pw_lay.setContentsMargins(0, 0, 0, 0)
        pw_lay.setSpacing(12)

        hdr_row = QHBoxLayout()
        hdr_row.setSpacing(12)
        logo = QLabel()
        logo.setFixedSize(40, 40)
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setPixmap(create_aura_logo_pixmap(38))
        hdr_row.addWidget(logo, 0, Qt.AlignmentFlag.AlignVCenter)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title_lbl = QLabel()
        title_lbl.setObjectName("Title")
        title_lbl.setStyleSheet("font-size: 16px; font-weight: 700; color: #F8FAFC;")
        sub_lbl = QLabel()
        sub_lbl.setObjectName("Subtitle")
        title_col.addWidget(title_lbl)
        title_col.addWidget(sub_lbl)
        hdr_row.addLayout(title_col, 1)

        step_badge = QLabel()
        step_badge.setObjectName("ValueBadge")
        step_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hdr_row.addWidget(step_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        pw_lay.addLayout(hdr_row)

        card = QFrame()
        card.setObjectName("SubCard")
        c_lay = QVBoxLayout(card)
        c_lay.setContentsMargins(16, 14, 16, 14)
        body_lbl = QLabel()
        body_lbl.setWordWrap(True)
        body_lbl.setStyleSheet("color: #DCE4F2; font-size: 12.5px;")
        c_lay.addWidget(body_lbl)
        pw_lay.addWidget(card, 1)
        lay.addWidget(page_wrap, 1)

        foot = QHBoxLayout()
        foot.setSpacing(8)
        skip_btn = QPushButton("Skip Tutorial")
        skip_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        skip_btn.clicked.connect(dlg.reject)
        back_btn = QPushButton("Back")
        back_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        next_btn = QPushButton("Next")
        next_btn.setObjectName("AccentBtn")
        next_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        foot.addWidget(skip_btn)
        foot.addStretch()
        foot.addWidget(back_btn)
        foot.addWidget(next_btn)
        lay.addLayout(foot)

        idx_state = [0]

        def _render() -> None:
            i = idx_state[0]
            t, s, b = steps[i]
            title_lbl.setText(t)
            sub_lbl.setText(s)
            body_lbl.setText(b)
            step_badge.setText(f"{i + 1} / {len(steps)}")
            back_btn.setVisible(i > 0)
            next_btn.setText("Finish" if i == len(steps) - 1 else "Next")

        def _on_back() -> None:
            if idx_state[0] > 0:
                idx_state[0] -= 1
                slide_transition_widget(page_wrap, _render, direction=-1, duration_ms=240)

        def _on_next() -> None:
            if idx_state[0] < len(steps) - 1:
                idx_state[0] += 1
                slide_transition_widget(page_wrap, _render, direction=1, duration_ms=240)
            else:
                dlg.accept()

        back_btn.clicked.connect(_on_back)
        next_btn.clicked.connect(_on_next)
        _render()
        return dlg

    def _check_first_run_tip(self) -> None:
        if self.isHidden() or self.cfg.first_run_done or self.isMinimized():
            return
        if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            return
        self.cfg.first_run_done = True
        save_config(self.cfg)
        dlg = self._build_tutorial_dialog()
        dlg.exec()

    def _apply_synced_brightness(self, level: int, push_to_hardware: bool = False) -> None:
        level = max(0, min(3, int(level)))
        if level == int(self.active_profile.brightness):
            return
        was_off = int(self.active_profile.brightness) == 0
        self.controller.sync_brightness_cache(level)
        self.active_profile.brightness = level
        if level > 0:
            self._last_nonzero_brightness = level
            if was_off:
                self.engine._last_time = time.monotonic()
        self._last_hw_zone_bright = None
        self._last_hw_per_key_map = None
        self.brightness_slider.blockSignals(True)
        self.brightness_slider.setValue(level)
        self.brightness_slider.blockSignals(False)
        self.brightness_val_lbl.setText(BRIGHTNESS_LABELS[level])
        if push_to_hardware:
            self.controller.set_brightness(level)
        self._schedule_save()
        self._notify_tray_state()
        self._wake_effect_loop(run_now=True)

    def _poll_hardware_brightness(self) -> None:
        if not self._screen_on and self.cfg.follow_screen_power:
            return
        if (time.monotonic() - self._last_ui_brightness_ts) < 0.65:
            return
        hw_lvl = self.controller.get_hardware_brightness()
        if hw_lvl is None:
            return
        self._apply_synced_brightness(hw_lvl)

    def _on_brightness_changed(self, val: int) -> None:
        val = max(0, min(3, int(val)))
        was_off = int(self.active_profile.brightness) == 0
        self._last_ui_brightness_ts = time.monotonic()
        if val > 0:
            self._last_nonzero_brightness = val
            if was_off:
                self.engine._last_time = time.monotonic()
        self.active_profile.brightness = val
        self._last_hw_zone_bright = None
        self._last_hw_per_key_map = None
        self.brightness_val_lbl.setText(BRIGHTNESS_LABELS[val])
        self.controller.set_brightness(val)
        self._schedule_save()
        self._notify_tray_state()
        self._wake_effect_loop(run_now=True)

    def set_brightness_external(self, val: int) -> None:
        self.brightness_slider.setValue(val)

    def toggle_lights_external(self) -> None:
        if int(self.active_profile.brightness) > 0:
            self._last_nonzero_brightness = int(self.active_profile.brightness)
            self.brightness_slider.setValue(0)
        else:
            self.brightness_slider.setValue(max(1, self._last_nonzero_brightness))

    def _on_speed_changed(self, val: int) -> None:
        self.active_profile.speed = val
        self.speed_val_lbl.setText(f"{val}%")
        self._schedule_save()

    def _on_music_style_changed(self, style: str) -> None:
        self.active_profile.music_style = style
        self._schedule_save()

    def _on_mode_style_changed(self, style: str) -> None:
        if not style:
            return
        self.active_profile.set_mode_style(self.active_profile.mode, style)
        self._update_mode_control_visibility(self.active_profile.mode)
        self._schedule_save()
        self._wake_effect_loop(run_now=True)

    def _on_music_palette_changed(self, palette: str) -> None:
        self.active_profile.music_palette = palette
        self._schedule_save()

    def _on_sens_changed(self, val: int) -> None:
        self.active_profile.music_sensitivity = val / 100.0
        self._schedule_save()

    def _on_health_changed(self, src: str) -> None:
        self.active_profile.health_source = src
        self._schedule_save()

    def _on_ambilight_changed(self, val: int) -> None:
        self.active_profile.ambilight_smoothing = val / 100.0
        self._schedule_save()

    def _on_reactive_changed(self, val: int) -> None:
        self.active_profile.reactive_decay_ms = val
        self.reactive_val_lbl.setText(f"{val}ms")
        self._schedule_save()

    def _on_relaunch_admin(self) -> None:
        if relaunch_as_admin():
            self.force_quit()

    def force_quit(self) -> None:
        self._force_quit = True
        self.close()

    def eventFilter(self, watched, event) -> bool:
        if watched is getattr(self, "_mode_container", None) and event.type() in (
            QEvent.Type.Resize,
            QEvent.Type.LayoutRequest,
        ):
            self._mode_pill.sync_to_target()
        return super().eventFilter(watched, event)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._win32_icon_applied:
            self._win32_icon_applied = True
            self._apply_win32_taskbar_icon()
        if hasattr(self, "_mode_pill"):
            self._mode_pill.sync_to_target()
            QTimer.singleShot(0, self._mode_pill.sync_to_target)
        self._sync_background_timers()
        self._wake_effect_loop()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self._sync_background_timers()
        self._sync_timer_interval()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            self._sync_background_timers()
            self._wake_effect_loop()

    def _apply_win32_taskbar_icon(self) -> None:
        """Explicitly set Win32 WM_SETICON & class icon with proper 64-bit handles."""
        try:
            hwnd = wintypes.HWND(int(self.winId()))
            user32 = ctypes.windll.user32
            shell32 = ctypes.windll.shell32

            user32.LoadImageW.argtypes = [
                wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
                ctypes.c_int, ctypes.c_int, wintypes.UINT,
            ]
            user32.LoadImageW.restype = wintypes.HICON

            shell32.ExtractIconW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT]
            shell32.ExtractIconW.restype = wintypes.HICON

            user32.SendMessageW.argtypes = [
                wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
            ]
            user32.SendMessageW.restype = ctypes.c_ssize_t

            set_cls_ptr = getattr(user32, "SetClassLongPtrW", user32.SetClassLongW)
            set_cls_ptr.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
            set_cls_ptr.restype = ctypes.c_ssize_t

            ico_candidates = [
                Path(getattr(sys, "_MEIPASS", "")) / "aura_studio.ico",
                Path(sys.executable).resolve().parent / "aura_studio.ico",
                Path(__file__).resolve().parent.parent.parent / "win software" / "assets" / "aura_studio.ico",
            ]
            hicon_big = None
            hicon_small = None
            for p in ico_candidates:
                if p.is_file():
                    hicon_big = user32.LoadImageW(None, str(p), 1, 48, 48, 0x00000010)
                    hicon_small = user32.LoadImageW(None, str(p), 1, 16, 16, 0x00000010)
                    if hicon_big or hicon_small:
                        break
            if not hicon_big and getattr(sys, "frozen", False):
                hicon_big = shell32.ExtractIconW(None, sys.executable, 0)
                hicon_small = hicon_big

            self._hicon_big = hicon_big
            self._hicon_small = hicon_small
            if hicon_big:
                set_cls_ptr(hwnd, -14, int(hicon_big))  # GCLP_HICON
                user32.SendMessageW(hwnd, 0x0080, 1, int(hicon_big))  # WM_SETICON, ICON_BIG
            if hicon_small:
                set_cls_ptr(hwnd, -34, int(hicon_small))  # GCLP_HICONSM
                user32.SendMessageW(hwnd, 0x0080, 0, int(hicon_small))  # WM_SETICON, ICON_SMALL
        except Exception:
            pass

    @staticmethod
    def _disable_windows_power_throttling() -> None:
        """Prevent Windows 11 EcoQoS from throttling background keyboard sync while screen is on."""
        try:
            class _POWER_THROTTLING_STATE(ctypes.Structure):
                _fields_ = [
                    ("Version", wintypes.ULONG),
                    ("ControlMask", wintypes.ULONG),
                    ("StateMask", wintypes.ULONG),
                ]

            state = _POWER_THROTTLING_STATE(Version=1, ControlMask=0x1, StateMask=0x0)
            handle = ctypes.windll.kernel32.GetCurrentProcess()
            ctypes.windll.kernel32.SetProcessInformation(
                handle, 4, ctypes.byref(state), ctypes.sizeof(state)
            )
        except Exception:
            pass

    def _register_display_power_notification(self) -> None:
        """Subscribe to GUID_CONSOLE_DISPLAY_STATE so syncing runs whenever the screen is on."""
        try:
            class _GUID(ctypes.Structure):
                _fields_ = [
                    ("Data1", wintypes.ULONG),
                    ("Data2", wintypes.USHORT),
                    ("Data3", wintypes.USHORT),
                    ("Data4", ctypes.c_ubyte * 8),
                ]

            guid = _GUID(
                0x6FE69556, 0x704A, 0x47A0,
                (ctypes.c_ubyte * 8)(0x8F, 0x24, 0xC2, 0x8D, 0x93, 0x6F, 0xDA, 0x47),
            )
            reg = ctypes.windll.user32.RegisterPowerSettingNotification
            reg.argtypes = [wintypes.HWND, ctypes.POINTER(_GUID), wintypes.DWORD]
            reg.restype = wintypes.HANDLE
            self._power_notify_handle = reg(
                wintypes.HWND(int(self.winId())), ctypes.byref(guid), 0
            )
        except Exception:
            self._power_notify_handle = None

    def _register_hid_consumer_raw_input(self) -> None:
        """Listen for standard HID Consumer Control keyboard brightness hotkeys across all brands."""
        try:
            class _RAWINPUTDEVICE(ctypes.Structure):
                _fields_ = [
                    ("usUsagePage", wintypes.USHORT),
                    ("usUsage", wintypes.USHORT),
                    ("dwFlags", wintypes.DWORD),
                    ("hwndTarget", wintypes.HWND),
                ]

            rid = _RAWINPUTDEVICE(0x0C, 0x01, 0x00000100, wintypes.HWND(int(self.winId())))
            ctypes.windll.user32.RegisterRawInputDevices(
                ctypes.byref(rid), 1, ctypes.sizeof(_RAWINPUTDEVICE)
            )
        except Exception:
            pass

    def _handle_raw_input_hid(self, lparam: int) -> None:
        """Decode Consumer Control (0x0C) keyboard brightness keys (0x0079/0x007A/0x007C)."""
        now = time.monotonic()
        if (now - self._last_hid_bright_event_ts) < 0.12:
            return
        try:
            user32 = ctypes.windll.user32
            hid_dll = ctypes.windll.hid

            class _RAWINPUTHEADER(ctypes.Structure):
                _fields_ = [
                    ("dwType", wintypes.DWORD),
                    ("dwSize", wintypes.DWORD),
                    ("hDevice", wintypes.HANDLE),
                    ("wParam", wintypes.WPARAM),
                ]

            hdr_size = ctypes.sizeof(_RAWINPUTHEADER)
            buf_size = wintypes.UINT(0)
            user32.GetRawInputData(
                wintypes.HANDLE(lparam), 0x10000003, None, ctypes.byref(buf_size), hdr_size
            )
            if buf_size.value <= hdr_size + 8 or buf_size.value > 4096:
                return
            raw_buf = (ctypes.c_ubyte * buf_size.value)()
            got = user32.GetRawInputData(
                wintypes.HANDLE(lparam), 0x10000003, raw_buf, ctypes.byref(buf_size), hdr_size
            )
            if got == 0xFFFFFFFF:
                return
            hdr = ctypes.cast(raw_buf, ctypes.POINTER(_RAWINPUTHEADER)).contents
            if hdr.dwType != 2 or not hdr.hDevice:  # RIM_TYPEHID
                return

            hdev = int(hdr.hDevice)
            preparsed = self._hid_preparsed_cache.get(hdev)
            if preparsed is None:
                pp_size = wintypes.UINT(0)
                user32.GetRawInputDeviceInfoW(
                    hdr.hDevice, 0x20000005, None, ctypes.byref(pp_size)
                )
                if pp_size.value <= 0 or pp_size.value > 65536:
                    return
                pp_buf = (ctypes.c_ubyte * pp_size.value)()
                if user32.GetRawInputDeviceInfoW(
                    hdr.hDevice, 0x20000005, pp_buf, ctypes.byref(pp_size)
                ) == 0xFFFFFFFF:
                    return
                preparsed = bytes(pp_buf)
                self._hid_preparsed_cache[hdev] = preparsed

            dw_size_hid, dw_count = struct.unpack_from("<II", bytes(raw_buf), hdr_size)
            report_off = hdr_size + 8
            if dw_size_hid <= 0 or dw_count <= 0 or report_off + dw_size_hid > buf_size.value:
                return

            report_bytes = bytes(raw_buf[report_off : report_off + dw_size_hid])
            usages = (wintypes.USHORT * 16)()
            usage_len = wintypes.ULONG(16)
            status = hid_dll.HidP_GetUsages(
                0,
                0x0C,
                0,
                usages,
                ctypes.byref(usage_len),
                ctypes.c_char_p(preparsed),
                ctypes.c_char_p(report_bytes),
                len(report_bytes),
            )
            if status != 0x00110000 or usage_len.value == 0:
                return

            active_usages = {int(usages[i]) for i in range(min(16, int(usage_len.value)))}
            # 0x0079: Keyboard Brightness Up, 0x007A: Down, 0x007C: Toggle
            if not (active_usages & {0x0079, 0x007A, 0x007C}):
                return

            # Skip Consumer Control stepping only if built-in hardware already reports its own exact level
            # and we are targeting built-in only; external keyboards should always step smoothly.
            if self.controller.device_target == "builtin" and self.controller.asus.get_brightness() is not None:
                return

            cur = int(self.active_profile.brightness)
            if 0x0079 in active_usages:
                nxt = min(3, cur + 1)
            elif 0x007A in active_usages:
                nxt = max(0, cur - 1)
            else:
                nxt = (cur + 1) % 4
            self._last_hid_bright_event_ts = now
            self._apply_synced_brightness(nxt, push_to_hardware=True)
        except Exception:
            pass

    def ensure_screen_sync_active(self) -> None:
        """Restore keyboard syncing immediately if follow_screen_power is disabled."""
        if not self._screen_on:
            self._screen_on = True
            self.controller.set_brightness(self.active_profile.brightness)

    def nativeEvent(self, event_type, message):
        try:
            if event_type in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
                msg = ctypes.cast(int(message), ctypes.POINTER(wintypes.MSG)).contents
                if msg.message == 0x00FF:  # WM_INPUT
                    self._handle_raw_input_hid(int(msg.lParam))
                elif msg.message == 0x0219:  # WM_DEVICECHANGE
                    wp = int(msg.wParam)
                    if wp in (0x8000, 0x8004, 0x0007):
                        QTimer.singleShot(450, lambda: self._trigger_hardware_discovery(force_rescan=True))
                elif msg.message == 0x0218:  # WM_POWERBROADCAST
                    wp = int(msg.wParam)
                    if wp == 0x8013:  # PBT_POWERSETTINGCHANGE
                        data_ptr = ctypes.cast(msg.lParam + 20, ctypes.POINTER(wintypes.DWORD))
                        display_state = int(data_ptr.contents.value)
                        screen_now_on = display_state != 0
                        self._handle_power_state_change(screen_now_on)
                    elif wp == 0x0004:  # PBT_APMSUSPEND (system going to sleep)
                        self._handle_power_state_change(False)
                    elif wp in (0x0007, 0x0012):  # PBT_APMRESUMESUSPEND / PBT_APMRESUMEAUTOMATIC
                        self._handle_power_state_change(True)
        except Exception:
            pass
        return super().nativeEvent(event_type, message)

    def _handle_power_state_change(self, awake: bool) -> None:
        if not self.cfg.follow_screen_power:
            self.ensure_screen_sync_active()
            return
        if awake != self._screen_on:
            self._screen_on = awake
            if not awake:
                self.controller.set_brightness(0)
                self.controller.submit_frame((0, 0, 0), brightness=0)
            else:
                self.controller.set_brightness(self.active_profile.brightness)
                self._wake_effect_loop(run_now=True)

    def closeEvent(self, event) -> None:
        if self.cfg.minimize_to_tray and not self._force_quit:
            event.ignore()
            self.hide()
            return
        if self._power_notify_handle:
            try:
                ctypes.windll.user32.UnregisterPowerSettingNotification(self._power_notify_handle)
            except Exception:
                pass
            self._power_notify_handle = None
        self._timer.stop()
        self._discovery_timer.stop()
        self._hw_brightness_timer.stop()
        self._update_check_timer.stop()
        self._app_switch_timer.stop()
        self._save_timer.stop()
        self._save_dirty = False
        self.engine.stop_sensors()
        self.controller.close()
        save_config(self.cfg)
        event.accept()
        if self._on_exit_requested:
            self._on_exit_requested()
        else:
            app = QApplication.instance()
            if app is not None:
                app.quit()
