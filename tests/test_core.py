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
        assert spec is not None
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
        win.show()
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
        # Simulate hardware brightness key press (Fn+F2/F3)
        win._last_ui_brightness_ts = 0.0
        ctrl.get_hardware_brightness = lambda: 1
        win._poll_hardware_brightness()
        self.assertEqual(win.brightness_slider.value(), 1)
        self.assertEqual(win.brightness_val_lbl.text(), "Low")
        self.assertEqual(cfg.profiles[cfg.active_profile].brightness, 1)
        win.speed_slider.setValue(88)
        self.assertEqual(cfg.profiles[cfg.active_profile].speed, 88)

        # Verify context-aware visibility rules in unified bottom box
        win._on_mode_selected("Static")
        self.assertFalse(win.color_container.isHidden())
        self.assertTrue(win.secondary_btn.isHidden())
        self.assertEqual(win.primary_btn.text(), "Static Color")
        self.assertTrue(win.speed_container.isHidden())
        self.assertFalse(win.dyn_panel.isHidden())
        self.assertFalse(win.mode_style_panel.isHidden())

        win._on_mode_selected("Breathing")
        self.assertFalse(win.color_container.isHidden())
        self.assertTrue(win.secondary_btn.isHidden())
        self.assertEqual(win.primary_btn.text(), "Breathing Color")
        self.assertFalse(win.speed_container.isHidden())
        self.assertFalse(win.dyn_panel.isHidden())

        win._on_mode_selected("Color Cycle")
        self.assertTrue(win.color_container.isHidden())
        self.assertFalse(win.speed_container.isHidden())
        self.assertFalse(win.dyn_panel.isHidden())

        win._on_mode_selected("Rainbow Wave")
        self.assertTrue(win.color_container.isHidden())
        self.assertFalse(win.speed_container.isHidden())
        self.assertFalse(win.dyn_panel.isHidden())
        self.assertGreaterEqual(win.mode_style_combo.count(), 8)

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

        # Verify Spacebar never opens mode type dropdown after selection
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest

        self.assertEqual(win.mode_style_combo.focusPolicy(), Qt.FocusPolicy.NoFocus)
        self.assertEqual(win.settings_btn.focusPolicy(), Qt.FocusPolicy.NoFocus)
        QTest.keyClick(win.mode_style_combo, Qt.Key.Key_Space)
        self.assertFalse(win.mode_style_combo.view().isVisible())

        # Verify background update ready highlights settings button without update dot
        from aura_studio.updater import UpdateCheckResult, parse_version_tuple

        self.assertGreater(parse_version_tuple("2.3.0"), parse_version_tuple("2.2.0"))
        avail = UpdateCheckResult(
            available=True,
            latest_version="9.9.9",
            download_url="https://example.com/AuraStudio_Setup.exe",
            asset_name="AuraStudio_Setup.exe",
        )
        win._available_update = avail
        win._on_bg_download_finished(os.path.abspath(__file__), "")
        self.assertEqual(win.settings_btn.objectName(), "UpdateIconBtn")
        self.assertFalse(win._update_dot.isVisible())

        dlg = SettingsDialog(
            config=cfg,
            controller=ctrl,
            cached_update=avail,
            downloaded_update_path=win._downloaded_update_path,
            parent=win,
        )
        self.assertGreaterEqual(dlg.fps_combo.findData(144), 0)
        self.assertTrue(dlg.screen_power_chk.isChecked())
        dlg.screen_power_chk.setChecked(False)
        self.assertFalse(cfg.follow_screen_power)
        dlg.screen_power_chk.setChecked(True)
        self.assertTrue(cfg.follow_screen_power)
        self.assertTrue(dlg.check_update_btn.isHidden())
        self.assertFalse(dlg.update_action_btn.isHidden())
        self.assertEqual(dlg.update_action_btn.objectName(), "UpdateReadyBtn")
        self.assertEqual(dlg.update_action_btn.text(), "Restart to update")

        # Verify manual check -> downloading -> Restart to update transition
        dlg._downloaded_update_path = None
        dlg._on_update_checked(avail)
        self.assertTrue(dlg.check_update_btn.isHidden())
        self.assertFalse(dlg.update_action_btn.isHidden())
        self.assertEqual(dlg.update_action_btn.text(), "Downloading...")
        dlg._on_download_finished(os.path.abspath(__file__), "")
        self.assertTrue(dlg.check_update_btn.isHidden())
        self.assertEqual(dlg.update_action_btn.objectName(), "UpdateReadyBtn")
        self.assertEqual(dlg.update_action_btn.text(), "Restart to update")
        dlg.close()

        # Verify profile delete confirmation dialog (Cancel rejects, Delete accepts)
        from PySide6.QtWidgets import QDialog, QPushButton

        del_dlg = win._build_delete_profile_dialog("Gaming")
        del_btns = {b.text(): b for b in del_dlg.findChildren(QPushButton)}
        self.assertIn("Cancel", del_btns)
        self.assertIn("Delete", del_btns)
        self.assertEqual(del_btns["Delete"].objectName(), "DangerBtn")
        del_btns["Cancel"].click()
        self.assertEqual(del_dlg.result(), int(QDialog.DialogCode.Rejected))
        del_btns["Delete"].click()
        self.assertEqual(del_dlg.result(), int(QDialog.DialogCode.Accepted))
        del_dlg.close()

        exited = []
        win._on_exit_requested = lambda: exited.append(True)
        cfg.minimize_to_tray = True
        win.close()
        self.assertEqual(exited, [])
        cfg.minimize_to_tray = False
        win.close()
        self.assertEqual(exited, [True])
        app.processEvents()

    def test_keyboard_layout_detection_and_preview(self) -> None:
        from aura_studio.effects.layouts import KEYBOARD_LAYOUTS
        from aura_studio.hardware.direct_hid import DirectHidDevice
        from aura_studio.hardware.layout_detector import detect_keyboard_layout

        hydra = DirectHidDevice(
            path=b"hydra",
            name="BY Tech Hydra 10",
            protocol="hydra10",
            transport="USB",
            vendor_id=0x258A,
            product_id=0x010C,
            led_count=68,
        )
        # All-devices target gives priority to built-in keyboard for live preview
        res_all = detect_keyboard_layout("all", [hydra], [], manufacturer="ASUSTeK", laptop_model="ASUS TUF Gaming A15")
        self.assertEqual(res_all.layout_id, "96%")
        self.assertEqual(res_all.source, "builtin")

        # External-only target shows external Hydra 10 (68-key) -> 65%
        res = detect_keyboard_layout("external", [hydra], [], manufacturer="ASUSTeK", laptop_model="ASUS TUF Gaming A15")
        self.assertEqual(res.layout_id, "65%")
        self.assertEqual(res.source, "external")

        # LampArray 87-LED -> TKL
        lamp_tkl = DirectHidDevice(
            path=b"lamp",
            name="Custom Keyboard",
            protocol="lamparray",
            transport="USB",
            vendor_id=0x1234,
            product_id=0x5678,
            led_count=87,
        )
        res_tkl = detect_keyboard_layout("external", [lamp_tkl], [])
        self.assertEqual(res_tkl.layout_id, "TKL")

        # Disabled external -> falls back to built-in 15" laptop -> 96%
        res_builtin = detect_keyboard_layout(
            "all",
            [hydra],
            ["BY Tech Hydra 10"],
            manufacturer="ASUSTeK",
            laptop_model="ASUS TUF Gaming A15",
        )
        self.assertEqual(res_builtin.layout_id, "96%")
        self.assertEqual(res_builtin.source, "builtin")

        # 14" compact laptop -> 75%
        res_14 = detect_keyboard_layout("builtin", [], [], manufacturer="ASUSTeK", laptop_model="ROG Zephyrus G14")
        self.assertEqual(res_14.layout_id, "75%")

        # EffectEngine renders all keys of selected layout
        engine = EffectEngine()
        engine.set_layout("100%")
        p = Profile(mode="Rainbow Wave")
        frame = engine.compute_frame(p)
        self.assertIn("NP0", frame.per_key_map)
        self.assertIn("PRTSC", frame.per_key_map)
        self.assertEqual(len(KEYBOARD_LAYOUTS), 6)

    def test_mode_substyles_and_plugin_issue_reporting(self) -> None:
        from aura_studio.hardware.plugin_manager import build_github_issue_url, has_curated_plugin

        engine = EffectEngine()
        # Rainbow Wave sub-styles
        for sub in ("Left → Right", "Center Out", "Top → Bottom", "Zig-Zag", "Diagonal"):
            p = Profile(mode="Rainbow Wave", mode_styles={"Rainbow Wave": sub})
            f = engine.compute_frame(p)
            self.assertIn("G", f.per_key_map)

        # Keystroke Reactive: Single Key Fade leaves unpressed keys off (0,0,0)
        engine.key_sensor.trigger_key("G")
        p_single = Profile(mode="Keystroke Reactive", mode_styles={"Keystroke Reactive": "Single Key Fade"})
        f_single = engine.compute_frame(p_single)
        self.assertEqual(f_single.per_key_map.get("ESC"), (0, 0, 0))
        self.assertNotEqual(f_single.per_key_map.get("G"), (0, 0, 0))

        # Horizontal Wave spreads from pressed key to neighbors
        p_wave = Profile(mode="Keystroke Reactive", mode_styles={"Keystroke Reactive": "Horizontal Wave"})
        f_wave = engine.compute_frame(p_wave)
        self.assertIn("G", f_wave.per_key_map)

        # Exact plugin matching & GitHub issue reporting URL
        self.assertTrue(has_curated_plugin(0x258A, 0x010C))
        self.assertFalse(has_curated_plugin(0x3554, 0xFA08))
        issue_url = build_github_issue_url(0x3554, 0xFA08, "BEKEN Keyboard", "Bluetooth")
        self.assertIn("https://github.com/zishaneqbal/Aura_Studio/issues/new", issue_url)
        self.assertIn("3554", issue_url)
        self.assertIn("FA08", issue_url)

    def test_numpad_and_100key_reactive_mapping(self) -> None:
        from types import SimpleNamespace
        from aura_studio.sensors.keyboard_hook import KeystrokeSensor, resolve_win32_vk

        # Numpad digits & operators with NumLock ON
        for i in range(10):
            self.assertEqual(resolve_win32_vk(0x60 + i, extended=False), f"NP{i}")
        self.assertEqual(resolve_win32_vk(0x6A), "NP*")
        self.assertEqual(resolve_win32_vk(0x6B), "NP+")
        self.assertEqual(resolve_win32_vk(0x6D), "NP-")
        self.assertEqual(resolve_win32_vk(0x6E), "NP.")
        self.assertEqual(resolve_win32_vk(0x6F), "NP/")
        self.assertEqual(resolve_win32_vk(0x90), "NLOCK")

        # Shared VKs: extended=True -> dedicated nav / NPENT; extended=False -> numpad nav / ENTER
        self.assertEqual(resolve_win32_vk(0x0D, extended=False), "ENTER")
        self.assertEqual(resolve_win32_vk(0x0D, extended=True), "NPENT")
        self.assertEqual(resolve_win32_vk(0x24, extended=True), "HOME")
        self.assertEqual(resolve_win32_vk(0x24, extended=False), "NP7")
        self.assertEqual(resolve_win32_vk(0x23, extended=True), "END")
        self.assertEqual(resolve_win32_vk(0x23, extended=False), "NP1")
        self.assertEqual(resolve_win32_vk(0x21, extended=True), "PGUP")
        self.assertEqual(resolve_win32_vk(0x21, extended=False), "NP9")
        self.assertEqual(resolve_win32_vk(0x22, extended=True), "PGDN")
        self.assertEqual(resolve_win32_vk(0x22, extended=False), "NP3")
        self.assertEqual(resolve_win32_vk(0x2D, extended=True), "INS")
        self.assertEqual(resolve_win32_vk(0x2D, extended=False), "NP0")
        self.assertEqual(resolve_win32_vk(0x2E, extended=True), "DEL")
        self.assertEqual(resolve_win32_vk(0x2E, extended=False), "NP.")
        self.assertEqual(resolve_win32_vk(0x0C, extended=False), "NP5")

        # Left/Right modifiers disambiguated cleanly (and AltGr fake LCtrl ignored)
        self.assertEqual(resolve_win32_vk(0xA2, extended=False), "CTRL")
        self.assertEqual(resolve_win32_vk(0xA3, extended=True), "RCTRL")
        self.assertEqual(resolve_win32_vk(0xA2, extended=True), "RCTRL")
        self.assertEqual(resolve_win32_vk(0x11, extended=True), "RCTRL")
        self.assertEqual(resolve_win32_vk(0xA2, extended=False, scan_code=0x21D), "")
        self.assertEqual(resolve_win32_vk(0xA4, extended=False), "ALT")
        self.assertEqual(resolve_win32_vk(0xA5, extended=True), "RALT")
        self.assertEqual(resolve_win32_vk(0xA0, scan_code=0x2A), "LSHIFT")
        self.assertEqual(resolve_win32_vk(0xA1, scan_code=0x36), "RSHIFT")

        # Extra 100-key / full-size keys
        self.assertEqual(resolve_win32_vk(0x2C), "PRTSC")
        self.assertEqual(resolve_win32_vk(0x91), "SCRLK")
        self.assertEqual(resolve_win32_vk(0x13), "PAUSE")
        self.assertEqual(resolve_win32_vk(0x5D), "MENU")

        # pynput fallback checks VK before char so numpad 7 doesn't collide with top-row 7
        fake_np7 = SimpleNamespace(char="7", vk=0x67, name=None)
        self.assertEqual(KeystrokeSensor._normalize_key(fake_np7), "NP7")
        fake_nlock = SimpleNamespace(char=None, vk=None, name="num_lock")
        self.assertEqual(KeystrokeSensor._normalize_key(fake_nlock), "NLOCK")

    def test_atkacpi_invalid_handle_rejected(self) -> None:
        import ctypes.wintypes as wintypes
        from unittest.mock import patch
        from aura_studio.hardware import asus_acpi

        if asus_acpi._kernel32 is not None:
            self.assertIs(asus_acpi._kernel32.CreateFileW.restype, wintypes.HANDLE)

        backend = asus_acpi.AsusAcpiBackend.__new__(asus_acpi.AsusAcpiBackend)
        backend.backend_name = "Preview Only"
        backend.connected = False
        backend._handle = None
        backend._wmi_wmnb = None
        backend._hid_dev = None
        backend._last_error = ""

        with patch.object(asus_acpi, "_kernel32") as mock_k32:
            mock_k32.CreateFileW.return_value = asus_acpi.INVALID_HANDLE_VALUE
            self.assertFalse(backend._open_atkacpi())
            self.assertIsNone(backend._handle)

    def test_acer_alg_clevo_wmi_support(self) -> None:
        from aura_studio.hardware.layout_detector import infer_laptop_layout
        from aura_studio.hardware.universal_laptop import UniversalLaptopBackend

        self.assertEqual(infer_laptop_layout("Acer", "Acer ALG AL15G-53"), "96%")

        sent = []

        class _MockClevoWmi:
            def SetKBLED(self, data: int) -> None:
                sent.append(data)

        class _MockDeniedClevoWmi:
            def SetKBLED(self, data: int) -> None:
                raise RuntimeError("(-2147024891, 'Access is denied.', None, None)")

        backend = UniversalLaptopBackend.__new__(UniversalLaptopBackend)
        backend.backend_name = "Acer ALG / Clevo WMI"
        backend.connected = True
        backend.manufacturer = "Acer"
        backend._asus = type("_AsusStub", (), {"connected": False, "last_error": ""})()  # type: ignore[assignment]
        backend._hid_dev = None
        backend._hid_proto = ""
        backend._lamp_count = 104
        backend._wmi_obj = _MockClevoWmi()
        backend._wmi_brand = "Clevo"
        backend._wmi_cls_name = ""
        backend._wmi_owner_tid = 0
        backend._wmi_thread_objs = {}
        backend._dchu_dll = None
        backend._dchu_set = None
        backend._dchu_path = ""
        backend.needs_admin = False
        backend._last_error = ""

        # Color (R=0x11, G=0x22, B=0x33) -> BRG 0x331122 across zones F0, F1, F2
        self.assertTrue(backend.set_rgb(0x11, 0x22, 0x33))
        self.assertEqual(sent, [0xF0331122, 0xF1331122, 0xF2331122])

        sent.clear()
        self.assertTrue(backend.set_brightness(3))
        self.assertEqual(sent, [0x00001000, 0xF40000FF])

        sent.clear()
        self.assertTrue(backend.set_brightness(0))
        self.assertEqual(sent, [0xF4000000, 0x0000A000])

        # Access denied sets needs_admin=True so UI prompts Run as Admin
        backend._wmi_obj = _MockDeniedClevoWmi()
        self.assertFalse(backend.set_brightness(2))
        self.assertTrue(backend.needs_admin)

        # InsydeDCHU.dll path (Acer ALG AL15G-52 / AL15G-53)
        dchu_calls = []

        def _fake_dchu(cmd: int, buf, length: int) -> int:
            dchu_calls.append((cmd, [buf[i] for i in range(length)]))
            return 0

        backend._wmi_obj = None
        backend._dchu_set = _fake_dchu
        self.assertTrue(backend.set_rgb(0x11, 0x22, 0x33))
        self.assertEqual(
            dchu_calls,
            [
                (0x67, [0x22, 0x11, 0x33, 0xF0]),
                (0x67, [0x22, 0x11, 0x33, 0xF1]),
                (0x67, [0x22, 0x11, 0x33, 0xF2]),
            ],
        )
        dchu_calls.clear()
        self.assertTrue(backend.set_brightness(3))
        self.assertEqual(dchu_calls, [(0x67, [0, 0, 1, 0xE0]), (0x67, [255, 0, 0, 0xF4])])

    def test_system_health_cpu_load(self) -> None:
        from aura_studio.sensors.system_stats import SystemStats, SystemStatsSensor

        sensor = SystemStatsSensor(poll_interval=0.1)
        sensor._poll_bg()
        polled = sensor.get_stats()
        self.assertGreaterEqual(polled.cpu_percent, 0.0)
        self.assertLessEqual(polled.cpu_percent, 100.0)

        engine = EffectEngine()
        engine._health_frac = 0.75
        engine.stats_sensor._stats = SystemStats(cpu_percent=75.0)
        engine.stats_sensor._last_poll = 1e12
        p_cpu = Profile(mode="System Health", health_source="CPU Load", color=[0, 255, 0], secondary_color=[255, 0, 0])
        f_cpu = engine.compute_frame(p_cpu)
        self.assertGreater(f_cpu.zone_color[0], 0)
        self.assertIn("ESC", f_cpu.per_key_map)
        self.assertNotEqual(f_cpu.per_key_map["ESC"], f_cpu.per_key_map["BACKSPACE"])

    def test_mouse_devices_ignored_across_all_transports(self) -> None:
        from unittest.mock import patch
        from aura_studio.hardware.direct_hid import DirectHidManager, list_all_input_keyboards

        fake_devs = [
            {"vendor_id": 0x1EA7, "product_id": 0x0066, "usage_page": 0x01, "usage": 0x02, "product_string": "2.4G Mouse", "manufacturer_string": "", "path": b"m1", "bus_type": 0},
            {"vendor_id": 0x1EA7, "product_id": 0x0066, "usage_page": 0x01, "usage": 0x06, "product_string": "2.4G Mouse", "manufacturer_string": "", "path": b"m2", "bus_type": 0},
            {"vendor_id": 0x1EA7, "product_id": 0x0066, "usage_page": 0xFFB5, "usage": 0x01, "product_string": "2.4G Mouse", "manufacturer_string": "", "path": b"m3", "bus_type": 0},
            {"vendor_id": 0x046D, "product_id": 0xB023, "usage_page": 0x01, "usage": 0x02, "product_string": "MX Master 3", "manufacturer_string": "Logitech", "path": b"bthledevice_m", "bus_type": 2},
            {"vendor_id": 0x046D, "product_id": 0xB023, "usage_page": 0x01, "usage": 0x06, "product_string": "MX Master 3", "manufacturer_string": "Logitech", "path": b"bthledevice_k", "bus_type": 2},
            {"vendor_id": 0x046D, "product_id": 0xB023, "usage_page": 0xFF43, "usage": 0x02, "product_string": "MX Master 3", "manufacturer_string": "Logitech", "path": b"bthledevice_v", "bus_type": 2},
            {"vendor_id": 0x258A, "product_id": 0x010C, "usage_page": 0x01, "usage": 0x06, "product_string": "Hydra 10", "manufacturer_string": "BY Tech", "path": b"kb1", "bus_type": 0},
        ]
        with patch("hid.enumerate", return_value=fake_devs):
            kbs = list_all_input_keyboards()
            self.assertEqual(kbs, [("BY Tech Hydra 10", "USB")])

            mgr = DirectHidManager()
            mgr.scan()
            self.assertEqual([(u.vid, u.pid) for u in mgr.unsupported_keyboards], [(0x258A, 0x010C)])

    def test_cleanup_update_artifacts(self) -> None:
        import os
        import tempfile
        import time
        from pathlib import Path
        from aura_studio.updater import _INSTALL_MARKER, cleanup_update_artifacts

        with tempfile.TemporaryDirectory() as td:
            upd = Path(td) / "AuraStudio_Update"
            upd.mkdir()
            fresh_exe = upd / "AuraStudio_Setup.exe"
            fresh_exe.write_bytes(b"fresh")
            part_file = upd / "AuraStudio_Setup.exe.part"
            part_file.write_bytes(b"partial")

            # Without marker, keep fresh downloaded installer, remove .part
            cleanup_update_artifacts(update_dir=upd, max_retries=1, retry_delay=0.0)
            self.assertTrue(fresh_exe.exists())
            self.assertFalse(part_file.exists())

            # Stale (>24h) unused installer is removed even without marker
            old_exe = upd / "Old_Setup.exe"
            old_exe.write_bytes(b"old")
            old_ts = time.time() - (26 * 3600)
            os.utime(old_exe, (old_ts, old_ts))
            cleanup_update_artifacts(update_dir=upd, max_retries=1, retry_delay=0.0)
            self.assertFalse(old_exe.exists())
            self.assertTrue(fresh_exe.exists())

            # With .installing marker (post-update launch), remove installer, marker, and folder
            (upd / _INSTALL_MARKER).write_text("AuraStudio_Setup.exe", encoding="utf-8")
            cleanup_update_artifacts(update_dir=upd, max_retries=1, retry_delay=0.0)
            self.assertFalse(upd.exists())

    def test_pure_python_fft_and_qt_wallpaper_palette(self) -> None:
        import math
        import tempfile
        from pathlib import Path
        from PySide6.QtGui import QColor, QImage
        from aura_studio.sensors.audio_loopback import _RealFFT
        from aura_studio.sensors.wallpaper import extract_wallpaper_palette

        # Verify pure-Python _RealFFT accurately detects sine wave frequency & amplitude
        n = 2048
        sample_rate = 48000
        fft = _RealFFT(n)
        target_bin = 40  # 40 * 48000 / 2048 = 937.5 Hz
        sig = [math.sin(2.0 * math.pi * target_bin * i / n) for i in range(n)]
        mags = fft.magnitude(sig)
        self.assertEqual(len(mags), n // 2 + 1)
        peak_bin = max(range(len(mags)), key=lambda k: mags[k])
        self.assertEqual(peak_bin, target_bin)
        # With scale = 1 / (n * 0.25), unit sine peak = 2.0
        self.assertAlmostEqual(mags[target_bin], 2.0, places=5)

        # Verify QImage wallpaper palette extractor returns distinct vibrant colors
        img = QImage(64, 64, QImage.Format.Format_RGB888)
        for y in range(64):
            for x in range(64):
                if x < 32 and y < 32:
                    img.setPixelColor(x, y, QColor(0, 180, 255))
                elif x >= 32 and y < 32:
                    img.setPixelColor(x, y, QColor(255, 40, 120))
                elif x < 32:
                    img.setPixelColor(x, y, QColor(30, 230, 100))
                else:
                    img.setPixelColor(x, y, QColor(20, 20, 20))
        with tempfile.TemporaryDirectory() as td:
            wp_path = Path(td) / "wall.png"
            self.assertTrue(img.save(str(wp_path), "PNG"))
            pal = extract_wallpaper_palette(wp_path, count=3)
            self.assertEqual(len(pal), 3)
            for c in pal:
                self.assertEqual(len(c), 3)
                self.assertTrue(all(0 <= ch <= 255 for ch in c))

    def test_resource_optimizations_and_tray_tooltip(self) -> None:
        import os
        from unittest.mock import patch
        from aura_studio.sensors.system_stats import SystemStatsSensor
        from aura_studio.ui.tray import AuraTrayIcon

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance() or QApplication([])

        # 1. EffectEngine lazy sensors: inactive modes leave AudioLoopback & KeyPoll stopped
        engine = EffectEngine()
        engine.compute_frame(Profile(mode="Static"))
        self.assertIsNone(engine.audio_sensor._thread)
        self.assertIsNone(engine.key_sensor._poll_thread)
        engine.compute_frame(Profile(mode="Keystroke Reactive"))
        self.assertIsNotNone(engine.key_sensor._poll_thread)
        # Brightness=0 sleeps sensors & skips effect math
        off_frame = engine.compute_frame(Profile(mode="Keystroke Reactive", brightness=0))
        self.assertEqual(off_frame.zone_color, (0, 0, 0))
        self.assertEqual(off_frame.brightness, 0.0)
        self.assertIsNone(engine.key_sensor._poll_thread)
        engine.compute_frame(Profile(mode="Static"))
        self.assertIsNone(engine.key_sensor._poll_thread)
        engine.stop_sensors()

        # 2. SystemStatsSensor skips nvidia-smi when need_gpu=False and caches FileNotFoundError
        ss = SystemStatsSensor(poll_interval=0.0)
        with patch.object(ss, "_query_nvidia", side_effect=AssertionError("should not query GPU")) as _:
            ss._poll_bg(need_gpu=False)
        with patch("subprocess.check_output", side_effect=FileNotFoundError("no nvidia-smi")):
            t, l = ss._query_nvidia()
            self.assertEqual((t, l), (45, 0))
            self.assertTrue(ss._nvidia_missing)

        # 3. Tray tooltip includes live profile, mode, and brightness
        tray = AuraTrayIcon(
            profiles=["Default", "Gaming"],
            on_show=lambda: None,
            on_select_profile=lambda _: None,
            on_set_brightness=lambda _: None,
            on_exit=lambda: None,
            active_profile="Gaming",
            brightness=3,
            mode="Rainbow Wave",
        )
        self.assertEqual(tray.toolTip(), "Aura Studio - Gaming | Rainbow Wave | Full")
        tray.update_state(active_profile="Default", mode="Static", brightness=1)
        self.assertEqual(tray.toolTip(), "Aura Studio - Default | Static | Low")
        app.processEvents()

    def test_liquid_glass_modal_and_mode_transition_effects(self) -> None:
        import os
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication, QPushButton
        from aura_studio.ui.main_window import MainWindow
        from aura_studio.ui.theme import LiquidGlassDialog

        app = QApplication.instance() or QApplication([])
        cfg = AppConfig()
        ctrl = RGBController()
        engine = EffectEngine()
        win = MainWindow(config=cfg, controller=ctrl, engine=engine)
        win.show()

        # Frameless Level 3 Optical Glass modal base & tutorial page stepping
        dlg = LiquidGlassDialog(win, title="Test Modal")
        self.assertTrue(bool(dlg.windowFlags() & Qt.WindowType.FramelessWindowHint))
        self.assertTrue(dlg.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground))
        dlg.close()

        tut = win._build_tutorial_dialog()
        self.assertIsInstance(tut, LiquidGlassDialog)
        tut_btns = {b.text(): b for b in tut.findChildren(QPushButton)}
        self.assertIn("Next", tut_btns)
        tut_btns["Next"].click()
        tut.close()

        # Lighting mode switch crossfades per-key colors, starts optical sweep, and moves sliding pill
        win._on_mode_selected("Rainbow Wave")
        app.processEvents()
        self.assertEqual(win._mode_pill.geometry(), win._mode_buttons["Rainbow Wave"].geometry())
        win._on_tick()
        self.assertTrue(bool(win._last_rendered_per_key))
        win._on_mode_selected("Static")
        self.assertTrue(win._crossfade_active)
        self.assertGreater(win.keyboard_widget._sweep_start, 0.0)
        win._on_tick()
        self.assertGreater(len(win._last_rendered_per_key), 0)
        win._force_quit = True
        win.close()
        app.processEvents()


if __name__ == "__main__":
    unittest.main()
