"""System Tray integration for Aura Studio."""

from collections.abc import Callable

from PySide6.QtGui import QAction, QColor, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from .theme import create_aura_logo_icon, get_aura_qss

def create_tray_icon_pixmap(color: QColor = QColor("#00D2FF")) -> QIcon:
    return create_aura_logo_icon(32)

class AuraTrayIcon(QSystemTrayIcon):
    """System tray icon with quick profile, brightness, lights toggle, and exit controls."""

    def __init__(
        self,
        profiles: list[str],
        on_show: Callable[[], None],
        on_select_profile: Callable[[str], None],
        on_set_brightness: Callable[[int], None],
        on_exit: Callable[[], None],
        on_toggle_lights: Callable[[], None] | None = None,
        active_profile: str = "",
        brightness: int = 3,
        mode: str = "",
        parent=None,
    ) -> None:
        super().__init__(create_tray_icon_pixmap(), parent)

        self._on_show = on_show
        self._on_select_profile = on_select_profile
        self._on_set_brightness = on_set_brightness
        self._on_exit = on_exit
        self._on_toggle_lights = on_toggle_lights
        self._profiles: list[str] = list(profiles)
        self._active_profile: str = active_profile
        self._brightness: int = max(0, min(3, int(brightness)))
        self._mode: str = mode

        self._menu = QMenu()
        self._menu.setStyleSheet(get_aura_qss())
        self.activated.connect(self._on_activated)
        self.rebuild_menu(profiles, active_profile, brightness, mode)
        self.setContextMenu(self._menu)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self._on_show()

    def _update_tooltip(self) -> None:
        bright_lbl = ("Off", "Low", "Mid", "Full")[self._brightness]
        parts = [self._active_profile or "Default"]
        if self._mode:
            parts.append(self._mode)
        parts.append(bright_lbl)
        self.setToolTip(f"Aura Studio - {' | '.join(parts)}")

    def update_state(
        self,
        profiles: list[str] | None = None,
        active_profile: str | None = None,
        brightness: int | None = None,
        mode: str | None = None,
    ) -> None:
        if profiles is not None:
            self._profiles = list(profiles)
        if active_profile is not None:
            self._active_profile = active_profile
        if brightness is not None:
            self._brightness = max(0, min(3, int(brightness)))
        if mode is not None:
            self._mode = mode
        self.rebuild_menu(self._profiles, self._active_profile, self._brightness, self._mode)

    def rebuild_menu(
        self,
        profiles: list[str],
        active_profile: str | None = None,
        brightness: int | None = None,
        mode: str | None = None,
    ) -> None:
        self._profiles = list(profiles)
        if active_profile is not None:
            self._active_profile = active_profile
        if brightness is not None:
            self._brightness = max(0, min(3, int(brightness)))
        if mode is not None:
            self._mode = mode
        self._update_tooltip()

        self._menu.clear()

        show_act = QAction("Open Aura Studio", self._menu)
        show_act.triggered.connect(self._on_show)
        self._menu.addAction(show_act)

        if self._on_toggle_lights is not None:
            toggle_lbl = "Turn On Lights" if self._brightness <= 0 else "Turn Off Lights"
            toggle_act = QAction(toggle_lbl, self._menu)
            toggle_act.triggered.connect(self._on_toggle_lights)
            self._menu.addAction(toggle_act)

        self._menu.addSeparator()

        prof_menu = self._menu.addMenu("Switch Profile")
        for pname in self._profiles:
            act = QAction(pname, prof_menu)
            act.setCheckable(True)
            act.setChecked(pname == self._active_profile)
            act.triggered.connect(lambda checked=False, n=pname: self._on_select_profile(n))
            prof_menu.addAction(act)

        bright_menu = self._menu.addMenu("Brightness")
        for level, label in (
            (0, "Off"),
            (1, "Low"),
            (2, "Mid"),
            (3, "Full"),
        ):
            act = QAction(label, bright_menu)
            act.setCheckable(True)
            act.setChecked(level == self._brightness)
            act.triggered.connect(lambda checked=False, lv=level: self._on_set_brightness(lv))
            bright_menu.addAction(act)

        self._menu.addSeparator()
        exit_act = QAction("Exit", self._menu)
        exit_act.triggered.connect(self._on_exit)
        self._menu.addAction(exit_act)
