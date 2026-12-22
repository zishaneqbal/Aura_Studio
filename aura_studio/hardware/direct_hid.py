"""Direct driverless HID & LampArray RGB controller for external keyboards/devices.

Supports USB cable, 2.4GHz wireless receivers, and Bluetooth keyboards without
requiring third-party software (no OpenRGB required):
1. USB/BT HID LampArray (UsagePage 0x59) - Windows 11 Dynamic Lighting standard
2. QMK / VIA / VIAL Raw HID (UsagePage 0xFF60) - Keychron, NuPhy, Epomaker, custom boards
3. Logitech HID++ 2.0 (VID 0x046D) - USB, Lightspeed 2.4GHz receiver & Bluetooth
4. ASUS Aura External HID (VID 0x0B05) - USB & ROG Omni 2.4GHz receiver
5. Razer Chroma HID (VID 0x1532) - USB & Hyperspeed 2.4GHz receiver
6. Corsair (0x1B1C), SteelSeries (0x1038), HyperX (0x0951/0x03F0),
   Redragon/Royal Kludge/Ajazz/Akko/Sonix/EVision (0x0C45/0x258A/0x320F/0x3151/0x3434/0x1EA7/0x248A)
"""

import colorsys
import struct
import time
from dataclasses import dataclass, field

from .plugin_manager import HardwarePluginSpec, UnsupportedDevice, load_installed_plugins

RGB = tuple[int, int, int]

ASUS_VID = 0x0B05
RAZER_VID = 0x1532
LOGITECH_VID = 0x046D
CORSAIR_VID = 0x1B1C
STEELSERIES_VID = 0x1038
HYPERX_VIDS = {0x0951, 0x03F0}
SINOWEALTH_VID = 0x258A
HYDRA10_PID = 0x010C

# Portronics / BY Tech Hydra 10 (68-Key SinoWealth 0x258A:0x010C) LED index map
HYDRA10_KEY_LEDS: list[tuple[str, int]] = [
    # Row 0 (15 keys)
    ("ESC", 1), ("1", 7), ("2", 13), ("3", 19), ("4", 25), ("5", 31), ("6", 37), ("7", 43),
    ("8", 49), ("9", 55), ("0", 61), ("-", 67), ("=", 73), ("BACKSPACE", 79), ("HOME", 91),
    # Row 1 (15 keys)
    ("TAB", 2), ("Q", 8), ("W", 14), ("E", 20), ("R", 26), ("T", 32), ("Y", 38), ("U", 44),
    ("I", 50), ("O", 56), ("P", 62), ("[", 68), ("]", 74), ("\\", 80), ("DEL", 92),
    # Row 2 (14 keys)
    ("CAPS", 3), ("A", 9), ("S", 15), ("D", 21), ("F", 27), ("G", 33), ("H", 39), ("J", 45),
    ("K", 51), ("L", 57), (";", 63), ("'", 69), ("ENTER", 81), ("PGUP", 93),
    # Row 3 (14 keys)
    ("LSHIFT", 4), ("Z", 10), ("X", 16), ("C", 22), ("V", 28), ("B", 34), ("N", 40), ("M", 46),
    (",", 52), (".", 58), ("/", 64), ("RSHIFT", 82), ("UP", 88), ("PGDN", 94),
    # Row 4 (10 keys)
    ("CTRL", 5), ("WIN", 11), ("ALT", 17), ("SPACE", 35), ("RALT", 53), ("FN", 59),
    ("RCTRL", 65), ("LEFT", 83), ("DOWN", 89), ("RIGHT", 95),
]

# HID LampArray (UsagePage 0x59) Report IDs
LAMP_ATTR_REPORT_ID = 0x01
LAMP_MULTI_UPDATE_ID = 0x05
LAMP_RANGE_UPDATE_ID = 0x06
LAMP_CONTROL_REPORT_ID = 0x07

# QMK / VIA Raw HID commands
VIA_CMD_LIGHTING_SET_VALUE = 0x07
VIA_CMD_LIGHTING_GET_VALUE = 0x08
VIA_RGBLIGHT_BRIGHTNESS = 0x80
VIA_RGBLIGHT_COLOR = 0x83

