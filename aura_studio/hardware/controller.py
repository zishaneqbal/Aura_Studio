"""Unified RGB Controller coordinating built-in laptop hardware and direct HID external keyboards."""

from __future__ import annotations

import threading
from typing import Dict, List, Optional, Set, Tuple

from aura_studio.config import BRIGHTNESS_SCALES
from .direct_hid import DirectHidDevice, DirectHidManager, list_all_input_keyboards
from .universal_laptop import UniversalLaptopBackend

RGB = Tuple[int, int, int]


def list_usb_hid_keyboards() -> List[str]:
    """Return a deduplicated list of connected keyboard names with transport (USB/2.4GHz/Bluetooth)."""
    return [f"{name} ({transport})" for name, transport in list_all_input_keyboards()]


class RGBController:
    """Thread-safe controller for built-in laptop backlights + direct HID external keyboards."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.asus = UniversalLaptopBackend()
        self.direct_hid = DirectHidManager()
        self.device_target: str = "all"  # "all" | "builtin" | "external"
        self.disabled_devices: Set[str] = set()

        self._last_zone_color: Optional[RGB] = None
        self._last_mode: Optional[str] = None
        self._last_hw_brightness: Optional[int] = None
        self._last_builtin_poll_brightness: Optional[int] = None
        self._last_ext_poll_brightness: Optional[int] = None
        self.direct_hid.scan()

        # Non-blocking latest-frame-wins background worker for hardware I/O
        self._frame_cond = threading.Condition()
        self._pending_frame: Optional[tuple] = None
        self._worker_running = True
        self._worker = threading.Thread(target=self._hw_worker_loop, name="RGBHardwareIO", daemon=True)
        self._worker.start()

    def set_device_target(self, target: str) -> None:
        with self._lock:
            if target in ("all", "builtin", "external"):
                self.device_target = target
                self._last_zone_color = None

    def set_disabled_devices(self, disabled: List[str]) -> None:
        with self._lock:
            self.disabled_devices = set(disabled)

    def get_direct_hid_devices(self) -> List[DirectHidDevice]:
        with self._lock:
            return list(self.direct_hid.devices)

    def get_unsupported_keyboards(self):
        with self._lock:
            return list(self.direct_hid.unsupported_keyboards)

    def scan_direct_hid(self) -> List[DirectHidDevice]:
        # Scan HID devices without holding self._lock so UI/worker never stalls
        new_mgr = DirectHidManager()
        new_mgr.scan()
        with self._lock:
            old_mgr = self.direct_hid
            self.direct_hid = new_mgr
        old_mgr.close()
        return list(new_mgr.devices)

    def status_summary(self) -> str:
        builtin_lbl = self.asus.backend_name if self.asus.connected else "Preview"
        parts = [f"Built-in: {builtin_lbl}"]

        direct_active = [
            d for d in self.direct_hid.devices if d.name not in self.disabled_devices
        ]
        if direct_active:
            parts.append(f"External: {len(direct_active)} Direct HID")
        else:
            parts.append("External: None")
        return "  •  ".join(parts)

    def get_hardware_brightness(self) -> Optional[int]:
        """Query hardware brightness (0..3) from built-in laptop or external keyboard, returning whichever changed."""
        with self._lock:
            builtin_lvl: Optional[int] = None
            ext_lvl: Optional[int] = None

            if self.device_target in ("all", "builtin") and self.asus.connected:
                builtin_lvl = self.asus.get_brightness()
            if self.device_target in ("all", "external"):
                ext_lvl = self.direct_hid.get_brightness(self.disabled_devices)

            if ext_lvl is not None:
                if self._last_ext_poll_brightness is None:
                    self._last_ext_poll_brightness = ext_lvl
                elif ext_lvl != self._last_ext_poll_brightness:
                    self._last_ext_poll_brightness = ext_lvl
                    return ext_lvl

            if builtin_lvl is not None:
                if self._last_builtin_poll_brightness is None:
                    self._last_builtin_poll_brightness = builtin_lvl
                    return builtin_lvl
                if builtin_lvl != self._last_builtin_poll_brightness:
                    self._last_builtin_poll_brightness = builtin_lvl
                    return builtin_lvl

            return ext_lvl if ext_lvl is not None else builtin_lvl

    def sync_brightness_cache(self, level: int) -> None:
        """Update cached hardware brightness after an external/hotkey change."""
        lvl = max(0, min(3, int(level)))
        with self._lock:
            self._last_hw_brightness = lvl
            self._last_builtin_poll_brightness = lvl
            self._last_ext_poll_brightness = lvl

    def set_brightness(self, level: int) -> bool:
        """Set built-in hardware brightness (0=Off, 1=Low, 2=Mid, 3=Full)."""
        hw_level = max(0, min(3, int(level)))
        with self._lock:
            if hw_level == self._last_hw_brightness:
                return True
            ok = self.asus.set_brightness(hw_level)
            if ok or not self.asus.connected:
                self._last_hw_brightness = hw_level
                self._last_builtin_poll_brightness = hw_level
            if hw_level > 0:
                self._last_zone_color = None
            return ok

    def apply_frame(
        self,
        zone_color: RGB,
        per_key_colors: Optional[List[RGB]] = None,
        per_key_map: Optional[Dict[str, RGB]] = None,
        brightness: int = 3,
        min_delta: int = 2,
    ) -> None:
        """Push a software-rendered RGB frame to all enabled target devices."""
        level = max(0, min(3, int(brightness)))
        scale = BRIGHTNESS_SCALES[level]
        scaled: RGB = (
            int(zone_color[0] * scale),
            int(zone_color[1] * scale),
            int(zone_color[2] * scale),
        )
        builtin_rgb: RGB = (0, 0, 0) if level == 0 else zone_color

        with self._lock:
            # 1. Built-in laptop hardware
            if self.device_target in ("all", "builtin") and self.asus.connected:
                if level != self._last_hw_brightness:
                    if self.asus.set_brightness(level):
                        self._last_hw_brightness = level
                        self._last_builtin_poll_brightness = level
                    if level > 0:
                        self._last_zone_color = None

                if self._last_zone_color is None or self._last_mode != "Static":
                    should_send = True
                else:
                    dr = abs(builtin_rgb[0] - self._last_zone_color[0])
                    dg = abs(builtin_rgb[1] - self._last_zone_color[1])
                    db = abs(builtin_rgb[2] - self._last_zone_color[2])
                    should_send = (dr + dg + db) >= min_delta

                if should_send:
                    self._last_zone_color = builtin_rgb
                    self._last_mode = "Static"
                    self.asus.set_rgb(
                        builtin_rgb[0], builtin_rgb[1], builtin_rgb[2],
                        mode_name="Static", speed_idx=1, save=False,
                    )

            # 2. External RGB keyboards (Direct USB/2.4GHz/BT HID & Plugins)
            if self.device_target in ("all", "external") and self.direct_hid.devices:
                scaled_per_key = (
                    [(int(c[0] * scale), int(c[1] * scale), int(c[2] * scale)) for c in per_key_colors]
                    if per_key_colors
                    else None
                )
                scaled_key_map = (
                    {
                        k: (int(c[0] * scale), int(c[1] * scale), int(c[2] * scale))
                        for k, c in per_key_map.items()
                    }
                    if per_key_map
                    else None
                )
                self.direct_hid.send_frame(
                    scaled,
                    per_key_colors=scaled_per_key,
                    per_key_map=scaled_key_map,
                    disabled_names=self.disabled_devices,
                )

    def submit_frame(
        self,
        zone_color: RGB,
        per_key_colors: Optional[List[RGB]] = None,
        per_key_map: Optional[Dict[str, RGB]] = None,
        brightness: int = 3,
    ) -> None:
        """Queue the latest RGB frame for async hardware output (never blocks UI thread)."""
        with self._frame_cond:
            self._pending_frame = (zone_color, per_key_colors, per_key_map, brightness)
            self._frame_cond.notify()

    def _hw_worker_loop(self) -> None:
        coinit = False
        try:
            import pythoncom  # type: ignore

            pythoncom.CoInitialize()
            coinit = True
        except Exception:
            pass
        try:
            while self._worker_running:
                with self._frame_cond:
                    while self._pending_frame is None and self._worker_running:
                        self._frame_cond.wait(timeout=0.5)
                    if not self._worker_running:
                        break
                    frame = self._pending_frame
                    self._pending_frame = None
                if frame is not None:
                    zc, pkc, pkm, br = frame
                    try:
                        self.apply_frame(zc, per_key_colors=pkc, per_key_map=pkm, brightness=br)
                    except Exception:
                        pass
        finally:
            if coinit:
                try:
                    import pythoncom  # type: ignore

                    pythoncom.CoUninitialize()
                except Exception:
                    pass

    def close(self) -> None:
        self._worker_running = False
        with self._frame_cond:
            self._frame_cond.notify_all()
        if self._worker.is_alive():
            self._worker.join(timeout=1.0)
        with self._lock:
            self.asus.close()
            self.direct_hid.close()
