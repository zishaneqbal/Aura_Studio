"""Universal laptop keyboard backlight & RGB backend supporting all major brands.

Supports detection AND brightness/RGB control for:
1. ASUS (ATKACPI / WMI / ASUS Aura HID)
2. Lenovo Legion / LOQ / IdeaPad / ThinkPad (WMI & ITE 8295/8910 HID)
3. HP Omen / Victus / Pavilion (WMI hpqBIntM & HP HID)
4. Acer Predator / Nitro (WMI AcerGamingFunction / WMID_Gaming_RGB_KB)
5. Samsung Galaxy Book / Odyssey (Samsung WMI / SABI & Samsung HID 0x04E8)
6. MSI / SteelSeries / Mystic Light (USB HID)
7. Dell / Alienware (AlienFX HID)
8. Razer Blade (Razer HID 0x1532)
9. ITE / Clevo / Tongfang / Gigabyte / AORUS (VID 0x048D HID)
10. Windows 11 Built-in HID LampArray (UsagePage 0x59)
"""

from __future__ import annotations

import struct
from typing import Optional

from .asus_acpi import AsusAcpiBackend


def get_laptop_manufacturer() -> str:
    """Return the system manufacturer string via Windows Registry (with WMI fallback)."""
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\BIOS"
        ) as key:
            val, _ = winreg.QueryValueEx(key, "SystemManufacturer")
            if isinstance(val, str) and val.strip():
                return val.strip()
    except Exception:
        pass
    try:
        import win32com.client  # type: ignore

        wmi = win32com.client.GetObject(r"winmgmts:\\.\root\cimv2")
        for cs in wmi.InstancesOf("Win32_ComputerSystem"):
            return (getattr(cs, "Manufacturer", "") or "").strip()
    except Exception:
        pass
    return ""


