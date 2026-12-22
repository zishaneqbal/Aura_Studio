"""Modern Liquid Glass main dashboard window for Aura Studio."""

import ctypes
import ctypes.wintypes as wintypes
import math
import struct
import sys
import threading
import time
from pathlib import Path
from collections.abc import Callable

import psutil

from PySide6.QtCore import QPointF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap, QRadialGradient
from PySide6.QtWidgets import (
    QApplication,
    QColorDialog,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QLabel,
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
    OpticalSlider,
    apply_expo_reveal,
    build_glass_message_dialog,
    create_aura_logo_icon,
    create_aura_logo_pixmap,
    create_gear_icon,
    get_aura_qss,
    prompt_glass_text,
    show_glass_message,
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

    def set_accent(self, rgb: tuple[int, int, int], brightness: float = 1.0) -> None:
        self._accent = rgb
        self._brightness = max(0.0, min(1.0, float(brightness)))

    def _render_lowres(self) -> QPixmap:
        bw, bh = 96, 60
        pm = QPixmap(bw, bh)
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
        self._last_hw_frame_sig: tuple | None = None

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
        self._trigger_hardware_discovery()

        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._on_tick)
        self._sync_timer_interval()
        self._timer.start()

        self._disable_windows_power_throttling()
        self._register_display_power_notification()
        self._register_hid_consumer_raw_input()

        # Auto-detect external keyboards when plugged in or removed
        self._discovery_timer = QTimer(self)
        self._discovery_timer.timeout.connect(self._trigger_hardware_discovery)
        self._discovery_timer.start(3000)

        # Sync UI brightness slider when hardware brightness buttons (Fn+F2/F3) are pressed
        self._hw_brightness_timer = QTimer(self)
        self._hw_brightness_timer.timeout.connect(self._poll_hardware_brightness)
        self._hw_brightness_timer.start(350)

        # Periodic GitHub update check (5s after startup + every 4 hours)
        self._update_check_timer = QTimer(self)
        self._update_check_timer.timeout.connect(self._trigger_update_check)
        self._update_check_timer.start(4 * 60 * 60 * 1000)
        QTimer.singleShot(5000, self._trigger_update_check)

        QTimer.singleShot(450, self._check_release_notes_popup)
        apply_expo_reveal(self, duration_ms=900)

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

        prof_btns = QHBoxLayout()
        prof_btns.setSpacing(4)
        self.del_profile_btn: QPushButton | None = None
        for txt, tip, slot, obj in [
            ("+", "New profile", self._on_add_profile, None),
            ("Dup", "Duplicate profile", self._on_duplicate_profile, None),
            ("Ren", "Rename profile", self._on_rename_profile, None),
            ("Del", "Delete profile", self._on_delete_profile, "DangerBtn"),
        ]:
            b = QPushButton(txt)
            b.setToolTip(tip)
            b.setFixedHeight(28)
            b.setStyleSheet("padding: 0px 8px; font-size: 11px; border-radius: 14px;")
            if obj:
                b.setObjectName(obj)
            b.clicked.connect(slot)
            if txt == "Del":
                self.del_profile_btn = b
            prof_btns.addWidget(b)
        side_lay.addLayout(prof_btns)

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
        mode_lay = QVBoxLayout(mode_container)
        mode_lay.setContentsMargins(0, 0, 2, 0)
        mode_lay.setSpacing(6)

        for mode in DEFAULT_MODES:
            btn = QPushButton(mode)
            btn.setObjectName("ModeBtn")
            btn.setCheckable(True)
            btn.setFixedHeight(34)
            btn.clicked.connect(lambda checked=False, m=mode: self._on_mode_selected(m))
            self._mode_buttons[mode] = btn
            mode_lay.addWidget(btn)

        mode_lay.addStretch()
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

    def _load_profile_into_ui(self, p: Profile) -> None:
        self.profile_combo.blockSignals(True)
        self.profile_combo.setCurrentText(p.name)
        self.profile_combo.blockSignals(False)

        for m, btn in self._mode_buttons.items():
            btn.setChecked(m == p.mode)

        self._update_mode_control_visibility(p.mode)

        self.keyboard_widget.set_editable(p.mode == "Static")
        self.clear_perkey_btn.setVisible(p.mode == "Static")
        self._update_preview_hint()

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

            if force or changed or not self.controller.get_direct_hid_devices() or (self._hw_poll_cycle % 3 == 0):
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
        notes = RELEASE_NOTES.get(APP_VERSION)
        self.cfg.last_seen_version = APP_VERSION
        save_config(self.cfg)
        if not notes:
            return

        dlg = QDialog(self)
        dlg.setWindowTitle(f"What's New in Aura Studio v{APP_VERSION}")
        dlg.setWindowIcon(create_aura_logo_icon(32))
        dlg.setMinimumWidth(480)
        dlg.setStyleSheet(get_aura_qss())

        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(20, 18, 20, 16)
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

    # --- Effect Tick ---

    def _on_tick(self) -> None:
        if not self._screen_on:
            return
        p = self.active_profile
        frame = self.engine.compute_frame(p)

        # Skip UI rendering when hidden or minimized to save CPU/GPU power
        if not self.isHidden() and not self.isMinimized():
            now = time.monotonic()
            # Adaptive battery-aware refresh: cap to ~25 FPS on battery to save power
            if (now - self._last_power_check) >= 5.0:
                self._last_power_check = now
                try:
                    batt = psutil.sensors_battery()
                    on_bat = bool(batt and not batt.power_plugged)
                    if on_bat != self._on_battery:
                        self._on_battery = on_bat
                        self._sync_timer_interval()
                except Exception:
                    pass

            backdrop_interval = 0.10 if self._on_battery else 0.055
            if (now - self._last_backdrop_tick) >= backdrop_interval:
                self._last_backdrop_tick = now
                self._backdrop.set_accent(frame.zone_color, frame.brightness)
                self._backdrop.update()

            self.keyboard_widget.update_colors(
                frame.zone_color, frame.per_key_map, brightness=frame.brightness
            )

            if p.mode == "Music Rhythm" and frame.audio:
                for bar, val in zip(self._audio_bars, frame.audio.bands):
                    pct = int(min(100, val * 100))
                    if bar.value() != pct:
                        bar.setValue(pct)

            if p.mode == "System Health" and frame.stats:
                st = frame.stats
                plug = "AC" if st.power_plugged else "Bat"
                stats_txt = (
                    f"CPU: {st.cpu_percent:.0f}%  |  GPU: {st.gpu_temp}°C ({st.gpu_load}%)  |  {plug}: {st.battery_percent}%"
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
        pk_sig = tuple(sorted(frame.per_key_map.items())) if has_external else ()
        hw_sig = (frame.zone_color, p.brightness, pk_sig)
        if hw_sig != self._last_hw_frame_sig:
            self._last_hw_frame_sig = hw_sig
            flat = self.engine.frame_to_flat_list(frame) if has_external else None
            self.controller.submit_frame(
                frame.zone_color,
                per_key_colors=flat,
                per_key_map=frame.per_key_map if has_external else None,
                brightness=p.brightness,
            )

    # --- Slots ---

    def _on_open_settings(self) -> None:
        dlg = SettingsDialog(
            config=self.cfg,
            controller=self.controller,
            on_status_changed=self._refresh_status_label,
            on_fps_changed=self._update_fps,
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

    def _sync_timer_interval(self) -> None:
        if not hasattr(self, "_timer"):
            return
        mode = self.active_profile.mode
        base_ms = max(6, int(1000 / max(10, self.cfg.fps_limit)))
        if mode == "Static":
            ms = 100 if self._on_battery else 65
        elif mode in ("System Health", "Wallpaper Sync"):
            ms = 55 if self._on_battery else 35
        else:
            ms = max(40, base_ms) if self._on_battery else base_ms
        self._timer.setInterval(ms)

    def _update_fps(self, fps: int) -> None:
        self._sync_timer_interval()

    def _on_mode_selected(self, mode: str) -> None:
        self.active_profile.mode = mode
        save_config(self.cfg)
        self._last_hw_frame_sig = None
        self._load_profile_into_ui(self.active_profile)
        self._sync_timer_interval()
        QTimer.singleShot(0, self._on_tick)

    def _on_profile_changed(self, name: str) -> None:
        if name in self.cfg.profiles:
            self.cfg.active_profile = name
            save_config(self.cfg)
            self._load_profile_into_ui(self.active_profile)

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
        save_config(self.cfg)
        self._rebuild_profile_combo()
        self._load_profile_into_ui(self.active_profile)

    def _on_duplicate_profile(self) -> None:
        cur = self.active_profile
        base = f"{cur.name} Copy"
        name = base
        idx = 2
        while name in self.cfg.profiles:
            name = f"{base} {idx}"
            idx += 1
        self.cfg.profiles[name] = Profile(
            name=name,
            mode=cur.mode,
            color=list(cur.color),
            secondary_color=list(cur.secondary_color),
            brightness=cur.brightness,
            speed=cur.speed,
            music_style=cur.music_style,
            music_sensitivity=cur.music_sensitivity,
            ambilight_smoothing=cur.ambilight_smoothing,
            health_source=cur.health_source,
            reactive_decay_ms=cur.reactive_decay_ms,
            per_key_colors={k: list(v) for k, v in cur.per_key_colors.items()},
        )
        self.cfg.active_profile = name
        save_config(self.cfg)
        self._rebuild_profile_combo()
        self._load_profile_into_ui(self.active_profile)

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
        save_config(self.cfg)
        self._rebuild_profile_combo()
        self._load_profile_into_ui(self.active_profile)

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
        save_config(self.cfg)
        self._rebuild_profile_combo()
        self._load_profile_into_ui(self.active_profile)

    def _apply_preset_color(self, rgb: list[int]) -> None:
        self.active_profile.color = list(rgb)
        pri_lbl, _ = MODE_COLOR_LABELS.get(self.active_profile.mode, ("Primary", "Secondary"))
        self._update_color_button(self.primary_btn, rgb, pri_lbl)
        self._rebuild_profile_combo()
        save_config(self.cfg)

    def _pick_color(self, is_primary: bool) -> None:
        cur = self.active_profile.color if is_primary else self.active_profile.secondary_color
        dlg = QColorDialog(QColor(cur[0], cur[1], cur[2]), self)
        dlg.setWindowTitle("Pick RGB Color")
        dlg.setOption(QColorDialog.ColorDialogOption.DontUseNativeDialog, True)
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
                    self.active_profile.color = rgb
                    self._update_color_button(self.primary_btn, rgb, pri_lbl)
                    self._rebuild_profile_combo()
                else:
                    self.active_profile.secondary_color = rgb
                    self._update_color_button(self.secondary_btn, rgb, sec_lbl)
                save_config(self.cfg)

    def _on_key_painted(self, key_name: str) -> None:
        p = self.active_profile
        p.per_key_colors[key_name] = list(p.color)
        save_config(self.cfg)

    def _on_clear_perkey(self) -> None:
        self.active_profile.per_key_colors.clear()
        save_config(self.cfg)

    def _apply_synced_brightness(self, level: int, push_to_hardware: bool = False) -> None:
        level = max(0, min(3, int(level)))
        if level == int(self.active_profile.brightness):
            return
        self.controller.sync_brightness_cache(level)
        self.active_profile.brightness = level
        self.brightness_slider.blockSignals(True)
        self.brightness_slider.setValue(level)
        self.brightness_slider.blockSignals(False)
        self.brightness_val_lbl.setText(BRIGHTNESS_LABELS[level])
        if push_to_hardware:
            self.controller.set_brightness(level)
        save_config(self.cfg)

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
        self._last_ui_brightness_ts = time.monotonic()
        self.active_profile.brightness = val
        self.brightness_val_lbl.setText(BRIGHTNESS_LABELS[val])
        self.controller.set_brightness(val)
        save_config(self.cfg)

    def set_brightness_external(self, val: int) -> None:
        self.brightness_slider.setValue(val)

    def _on_speed_changed(self, val: int) -> None:
        self.active_profile.speed = val
        self.speed_val_lbl.setText(f"{val}%")
        save_config(self.cfg)

    def _on_music_style_changed(self, style: str) -> None:
        self.active_profile.music_style = style
        save_config(self.cfg)

    def _on_mode_style_changed(self, style: str) -> None:
        if not style:
            return
        self.active_profile.set_mode_style(self.active_profile.mode, style)
        self._update_mode_control_visibility(self.active_profile.mode)
        save_config(self.cfg)

    def _on_music_palette_changed(self, palette: str) -> None:
        self.active_profile.music_palette = palette
        save_config(self.cfg)

    def _on_sens_changed(self, val: int) -> None:
        self.active_profile.music_sensitivity = val / 100.0
        save_config(self.cfg)

    def _on_health_changed(self, src: str) -> None:
        self.active_profile.health_source = src
        save_config(self.cfg)

    def _on_ambilight_changed(self, val: int) -> None:
        self.active_profile.ambilight_smoothing = val / 100.0
        save_config(self.cfg)

    def _on_reactive_changed(self, val: int) -> None:
        self.active_profile.reactive_decay_ms = val
        self.reactive_val_lbl.setText(f"{val}ms")
        save_config(self.cfg)

    def _on_relaunch_admin(self) -> None:
        if relaunch_as_admin():
            self.force_quit()

    def force_quit(self) -> None:
        self._force_quit = True
        self.close()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._win32_icon_applied:
            self._win32_icon_applied = True
            self._apply_win32_taskbar_icon()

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