@dataclass
class DirectHidDevice:
    path: bytes
    name: str
    protocol: str
    transport: str  # "USB" | "2.4GHz" | "Bluetooth"
    vendor_id: int
    product_id: int
    led_count: int = 104
    plugin_spec: HardwarePluginSpec | None = None
    _handle: object = None
    _handles: list[object] = field(default_factory=list)
    _last_send_time: float = 0.0

def detect_transport(info: dict) -> str:
    """Infer connection type (USB, 2.4GHz, or Bluetooth) from HID device info."""
    bus_type = info.get("bus_type", 0)
    raw_path = info.get("path", b"")
    path_str = raw_path.decode("utf-8", errors="ignore").lower() if isinstance(raw_path, bytes) else str(raw_path).lower()
    prod = (info.get("product_string") or "").lower()

    if bus_type == 2 or "bthledevice" in path_str or "bthenum" in path_str or "00001812" in path_str or "bluetooth" in prod:
        return "Bluetooth"
    if any(k in prod for k in ("2.4g", "receiver", "dongle", "lightspeed", "hyperspeed", "slipstream", "wireless", "omni")):
        return "2.4GHz"
    return "USB"

def _is_mouse_name(name: str) -> bool:
    low = (name or "").lower()
    if "keyboard" in low:
        return False
    return any(tok in low for tok in ("mouse", "trackball"))


def _collect_mouse_vid_pids(all_devs: list[dict]) -> set[tuple[int, int]]:
    """Identify (vid, pid) pairs belonging to mice (USB, 2.4GHz dongle, or Bluetooth)."""
    mouse_vps: set[tuple[int, int]] = set()
    for info in all_devs:
        up = int(info.get("usage_page", 0))
        usage = int(info.get("usage", 0))
        prod = (info.get("product_string") or "").strip()
        vid = int(info.get("vendor_id", 0))
        pid = int(info.get("product_id", 0))
        if (up == 0x01 and usage == 0x02 and "keyboard" not in prod.lower()) or _is_mouse_name(prod):
            mouse_vps.add((vid, pid))
    return mouse_vps


def _is_mouse_entry(info: dict, mouse_vps: set[tuple[int, int]]) -> bool:
    vid = int(info.get("vendor_id", 0))
    pid = int(info.get("product_id", 0))
    prod = (info.get("product_string") or "").strip()
    if _is_mouse_name(prod):
        return True
    return (vid, pid) in mouse_vps and "keyboard" not in prod.lower()


def list_all_input_keyboards() -> list[tuple[str, str]]:
    """Return deduplicated list of (display_name, transport) for all connected keyboards (USB, 2.4GHz, BT)."""
    found: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    try:
        import hid  # type: ignore

        all_devs = list(hid.enumerate())
        mouse_vps = _collect_mouse_vid_pids(all_devs)
        for info in all_devs:
            if _is_mouse_entry(info, mouse_vps):
                continue
            up = int(info.get("usage_page", 0))
            usage = int(info.get("usage", 0))
            # Generic Desktop Keyboard (0x01:0x06) or LampArray (0x59) or QMK/VIA (0xFF60)
            if not ((up == 0x01 and usage == 0x06) or up == 0x59 or up == 0xFF60):
                continue
            prod = (info.get("product_string") or "").strip()
            mfg = (info.get("manufacturer_string") or "").strip()
            label = f"{mfg} {prod}".strip() if mfg and mfg.lower() not in prod.lower() else prod
            if not label:
                vid = int(info.get("vendor_id", 0))
                pid = int(info.get("product_id", 0))
                label = f"Keyboard ({vid:04X}:{pid:04X})"
            transport = detect_transport(info)
            key = (label, transport)
            if key not in seen:
                seen.add(key)
                found.append(key)
    except Exception:
        pass
    return found

def _rgb_to_qmk_hs_v(r: int, g: int, b: int) -> tuple[int, int, int]:
    h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    return int(h * 255) & 0xFF, int(s * 255) & 0xFF, int(v * 255) & 0xFF

def _razer_crc(pkt: bytearray) -> int:
    crc = 0
    for i in range(2, 88):
        crc ^= pkt[i]
    return crc & 0xFF

