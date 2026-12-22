"""System Tray integration for Aura Studio."""

from collections.abc import Callable

from PySide6.QtGui import QAction, QColor, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from .theme import create_aura_logo_icon, get_aura_qss

def create_tray_icon_pixmap(color: QColor = QColor("#00D2FF")) -> QIcon:
    return create_aura_logo_icon(32)

class AuraTrayIcon(QSystemTrayIcon):
    """System tray icon with quick profile, brightness, and exit controls."""

    def __init__(
        self,
        profiles: list[str],
        on_show: Callable[[], None],
        on_select_profile: Callable[[str], None],
        on_set_brightness: Callable[[int], None],
        on_exit: Callable[[], None],
        parent=None,
    ) -> None:
        super().__init__(create_tray_icon_pixmap(), parent)
        self.setToolTip("Aura Studio - Universal RGB Controller")

        self._on_show = on_show
        self._on_select_profile = on_select_profile
        self._on_set_brightness = on_set_brightness
        self._on_exit = on_exit

        self._menu = QMenu()
        self._menu.setStyleSheet(get_aura_qss())
        self.activated.connect(self._on_activated)
        self.rebuild_menu(profiles)
        self.setContextMenu(self._menu)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self._on_show()

    def rebuild_menu(self, profiles: list[str]) -> None:
        self._menu.clear()

        show_act = QAction("Open Aura Studio", self._menu)
        show_act.triggered.connect(self._on_show)
        self._menu.addAction(show_act)
        self._menu.addSeparator()

        prof_menu = self._menu.addMenu("Switch Profile")
        for pname in profiles:
            act = QAction(pname, prof_menu)
            act.triggered.connect(lambda checked=False, n=pname: self._on_select_profile(n))
            prof_menu.addAction(act)

        bright_menu = self._menu.addMenu("Brightness")
        for level, label in [
            (0, "Off"),
            (1, "Low"),
            (2, "Mid"),
            (3, "Full"),
        ]:
            act = QAction(label, bright_menu)
            act.triggered.connect(lambda checked=False, lv=level: self._on_set_brightness(lv))
            bright_menu.addAction(act)

        self._menu.addSeparator()
        exit_act = QAction("Exit", self._menu)
        exit_act.triggered.connect(self._on_exit)
        self._menu.addAction(exit_act)
