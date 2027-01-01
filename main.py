"""Entry point for Aura Studio."""

import ctypes
import signal
import sys
import threading

from PySide6.QtWidgets import QApplication

from aura_studio.config import load_config
from aura_studio.effects import EffectEngine
from aura_studio.hardware import RGBController
from aura_studio.ui import AuraTrayIcon, MainWindow
from aura_studio.ui.theme import create_aura_logo_icon
from aura_studio.updater import cleanup_update_artifacts


def main() -> int:
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("AuraStudio.RGBController.2")
    except Exception:
        pass

    signal.signal(signal.SIGINT, signal.SIG_DFL)
    app = QApplication(sys.argv)
    app.setApplicationName("Aura Studio")
    app.setWindowIcon(create_aura_logo_icon())
    app.setQuitOnLastWindowClosed(False)

    cfg = load_config()
    controller = RGBController()
    engine = EffectEngine()
    engine.start_sensors()

    tray_holder: list[AuraTrayIcon] = []

    def _sync_tray_profiles(names: list[str]) -> None:
        if tray_holder:
            tray_holder[0].update_state(
                profiles=names,
                active_profile=cfg.active_profile,
                brightness=window.active_profile.brightness,
                mode=window.active_profile.mode,
            )

    def _sync_tray_state() -> None:
        if tray_holder:
            tray_holder[0].update_state(
                profiles=list(cfg.profiles.keys()),
                active_profile=cfg.active_profile,
                brightness=window.active_profile.brightness,
                mode=window.active_profile.mode,
            )

    def _quit_app() -> None:
        if tray_holder:
            tray_holder[0].hide()
        app.quit()

    window = MainWindow(
        config=cfg,
        controller=controller,
        engine=engine,
        on_profiles_changed=_sync_tray_profiles,
        on_exit_requested=_quit_app,
    )
    window._on_tray_state_changed = _sync_tray_state

    def _show_window() -> None:
        window.showNormal()
        window.activateWindow()

    def _exit_app() -> None:
        window.force_quit()
        _quit_app()

    tray = AuraTrayIcon(
        profiles=list(cfg.profiles.keys()),
        on_show=_show_window,
        on_select_profile=window.select_profile_external,
        on_set_brightness=window.set_brightness_external,
        on_exit=_exit_app,
        on_toggle_lights=window.toggle_lights_external,
        active_profile=cfg.active_profile,
        brightness=window.active_profile.brightness,
        mode=window.active_profile.mode,
    )
    tray_holder.append(tray)
    tray.show()

    start_min = "--minimized" in sys.argv or cfg.start_minimized
    if not start_min:
        window.show()

    # Clean leftover update installers, temp cache, and old redundant files asynchronously
    threading.Thread(target=cleanup_update_artifacts, daemon=True).start()

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