def build_hydra10_packet(zone_color: RGB, per_key_map: dict[str, RGB] | None = None) -> bytes:
    """Build the 520-byte SinoWealth 0x06 Feature Report for Portronics / BY Tech Hydra 10."""
    rgb_data = bytearray(96 * 3)
    for key_name, led_idx in HYDRA10_KEY_LEDS:
        c = per_key_map.get(key_name, zone_color) if per_key_map else zone_color
        off = led_idx * 3
        rgb_data[off] = c[0] & 0xFF
        rgb_data[off + 1] = c[1] & 0xFF
        rgb_data[off + 2] = c[2] & 0xFF

    pkt = bytearray([0x06, 0x08, 0x00, 0x00, 0x01, 0x00, 0x7A, 0x01])
    pkt.extend(rgb_data)
    if len(pkt) < 520:
        pkt.extend(b"\x00" * (520 - len(pkt)))
    return bytes(pkt[:520])

class DirectHidManager:
    """Discovers and drives external RGB keyboards directly via USB, 2.4GHz, or Bluetooth HID."""

    def __init__(self) -> None:
        self.devices: list[DirectHidDevice] = []
        self.unsupported_keyboards: list[UnsupportedDevice] = []

    def scan(self) -> list[DirectHidDevice]:
        """Enumerate and open supported direct RGB HID interfaces across USB, 2.4GHz, and Bluetooth."""
        self.close()
        self.unsupported_keyboards = []
        try:
            import hid  # type: ignore
        except Exception:
            return self.devices

        installed_plugins = load_installed_plugins()
        dev_by_key: dict[tuple[int, int, str], DirectHidDevice] = {}
        supported_vid_pids: set[tuple[int, int]] = set()
        seen_input_kbs: dict[tuple[int, int], UnsupportedDevice] = {}

        try:
            all_devs = list(hid.enumerate())
        except Exception:
            return self.devices

        mouse_vps = _collect_mouse_vid_pids(all_devs)
        for info in all_devs:
            if _is_mouse_entry(info, mouse_vps):
                continue
            vid = int(info.get("vendor_id", 0))
            pid = int(info.get("product_id", 0))
            up = int(info.get("usage_page", 0))
            usage = int(info.get("usage", 0))
            path = info.get("path")
            if not path:
                continue

            prod = (info.get("product_string") or "").strip()
            mfg = (info.get("manufacturer_string") or "").strip()
            name = f"{mfg} {prod}".strip() if mfg and mfg.lower() not in prod.lower() else prod
            if not name:
                name = f"RGB Device ({vid:04X}:{pid:04X})"
            transport = detect_transport(info)

            if up == 0x01 and usage == 0x06 and (vid, pid) not in seen_input_kbs:
                seen_input_kbs[(vid, pid)] = UnsupportedDevice(
                    vid=vid, pid=pid, name=name, transport=transport
                )

            plugin_spec: HardwarePluginSpec | None = installed_plugins.get((vid, pid))
            protocol: str | None = None
            if plugin_spec and up == plugin_spec.usage_page:
                protocol = "Plugin HID"
            elif up == 0x59:
                protocol = "LampArray"
            elif up == 0xFF60:
                protocol = "QMK/VIA"
            elif vid == ASUS_VID and up in (0xFF31, 0xFF00):
                protocol = "ASUS HID"
            elif vid == RAZER_VID and up >= 0xFF00:
                protocol = "Razer HID"
            elif vid == LOGITECH_VID and up in (0xFF00, 0xFF43):
                protocol = "Logitech HID++"
            elif vid == CORSAIR_VID and up >= 0xFF00:
                protocol = "Corsair HID"
            elif vid == STEELSERIES_VID and up >= 0xFF00:
                protocol = "SteelSeries HID"
            elif vid in HYPERX_VIDS and up >= 0xFF00:
                protocol = "HyperX HID"
            elif vid == SINOWEALTH_VID and pid == HYDRA10_PID and up == 0xFF00:
                protocol = "Hydra 10 SinoWealth"

            if not protocol:
                continue

            dedup_key = (vid, pid, protocol)
            try:
                dev = hid.device()
                dev.open_path(path)
                supported_vid_pids.add((vid, pid))
                if dedup_key in dev_by_key:
                    dev_by_key[dedup_key]._handles.append(dev)
                    continue
                led_count = 68 if protocol == "Hydra 10 SinoWealth" else (
                    len(plugin_spec.vleds) if (plugin_spec and plugin_spec.vleds) else 104
                )
                if protocol == "LampArray":
                    led_count = self._init_lamparray(dev)
                entry = DirectHidDevice(
                    path=path,
                    name=name,
                    protocol=protocol,
                    transport=transport,
                    vendor_id=vid,
                    product_id=pid,
                    led_count=led_count,
                    plugin_spec=plugin_spec,
                    _handle=dev,
                    _handles=[dev],
                )
                dev_by_key[dedup_key] = entry
                self.devices.append(entry)
            except Exception:
                continue

        # Record any external keyboards lacking a built-in/plugin RGB encoding
        for vp, kb in seen_input_kbs.items():
            if vp not in supported_vid_pids:
                self.unsupported_keyboards.append(kb)

        return self.devices

    @staticmethod
    def _init_lamparray(dev) -> int:
        """Query LampCount and take host control of a HID LampArray device."""
        lamp_count = 104
        try:
            attr = dev.get_feature_report(LAMP_ATTR_REPORT_ID, 32)
            if attr and len(attr) >= 3:
                lamp_count = max(1, min(512, struct.unpack_from("<H", bytes(attr), 1)[0]))
        except Exception:
            pass
        try:
            dev.send_feature_report(bytes([LAMP_CONTROL_REPORT_ID, 0x00]))
        except Exception:
            pass
        return lamp_count

    def send_frame(
        self,
        zone_color: RGB,
        per_key_colors: list[RGB] | None = None,
        per_key_map: dict[str, RGB] | None = None,
        disabled_names: set[str] | None = None,
    ) -> None:
        """Push RGB frame to all active direct HID devices."""
        disabled = disabled_names or set()
        for dev in list(self.devices):
            if dev.name in disabled or dev._handle is None:
                continue
            try:
                if dev.protocol == "Plugin HID" and dev.plugin_spec:
                    self._send_plugin_hid(dev, zone_color)
                elif dev.protocol == "Hydra 10 SinoWealth":
                    self._send_hydra10(dev, zone_color, per_key_map)
                elif dev.protocol == "LampArray":
                    self._send_lamparray(dev, zone_color, per_key_colors)
                elif dev.protocol == "QMK/VIA":
                    self._send_qmk_via(dev, zone_color)
                elif dev.protocol == "ASUS HID":
                    self._send_asus_hid(dev, zone_color)
                elif dev.protocol == "Razer HID":
                    self._send_razer_hid(dev, zone_color)
                elif dev.protocol == "Logitech HID++":
                    self._send_logitech_hidpp(dev, zone_color)
                elif dev.protocol == "SteelSeries HID":
                    self._send_steelseries_hid(dev, zone_color)
                elif dev.protocol in ("Corsair HID", "HyperX HID", "Vendor RGB HID"):
                    self._send_vendor_rgb_hid(dev, zone_color)
            except Exception:
                pass

    @staticmethod
    def _send_plugin_hid(dev: DirectHidDevice, zone_color: RGB) -> None:
        spec = dev.plugin_spec
        if not spec:
            return
        now = time.monotonic()
        if (now - dev._last_send_time) < 0.028:
            return
        max_idx = max(spec.vleds) if spec.vleds else 95
        rgb_data = bytearray((max_idx + 1) * 3)
        for idx in (spec.vleds or range(min(68, max_idx + 1))):
            off = idx * 3
            if off + 2 < len(rgb_data):
                rgb_data[off] = zone_color[0] & 0xFF
                rgb_data[off + 1] = zone_color[1] & 0xFF
                rgb_data[off + 2] = zone_color[2] & 0xFF
        pkt = bytearray(spec.header) + rgb_data
        if len(pkt) < spec.packet_size:
            pkt.extend(b"\x00" * (spec.packet_size - len(pkt)))
        raw = bytes(pkt[: spec.packet_size])
        handles = [dev._handle] + [h for h in dev._handles if h is not dev._handle]
        for h in handles:
            if h is None:
                continue
            try:
                res = h.send_feature_report(raw) if spec.use_feature_report else h.write(raw)
                if res >= 0:
                    dev._handle = h
                    dev._last_send_time = now
                    return
            except Exception:
                continue

    @staticmethod
    def _send_hydra10(
        dev: DirectHidDevice,
        zone_color: RGB,
        per_key_map: dict[str, RGB] | None,
    ) -> None:
        now = time.monotonic()
        if (now - dev._last_send_time) < 0.028:  # Cap at ~35 Hz so 8051 MCU never saturates/freezes
            return
        pkt = build_hydra10_packet(zone_color, per_key_map)
        # Try cached handle first; if multi-collection, find the collection supporting Report ID 0x06
        handles = [dev._handle] + [h for h in dev._handles if h is not dev._handle]
        for h in handles:
            if h is None:
                continue
            try:
                res = h.send_feature_report(pkt)
                if res >= 0:
                    dev._handle = h
                    dev._last_send_time = now
                    return
            except Exception:
                continue

    @staticmethod
    def _send_lamparray(
        dev: DirectHidDevice, zone_color: RGB, per_key_colors: list[RGB] | None
    ) -> None:
        if not per_key_colors:
            pkt = bytearray(9)
            pkt[0] = LAMP_RANGE_UPDATE_ID
            pkt[1] = 0x01
            struct.pack_into("<HH", pkt, 2, 0, max(0, dev.led_count - 1))
            pkt[6] = zone_color[0] & 0xFF
            pkt[7] = zone_color[1] & 0xFF
            pkt[8] = zone_color[2] & 0xFF
            dev._handle.send_feature_report(bytes(pkt) + b"\xFF")
            return

        total = min(dev.led_count, len(per_key_colors))
        chunk_size = 8
        for start in range(0, total, chunk_size):
            batch = per_key_colors[start : start + chunk_size]
            count = len(batch)
            pkt = bytearray(2 + 8 * 2 + 8 * 4)
            pkt[0] = LAMP_MULTI_UPDATE_ID
            pkt[1] = count & 0xFF
            pkt[2] = 0x01 if (start + count >= total) else 0x00
            for i in range(count):
                struct.pack_into("<H", pkt, 3 + i * 2, start + i)
            col_offset = 3 + 16
            for i, (r, g, b) in enumerate(batch):
                off = col_offset + i * 4
                pkt[off] = r & 0xFF
                pkt[off + 1] = g & 0xFF
                pkt[off + 2] = b & 0xFF
                pkt[off + 3] = 0xFF
            dev._handle.send_feature_report(bytes(pkt))

    @staticmethod
    def _send_qmk_via(dev: DirectHidDevice, zone_color: RGB) -> None:
        h, s, v = _rgb_to_qmk_hs_v(*zone_color)
        pkt_bright = bytearray(33)
        pkt_bright[0] = 0x00
        pkt_bright[1] = VIA_CMD_LIGHTING_SET_VALUE
        pkt_bright[2] = VIA_RGBLIGHT_BRIGHTNESS
        pkt_bright[3] = v
        dev._handle.write(bytes(pkt_bright))

        pkt_color = bytearray(33)
        pkt_color[0] = 0x00
        pkt_color[1] = VIA_CMD_LIGHTING_SET_VALUE
        pkt_color[2] = VIA_RGBLIGHT_COLOR
        pkt_color[3] = h
        pkt_color[4] = s
        dev._handle.write(bytes(pkt_color))

    def get_brightness(self, disabled: set[str] | None = None) -> int | None:
        """Query brightness (0..3) from an active external keyboard if its protocol supports readback."""
        disabled = disabled or set()
        now = time.monotonic()
        for dev in self.devices:
            if dev.name in disabled or dev._handle is None:
                continue
            if dev.protocol == "QMK/VIA":
                if (now - getattr(dev, "_last_bright_poll", 0.0)) < 1.0:
                    continue
                setattr(dev, "_last_bright_poll", now)
                try:
                    pkt = bytearray(33)
                    pkt[0] = 0x00
                    pkt[1] = VIA_CMD_LIGHTING_GET_VALUE
                    pkt[2] = VIA_RGBLIGHT_BRIGHTNESS
                    dev._handle.write(bytes(pkt))
                    resp = dev._handle.read(32, timeout_ms=20)
                    if resp and len(resp) >= 3 and resp[0] == VIA_CMD_LIGHTING_GET_VALUE:
                        v = int(resp[2])
                        if v < 10:
                            return 0
                        if v < 110:
                            return 1
                        if v < 200:
                            return 2
                        return 3
                except Exception:
                    pass
        return None

    @staticmethod
    def _send_asus_hid(dev: DirectHidDevice, zone_color: RGB) -> None:
        pkt = bytearray(65)
        pkt[0] = 0x5D
        pkt[1] = 0xB3
        pkt[2] = 0x00
        pkt[3] = 0x00
        pkt[4] = zone_color[0] & 0xFF
        pkt[5] = zone_color[1] & 0xFF
        pkt[6] = zone_color[2] & 0xFF
        pkt[7] = 0x01
        try:
            dev._handle.send_feature_report(bytes(pkt))
        except Exception:
            dev._handle.write(bytes(pkt))

    @staticmethod
    def _send_razer_hid(dev: DirectHidDevice, zone_color: RGB) -> None:
        pkt = bytearray(91)
        pkt[0] = 0x00
        pkt[1] = 0x00
        pkt[2] = 0x1F
        pkt[6] = 0x06
        pkt[7] = 0x0F
        pkt[8] = 0x02
        pkt[9] = 0x01
        pkt[10] = 0x00
        pkt[11] = 0x01
        pkt[14] = 0x01
        pkt[15] = zone_color[0] & 0xFF
        pkt[16] = zone_color[1] & 0xFF
        pkt[17] = zone_color[2] & 0xFF
        pkt[89] = _razer_crc(pkt[1:])
        dev._handle.send_feature_report(bytes(pkt))

    @staticmethod
    def _send_logitech_hidpp(dev: DirectHidDevice, zone_color: RGB) -> None:
        # Logitech HID++ 2.0 long report (supports USB, Lightspeed 2.4GHz receiver slots 1-3, and Bluetooth)
        for dev_idx in (0xFF, 0x01, 0x02):
            pkt = bytearray(20)
            pkt[0] = 0x11
            pkt[1] = dev_idx
            pkt[2] = 0x0A
            pkt[3] = 0x3A
            pkt[4] = 0x00
            pkt[5] = 0x01
            pkt[6] = zone_color[0] & 0xFF
            pkt[7] = zone_color[1] & 0xFF
            pkt[8] = zone_color[2] & 0xFF
            try:
                dev._handle.write(bytes(pkt))
            except Exception:
                pass

    @staticmethod
    def _send_steelseries_hid(dev: DirectHidDevice, zone_color: RGB) -> None:
        pkt = bytearray(65)
        pkt[0] = 0x00
        pkt[1] = 0x21
        pkt[2] = 0xFF
        pkt[3] = zone_color[0] & 0xFF
        pkt[4] = zone_color[1] & 0xFF
        pkt[5] = zone_color[2] & 0xFF
        try:
            dev._handle.send_feature_report(bytes(pkt))
        except Exception:
            dev._handle.write(bytes(pkt))

    @staticmethod
    def _send_vendor_rgb_hid(dev: DirectHidDevice, zone_color: RGB) -> None:
        pkt = bytearray(65)
        pkt[0] = 0x00
        pkt[1] = 0x07
        pkt[2] = 0x01
        pkt[3] = zone_color[0] & 0xFF
        pkt[4] = zone_color[1] & 0xFF
        pkt[5] = zone_color[2] & 0xFF
        pkt[6] = 0xFF
        try:
            dev._handle.write(bytes(pkt))
        except Exception:
            dev._handle.send_feature_report(bytes(pkt))

    def close(self) -> None:
        for dev in self.devices:
            handles = list(dev._handles) if dev._handles else ([dev._handle] if dev._handle else [])
            for h in handles:
                try:
                    h.close()
                except Exception:
                    pass
            dev._handle = None
            dev._handles.clear()
        self.devices.clear()