class UniversalLaptopBackend:
    """Multi-brand laptop RGB & backlight controller."""

    def __init__(self) -> None:
        self.backend_name: str = "Preview Only"
        self.connected: bool = False
        self.manufacturer: str = get_laptop_manufacturer()
        self._asus = AsusAcpiBackend()
        self._hid_dev = None
        self._hid_proto: str = ""
        self._lamp_count: int = 104
        self._wmi_obj = None
        self._wmi_brand: str = ""
        self._last_error: str = ""
        self.probe()

    @property
    def last_error(self) -> str:
        return self._last_error or self._asus.last_error

    def probe(self) -> bool:
        """Detect any supported built-in laptop keyboard lighting interface."""
        self.close()

        # 1. ASUS (ATKACPI / WMI / ASUS Aura HID)
        if self._asus.probe():
            self.backend_name = self._asus.backend_name
            self.connected = True
            self._last_error = ""
            return True

        # 2. Brand-specific WMI interfaces (Lenovo / Acer / HP / Samsung)
        if self._probe_wmi_brands():
            self.connected = True
            return True

        # 3. Internal laptop USB HID RGB controllers
        if self._probe_laptop_hid():
            self.connected = True
            return True

        if self.manufacturer:
            self.backend_name = f"{self.manufacturer} (Preview)"
        else:
            self.backend_name = "Preview Only"
        self.connected = False
        return False

    def _probe_wmi_brands(self) -> bool:
        try:
            import win32com.client  # type: ignore

            wmi = win32com.client.GetObject(r"winmgmts:\\.\root\wmi")

            # Lenovo Legion / LOQ / Gaming / ThinkPad WMI
            for cls_name in ("LENOVO_GAMEZONE_DATA", "LENOVO_LIGHTING_METHOD", "LENOVO_KEYBOARD_BACKLIGHT"):
                try:
                    insts = list(wmi.InstancesOf(cls_name))
                    if insts:
                        self._wmi_obj = insts[0]
                        self._wmi_brand = "Lenovo"
                        self.backend_name = "Lenovo WMI"
                        return True
                except Exception:
                    pass

            # Acer Predator / Nitro WMI
            for cls_name in ("AcerGamingFunction", "WMID_Gaming_RGB_KB"):
                try:
                    insts = list(wmi.InstancesOf(cls_name))
                    if insts:
                        self._wmi_obj = insts[0]
                        self._wmi_brand = "Acer"
                        self.backend_name = "Acer WMI"
                        return True
                except Exception:
                    pass

            # HP Omen / Victus / Pavilion WMI
            for cls_name in ("hpqBIntM", "HP_BIOS_KbdBacklight"):
                try:
                    insts = list(wmi.InstancesOf(cls_name))
                    if insts:
                        self._wmi_obj = insts[0]
                        self._wmi_brand = "HP"
                        self.backend_name = "HP WMI"
                        return True
                except Exception:
                    pass

            # Samsung Galaxy Book / Odyssey WMI
            for cls_name in ("SamsungKeyboardBacklight", "SamsungSabi", "SABI"):
                try:
                    insts = list(wmi.InstancesOf(cls_name))
                    if insts:
                        self._wmi_obj = insts[0]
                        self._wmi_brand = "Samsung"
                        self.backend_name = "Samsung WMI"
                        return True
                except Exception:
                    pass
        except Exception as exc:
            self._last_error = f"WMI probe: {exc}"
        return False

    def _probe_laptop_hid(self) -> bool:
        try:
            import hid  # type: ignore

            laptop_vids = {
                0x048D: "ITE RGB",
                0x1462: "MSI Mystic Light",
                0x1038: "MSI SteelSeries",
                0x187C: "Alienware AlienFX",
                0x0D62: "Alienware HID",
                0x03F0: "HP Omen",
                0x103C: "HP Backlight",
                0x1532: "Razer Blade",
                0x04E8: "Samsung Backlight",
            }
            all_hid = list(hid.enumerate())

            # Pass 1: Known internal laptop vendor HID interfaces
            for info in all_hid:
                vid = int(info.get("vendor_id", 0))
                up = int(info.get("usage_page", 0))
                if vid in laptop_vids and up >= 0xFF00:
                    try:
                        dev = hid.device()
                        dev.open_path(info["path"])
                        self._hid_dev = dev
                        self._hid_proto = laptop_vids[vid]
                        self.backend_name = f"{laptop_vids[vid]} HID"
                        return True
                    except Exception:
                        continue

            # Pass 2: Universal Windows 11 HID LampArray (UsagePage 0x59) for built-in keyboards
            for info in all_hid:
                up = int(info.get("usage_page", 0))
                bus = int(info.get("bus_type", 0))
                if up == 0x59 and bus != 2:
                    try:
                        dev = hid.device()
                        dev.open_path(info["path"])
                        self._hid_dev = dev
                        self._hid_proto = "LampArray"
                        self._lamp_count = 104
                        try:
                            attr = dev.get_feature_report(0x01, 32)
                            if attr and len(attr) >= 3:
                                self._lamp_count = max(1, min(512, struct.unpack_from("<H", bytes(attr), 1)[0]))
                            dev.send_feature_report(bytes([0x07, 0x00]))
                        except Exception:
                            pass
                        self.backend_name = "Built-in LampArray"
                        return True
                    except Exception:
                        continue
        except Exception as exc:
            self._last_error = f"Laptop HID probe: {exc}"
        return False

    def get_brightness(self) -> Optional[int]:
        """Read current built-in laptop keyboard backlight brightness (0..3) if supported."""
        if self._asus.connected:
            return self._asus.get_brightness()

        if self._hid_dev:
            try:
                if self._hid_proto == "ITE RGB":
                    rep = self._hid_dev.get_feature_report(0x09, 8)
                    if rep and len(rep) >= 3:
                        raw = int(rep[2])
                        if raw <= 2:
                            return 0
                        if raw <= 20:
                            return 1
                        if raw <= 38:
                            return 2
                        return 3
                elif self._hid_proto == "Samsung Backlight":
                    rep = self._hid_dev.get_feature_report(0x00, 8)
                    if rep and len(rep) >= 3:
                        return max(0, min(3, int(rep[2]) & 0x03))
            except Exception:
                pass

        if self._wmi_obj:
            try:
                method_map = {
                    "Lenovo": ("GetKeyboardBackLightStatus", "GetBacklightLevel", "GetKeyboardBacklight", "GetBacklightState"),
                    "Acer": ("GetGamingKBBacklight", "GetKeyboardBacklight", "GetBacklightLevel"),
                    "HP": ("GetKeyboardBacklight", "GetBacklightLevel"),
                    "Samsung": ("GetKeyboardBacklight", "GetBacklightLevel", "GetBrightness"),
                }
                for meth in method_map.get(self._wmi_brand, ()):
                    if hasattr(self._wmi_obj, meth):
                        val = getattr(self._wmi_obj, meth)()
                        if isinstance(val, int):
                            return max(0, min(3, val))
            except Exception:
                return None

        return None

    def set_brightness(self, level: int) -> bool:
        """Set built-in laptop keyboard backlight brightness (0=Off, 1=Low, 2=Mid, 3=Full)."""
        level = max(0, min(3, int(level)))
        if self._asus.connected:
            return self._asus.set_brightness(level)

        if self._hid_dev:
            try:
                if self._hid_proto == "ITE RGB":
                    pkt = bytes([0x09, 0x02, [0, 15, 30, 50][level], 0, 0, 0, 0, 0])
                    self._hid_dev.send_feature_report(pkt)
                    return True
                if self._hid_proto == "Samsung Backlight":
                    pkt = bytes([0x00, 0x78, level & 0x03, 0, 0, 0, 0, 0])
                    self._hid_dev.send_feature_report(pkt)
                    return True
            except Exception:
                return False

        if self._wmi_obj:
            try:
                if self._wmi_brand == "Lenovo":
                    for meth in ("SetKeyboardBackLightStatus", "SetBacklightLevel"):
                        if hasattr(self._wmi_obj, meth):
                            getattr(self._wmi_obj, meth)(level)
                            return True
                elif self._wmi_brand == "Acer":
                    for meth in ("SetGamingKBBacklight", "SetKeyboardBacklight"):
                        if hasattr(self._wmi_obj, meth):
                            getattr(self._wmi_obj, meth)(level)
                            return True
                elif self._wmi_brand == "HP":
                    if hasattr(self._wmi_obj, "SetKeyboardBacklight"):
                        self._wmi_obj.SetKeyboardBacklight(level)
                        return True
                    if hasattr(self._wmi_obj, "hpqBIOSInt128"):
                        val = [0x00, 0xA0, 0xC0, 0xFF][level]
                        self._wmi_obj.hpqBIOSInt128(0x20008, 0x1B, 0x04, [val, 0, 0, 0])
                        return True
                elif self._wmi_brand == "Samsung":
                    for meth in ("SetKeyboardBacklight", "SetBacklightLevel", "SetBrightness"):
                        if hasattr(self._wmi_obj, meth):
                            getattr(self._wmi_obj, meth)(level)
                            return True
            except Exception:
                return False

        return False

    def set_rgb(
        self,
        r: int,
        g: int,
        b: int,
        mode_name: str = "Static",
        speed_idx: int = 1,
        save: bool = False,
    ) -> bool:
        """Apply RGB color to built-in laptop keyboard."""
        if self._asus.connected:
            return self._asus.set_rgb(r, g, b, mode_name=mode_name, speed_idx=speed_idx, save=save)

        if self._wmi_obj:
            try:
                if self._wmi_brand == "Lenovo":
                    if hasattr(self._wmi_obj, "SetKeyboardLightStatus"):
                        self._wmi_obj.SetKeyboardLightStatus(1, 0, r & 0xFF, g & 0xFF, b & 0xFF)
                        return True
                elif self._wmi_brand == "Acer":
                    if hasattr(self._wmi_obj, "SetGamingRGBKB"):
                        self._wmi_obj.SetGamingRGBKB(0, 1, 100, r & 0xFF, g & 0xFF, b & 0xFF)
                        return True
                elif self._wmi_brand == "HP":
                    if hasattr(self._wmi_obj, "hpqBIOSInt128"):
                        # HP Omen 4-zone RGB command (0x20008, 0x1B, 0x05)
                        payload = [r & 0xFF, g & 0xFF, b & 0xFF] * 4
                        self._wmi_obj.hpqBIOSInt128(0x20008, 0x1B, 0x05, payload)
                        return True
            except Exception:
                pass

        if self._hid_dev:
            try:
                if self._hid_proto == "LampArray":
                    pkt = bytearray(10)
                    pkt[0] = 0x06
                    pkt[1] = 0x01
                    struct.pack_into("<HH", pkt, 2, 0, max(0, self._lamp_count - 1))
                    pkt[6] = r & 0xFF
                    pkt[7] = g & 0xFF
                    pkt[8] = b & 0xFF
                    pkt[9] = 0xFF
                    self._hid_dev.send_feature_report(bytes(pkt))
                    return True
                if self._hid_proto == "ITE RGB":
                    pkt = bytes([0x14, 0x00, 0x01, r & 0xFF, g & 0xFF, b & 0xFF, 0x00, 0x00])
                    self._hid_dev.send_feature_report(pkt)
                    return True
                if self._hid_proto == "Samsung Backlight":
                    lvl = 3 if (r + g + b) > 0 else 0
                    pkt = bytes([0x00, 0x78, lvl, r & 0xFF, g & 0xFF, b & 0xFF, 0, 0])
                    self._hid_dev.send_feature_report(pkt)
                    return True
                if self._hid_proto == "MSI SteelSeries":
                    pkt = bytearray(9)
                    pkt[0] = 0x01
                    pkt[1] = 0x41
                    pkt[2] = 0x01
                    pkt[3] = r & 0xFF
                    pkt[4] = g & 0xFF
                    pkt[5] = b & 0xFF
                    self._hid_dev.send_feature_report(bytes(pkt))
                    return True
                if self._hid_proto == "MSI Mystic Light":
                    pkt = bytearray(65)
                    pkt[0] = 0x52
                    pkt[1] = 0x26
                    pkt[2] = r & 0xFF
                    pkt[3] = g & 0xFF
                    pkt[4] = b & 0xFF
                    self._hid_dev.send_feature_report(bytes(pkt))
                    return True
                if self._hid_proto in ("Alienware AlienFX", "Alienware HID"):
                    pkt = bytearray(12)
                    pkt[0] = 0x02
                    pkt[1] = 0x03
                    pkt[4] = r & 0xFF
                    pkt[5] = g & 0xFF
                    pkt[6] = b & 0xFF
                    self._hid_dev.write(bytes(pkt))
                    return True
                if self._hid_proto in ("HP Omen", "HP Backlight"):
                    pkt = bytearray(65)
                    pkt[0] = 0x00
                    pkt[1] = 0xB2
                    pkt[2] = r & 0xFF
                    pkt[3] = g & 0xFF
                    pkt[4] = b & 0xFF
                    self._hid_dev.send_feature_report(bytes(pkt))
                    return True
                if self._hid_proto == "Razer Blade":
                    pkt = bytearray(91)
                    pkt[0] = 0x00
                    pkt[2] = 0x1F
                    pkt[6] = 0x06
                    pkt[7] = 0x0F
                    pkt[8] = 0x02
                    pkt[9] = 0x01
                    pkt[11] = 0x01
                    pkt[14] = 0x01
                    pkt[15] = r & 0xFF
                    pkt[16] = g & 0xFF
                    pkt[17] = b & 0xFF
                    crc = 0
                    for i in range(2, 88):
                        crc ^= pkt[i + 1]
                    pkt[89] = crc & 0xFF
                    self._hid_dev.send_feature_report(bytes(pkt))
                    return True
            except Exception as exc:
                self._last_error = f"Laptop HID RGB failed: {exc}"
                return False

        return False

    def close(self) -> None:
        self._asus.close()
        self._wmi_obj = None
        self._wmi_brand = ""
        if self._hid_dev is not None:
            try:
                self._hid_dev.close()
            except Exception:
                pass
            self._hid_dev = None
        self._hid_proto = ""
