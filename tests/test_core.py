"""Unit tests for Aura Studio core logic and UI smoke test."""

import os
import unittest

from aura_studio.config import MUSIC_PALETTES, AppConfig, Profile, _migrate_profile_v1_to_v2
from aura_studio.effects.engine import EffectEngine, hsv_to_rgb, lerp_rgb, sample_palette
from aura_studio.hardware.asus_acpi import pack_tuf_rgb_args
from aura_studio.hardware.controller import RGBController
from aura_studio.hardware.direct_hid import (
    DirectHidManager,
    _razer_crc,
    _rgb_to_qmk_hs_v,
    build_hydra10_packet,
    detect_transport,
)
from aura_studio.hardware.plugin_manager import parse_signalrgb_js_plugin
from aura_studio.hardware.universal_laptop import UniversalLaptopBackend
from aura_studio.sensors.keyboard_hook import KeystrokeSensor


class TestCore(unittest.TestCase):
    def test_pack_tuf_rgb_args(self) -> None:
        arg1, arg2 = pack_tuf_rgb_args(255, 128, 64, mode=0, speed_idx=1, save=False)
        self.assertEqual(arg1 & 0xFF, 0xB3)
        self.assertEqual((arg1 >> 8) & 0xFF, 0)
        self.assertEqual((arg1 >> 16) & 0xFF, 255)
        self.assertEqual((arg1 >> 24) & 0xFF, 128)
        self.assertEqual(arg2 & 0xFF, 64)
        self.assertEqual((arg2 >> 8) & 0xFF, 0xEB)

    def test_color_math(self) -> None:
        self.assertEqual(lerp_rgb((0, 0, 0), (100, 200, 50), 0.5), (50, 100, 25))
        self.assertEqual(hsv_to_rgb(0.0, 1.0, 1.0), (255, 0, 0))

    def test_effect_engine_modes(self) -> None:
        engine = EffectEngine()
        for mode in [
            "Static",
            "Breathing",
            "Color Cycle",
            "Strobe",
            "Rainbow Wave",
            "Music Rhythm",
            "Wallpaper Sync",
            "System Health",
            "Keystroke Reactive",
        ]:
            p = Profile(name="Test", mode=mode, brightness=2, speed=80)
            frame = engine.compute_frame(p)
            self.assertEqual(len(frame.zone_color), 3)
            self.assertAlmostEqual(frame.brightness, 0.68)
            for c in frame.zone_color:
                self.assertGreaterEqual(c, 0)
                self.assertLessEqual(c, 255)

    def test_speed_and_brightness_response(self) -> None:
        engine = EffectEngine()
        slow = Profile(name="Slow", mode="Color Cycle", speed=5, brightness=1)
        fast = Profile(name="Fast", mode="Color Cycle", speed=100, brightness=3)
        f1 = engine.compute_frame(slow)
        f2 = engine.compute_frame(fast)
        self.assertAlmostEqual(f1.brightness, 0.35)
        self.assertAlmostEqual(f2.brightness, 1.0)

    def test_default_config_and_migration(self) -> None:
        cfg = AppConfig()
        self.assertIn("Default", cfg.profiles)
        self.assertIn("Gaming", cfg.profiles)
        self.assertIn("Focus", cfg.profiles)

        legacy = Profile(name="Old", brightness=68, speed=1)
        _migrate_profile_v1_to_v2(legacy)
        self.assertEqual(legacy.brightness, 2)
        self.assertEqual(legacy.speed, 55)

    def test_controller_target_modes(self) -> None:
        ctrl = RGBController()
        ctrl.set_device_target("external")
        self.assertEqual(ctrl.device_target, "external")
        ctrl.set_device_target("builtin")
        self.assertEqual(ctrl.device_target, "builtin")
        ctrl.set_device_target("all")
        self.assertEqual(ctrl.device_target, "all")
        ctrl.close()

    def test_direct_hid_helpers(self) -> None:
        h, s, v = _rgb_to_qmk_hs_v(255, 0, 0)
        self.assertEqual((h, s, v), (0, 255, 255))
        pkt = bytearray(90)
        pkt[1] = 0x1F
        self.assertEqual(_razer_crc(pkt), 0x00)  # index 0..1 skipped in CRC (2..87)
        mgr = DirectHidManager()
        self.assertIsInstance(mgr.scan(), list)
        mgr.close()

        self.assertEqual(detect_transport({"bus_type": 2, "path": b"bthledevice", "product_string": "Keychron K2"}), "Bluetooth")
        self.assertEqual(detect_transport({"bus_type": 1, "path": b"hid#vid_046d", "product_string": "Lightspeed Receiver"}), "2.4GHz")
        self.assertEqual(detect_transport({"bus_type": 1, "path": b"hid#vid_0b05", "product_string": "ROG Strix Scope"}), "USB")

        laptop = UniversalLaptopBackend()
        self.assertIsInstance(laptop.backend_name, str)
        laptop.close()

        pkt = build_hydra10_packet((10, 20, 30), per_key_map={"ESC": (255, 1, 2), "SPACE": (3, 4, 255)})
        self.assertEqual(len(pkt), 520)
        self.assertEqual(list(pkt[:8]), [0x06, 0x08, 0x00, 0x00, 0x01, 0x00, 0x7A, 0x01])
        self.assertEqual(tuple(pkt[8 + 1 * 3 : 8 + 1 * 3 + 3]), (255, 1, 2))
        self.assertEqual(tuple(pkt[8 + 35 * 3 : 8 + 35 * 3 + 3]), (3, 4, 255))
        self.assertEqual(tuple(pkt[8 + 7 * 3 : 8 + 7 * 3 + 3]), (10, 20, 30))

        sample_js = """
        export function Name() { return "Test Board"; }
        export function Validate(ep) { return ep.usage_page === 0xFF00 && ep.usage === 0x0001; }
        let packet = [0x06, 0x08, 0x00, 0x01];
        device.send_report(packet, 520);
        vLeds: [1, 2, 3, 4]
        """
        spec = parse_signalrgb_js_plugin(sample_js, 0x1234, 0x5678)
        self.assertIsNotNone(spec)
        self.assertEqual(spec.name, "Test Board")
        self.assertEqual(spec.header, [0x06, 0x08, 0x00, 0x01])
        self.assertEqual(spec.packet_size, 520)
        self.assertEqual(spec.vleds, [1, 2, 3, 4])

    def test_music_palettes_and_keystroke_sensor(self) -> None:
        self.assertIn("Rainbow", MUSIC_PALETTES)
        self.assertIn("Cool", MUSIC_PALETTES)
        self.assertIn("Bright", MUSIC_PALETTES)
        self.assertIn("Party", MUSIC_PALETTES)
        col = sample_palette(MUSIC_PALETTES["Rainbow"], 0.5)
        self.assertEqual(len(col), 3)

        ks = KeystrokeSensor()
        ks.trigger_key("SHIFT_L")
        ks.trigger_key("A")
        global_lvl, keys = ks.get_activity(decay_ms=500)
        self.assertGreater(global_lvl, 0.5)
        self.assertIn("LSHIFT", keys)
        self.assertIn("A", keys)

    def test_main_window_offscreen_smoke(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        from aura_studio.ui.main_window import MainWindow
        from aura_studio.ui.settings_dialog import SettingsDialog

        app = QApplication.instance() or QApplication([])
        cfg = AppConfig()
        ctrl = RGBController()
        engine = EffectEngine()
        win = MainWindow(config=cfg, controller=ctrl, engine=engine)
        self.assertEqual(win.windowTitle(), "Aura Studio - Universal RGB Controller")
        for pname in ("Default", "Gaming", "Chill", "Cinema", "Thermals", "Focus"):
            self.assertGreaterEqual(win.profile_combo.findText(pname), 0)
        win.profile_combo.setCurrentText("Gaming")
        self.assertEqual(cfg.active_profile, "Gaming")
        win.profile_combo.setCurrentText("Default")
        self.assertEqual(cfg.active_profile, "Default")
        win.brightness_slider.setValue(2)
        self.assertEqual(cfg.profiles[cfg.active_profile].brightness, 2)
        self.assertEqual(win.brightness_val_lbl.text(), "Mid")
        win.speed_slider.setValue(88)
        self.assertEqual(cfg.profiles[cfg.active_profile].speed, 88)

        # Verify context-aware visibility rules in unified bottom box
        win._on_mode_selected("Static")
        self.assertFalse(win.color_container.isHidden())
        self.assertTrue(win.secondary_btn.isHidden())
        self.assertIn("Static Color:", win.primary_btn.text())
        self.assertTrue(win.speed_container.isHidden())
        self.assertTrue(win.dyn_panel.isHidden())

        win._on_mode_selected("Breathing")
        self.assertFalse(win.color_container.isHidden())
        self.assertTrue(win.secondary_btn.isHidden())
        self.assertIn("Breathing Color:", win.primary_btn.text())
        self.assertFalse(win.speed_container.isHidden())
        self.assertTrue(win.dyn_panel.isHidden())

        win._on_mode_selected("Color Cycle")
        self.assertTrue(win.color_container.isHidden())
        self.assertFalse(win.speed_container.isHidden())
        self.assertTrue(win.dyn_panel.isHidden())

        win._on_mode_selected("Rainbow Wave")
        self.assertTrue(win.color_container.isHidden())
        self.assertFalse(win.speed_container.isHidden())
        self.assertTrue(win.dyn_panel.isHidden())

        win._on_mode_selected("Keystroke Reactive")
        self.assertFalse(win.color_container.isHidden())
        self.assertFalse(win.secondary_btn.isHidden())
        self.assertFalse(win.dyn_panel.isHidden())
        self.assertFalse(win.reactive_panel.isHidden())

        win._on_mode_selected("System Health")
        self.assertFalse(win.color_container.isHidden())
        self.assertFalse(win.secondary_btn.isHidden())
        self.assertFalse(win.dyn_panel.isHidden())
        self.assertFalse(win.health_panel.isHidden())

        win._on_mode_selected("Music Rhythm")
        self.assertTrue(win.color_container.isHidden())
        self.assertFalse(win.dyn_panel.isHidden())
        self.assertFalse(win.music_panel.isHidden())
        self.assertTrue(win.health_panel.isHidden())
        self.assertGreaterEqual(win.music_palette_combo.count(), 9)

        dlg = SettingsDialog(config=cfg, controller=ctrl, parent=win)
        self.assertGreaterEqual(dlg.fps_combo.findData(144), 0)
        self.assertTrue(dlg.screen_power_chk.isChecked())
        dlg.screen_power_chk.setChecked(False)
        self.assertFalse(cfg.follow_screen_power)
        dlg.screen_power_chk.setChecked(True)
        self.assertTrue(cfg.follow_screen_power)
        dlg.close()

        exited = []
        win._on_exit_requested = lambda: exited.append(True)
        cfg.minimize_to_tray = True
        win.close()
        self.assertEqual(exited, [])
        cfg.minimize_to_tray = False
        win.close()
        self.assertEqual(exited, [True])
        app.processEvents()


if __name__ == "__main__":
    unittest.main()
