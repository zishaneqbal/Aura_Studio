"""Low-level ASUS TUF Gaming A15 RGB & Brightness control via ATKACPI / WMI / HID.

ASUS TUF Gaming A15 (FA506IH/II/IU, GTX 1650) exposes keyboard lighting via:
1. ASUS System Control Interface (\\\\.\\ATKACPI) IOCTL 0x0022240C -> DEVS method:
   - TUF_KB (0x00100056):
       arg1 = cmd | (mode << 8) | (r << 16) | (g << 24)
       arg2 = b | (speed << 8)
       where cmd = 0xB3 (apply) or 0xB4 (save),
             mode = 0 (Static), 1 (Breathing), 2 (Color Cycle), 10 (Strobe),
             speed = 0xE1 (Slow), 0xEB (Medium), 0xF5 (Fast)
   - TUF_KB_BRIGHTNESS (0x00050021):
       arg1 = 0 (Off), 1 (Low), 2 (Medium), 3 (High)
2. WMI fallback (root\\wmi -> AsusAtkWmi_WMNB.DEVS) for brightness/basic control.
3. USB HID fallback (VID 0x0B05) for Aura-compatible HID keyboards.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import struct
import sys
from typing import Optional, Tuple

# ASUS ACPI Method & Device IDs
METHOD_DEVS = 0x53564544  # "DEVS"
METHOD_DSTS = 0x53545344  # "DSTS"

DEV_TUF_KB = 0x00100056
DEV_TUF_KB2 = 0x0010005A
DEV_TUF_KB_BRIGHTNESS = 0x00050021

# ATKACPI IOCTL: CTL_CODE(FILE_DEVICE_UNKNOWN=0x22, 0x903, METHOD_BUFFERED=0, FILE_ANY_ACCESS=0)
IOCTL_ATKACPI = 0x0022240C

GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 0x00000001
FILE_SHARE_WRITE = 0x00000002
OPEN_EXISTING = 3
INVALID_HANDLE_VALUE = wintypes.HANDLE(-1).value

if sys.platform == "win32":
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel32.CreateFileW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    ]
    _kernel32.CreateFileW.restype = wintypes.HANDLE
    _kernel32.DeviceIoControl.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
        wintypes.LPVOID,
    ]
    _kernel32.DeviceIoControl.restype = wintypes.BOOL
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _kernel32.CloseHandle.restype = wintypes.BOOL
else:  # pragma: no cover - non-Windows platforms
    _kernel32 = None

ASUS_MODE_MAP = {
    "Static": 0,
    "Breathing": 1,
    "Color Cycle": 2,
    "Strobe": 10,
}

ASUS_SPEED_VALUES = (0xE1, 0xEB, 0xF5)  # Slow, Medium, Fast
ASUS_VID = 0x0B05
ASUS_AURA_PIDS = {0x1866, 0x1869, 0x1854, 0x19B6, 0x1A30}


def is_admin() -> bool:
    """Return True if the current process has Windows Administrator privileges."""
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def relaunch_as_admin() -> bool:
    """Request UAC elevation to relaunch the application as Administrator."""
    try:
        params = " ".join(f'"{a}"' for a in sys.argv[1:])
        if getattr(sys, "frozen", False):
            cmd_params = params
        else:
            script = sys.argv[0]
            cmd_params = f'"{script}" {params}'.strip()
        ret = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", sys.executable, cmd_params, None, 1
        )
        return ret > 32
    except Exception:
        return False


def pack_tuf_rgb_args(
    r: int,
    g: int,
    b: int,
    mode: int = 0,
    speed_idx: int = 1,
    save: bool = False,
) -> Tuple[int, int]:
    """Pack TUF_KB (0x00100056) DEVS arguments (arg1, arg2)."""
    cmd = 0xB4 if save else 0xB3
    speed = ASUS_SPEED_VALUES[max(0, min(2, speed_idx))]
    r = max(0, min(255, int(r)))
    g = max(0, min(255, int(g)))
    b = max(0, min(255, int(b)))
    mode = max(0, min(255, int(mode)))

    arg1 = cmd | (mode << 8) | (r << 16) | (g << 24)
    arg2 = b | (speed << 8)
    return arg1, arg2


class AsusAcpiBackend:
    """Communicates with ASUS TUF A15 keyboard backlight hardware."""

    def __init__(self) -> None:
        self.backend_name: str = "Preview Only"
        self.connected: bool = False
        self._handle: Optional[int] = None
        self._wmi_wmnb = None
        self._hid_dev = None
        self._last_error: str = ""
        self.probe()

    @property
    def last_error(self) -> str:
        return self._last_error

    def probe(self) -> bool:
        """Detect available ASUS hardware control interface."""
        self.close()

        # 1. Try \\.\ATKACPI kernel driver (ASUS System Control Interface)
        if self._open_atkacpi():
            self.backend_name = "ASUS ATKACPI"
            self.connected = True
            self._last_error = ""
            return True

        # 2. Try WMI root\wmi -> AsusAtkWmi_WMNB
        if self._open_wmi():
            self.backend_name = "ASUS WMI"
            self.connected = True
            self._last_error = ""
            return True

        # 3. Try ASUS Aura USB HID
        if self._open_hid():
            self.backend_name = "ASUS Aura HID"
            self.connected = True
            self._last_error = ""
            return True

        self.backend_name = "Preview Only"
        self.connected = False
        return False

    def _open_atkacpi(self) -> bool:
        if _kernel32 is None:
            return False
        try:
            handle = _kernel32.CreateFileW(
                r"\\.\ATKACPI",
                GENERIC_READ | GENERIC_WRITE,
                FILE_SHARE_READ | FILE_SHARE_WRITE,
                None,
                OPEN_EXISTING,
                0,
                None,
            )
            if handle and handle != INVALID_HANDLE_VALUE:
                self._handle = handle
                return True
            err = ctypes.get_last_error()
            self._last_error = f"ATKACPI open failed (WinError {err})"
        except Exception as exc:
            self._last_error = f"ATKACPI error: {exc}"
        return False

    def _open_wmi(self) -> bool:
        try:
            import win32com.client  # type: ignore

            wmi = win32com.client.GetObject(r"winmgmts:\\.\root\wmi")
            instances = wmi.InstancesOf("AsusAtkWmi_WMNB")
            for inst in instances:
                self._wmi_wmnb = inst
                return True
            self._last_error = "AsusAtkWmi_WMNB not found in root\\wmi"
        except Exception as exc:
            self._last_error = f"WMI error: {exc}"
        return False

    def _open_hid(self) -> bool:
        try:
            import hid  # type: ignore

            for info in hid.enumerate(ASUS_VID):
                pid = info.get("product_id", 0)
                usage_page = info.get("usage_page", 0)
                if pid in ASUS_AURA_PIDS and usage_page in (0xFF31, 0xFF00, 0x0001):
                    dev = hid.device()
                    dev.open_path(info["path"])
                    self._hid_dev = dev
                    return True
        except Exception as exc:
            self._last_error = f"HID error: {exc}"
        return False

    def _ioctl_devs(self, dev_id: int, arg1: int, arg2: int = 0) -> bool:
        if not self._handle or _kernel32 is None:
            return False
        try:
            # ATKACPI packet: method_id (4B), payload_len (4B), dev_id (4B), arg1 (4B), arg2 (4B)
            payload = struct.pack("<III", dev_id, arg1 & 0xFFFFFFFF, arg2 & 0xFFFFFFFF)
            in_buf = struct.pack("<II", METHOD_DEVS, len(payload)) + payload
            out_buf = ctypes.create_string_buffer(64)
            bytes_ret = wintypes.DWORD(0)
            ok = _kernel32.DeviceIoControl(
                self._handle,
                IOCTL_ATKACPI,
                in_buf,
                len(in_buf),
                out_buf,
                len(out_buf),
                ctypes.byref(bytes_ret),
                None,
            )
            if not ok:
                self._last_error = f"IOCTL DEVS failed (WinError {ctypes.get_last_error()})"
            return bool(ok)
        except Exception as exc:
            self._last_error = f"IOCTL DEVS failed: {exc}"
            return False

    def _ioctl_dsts(self, dev_id: int) -> Optional[int]:
        if not self._handle or _kernel32 is None:
            return None
        try:
            payload = struct.pack("<I", dev_id)
            in_buf = struct.pack("<II", METHOD_DSTS, len(payload)) + payload
            out_buf = ctypes.create_string_buffer(64)
            bytes_ret = wintypes.DWORD(0)
            ok = _kernel32.DeviceIoControl(
                self._handle,
                IOCTL_ATKACPI,
                in_buf,
                len(in_buf),
                out_buf,
                len(out_buf),
                ctypes.byref(bytes_ret),
                None,
            )
            if ok and bytes_ret.value >= 4:
                return struct.unpack_from("<I", out_buf.raw, 0)[0]
        except Exception:
            pass
        return None

    def _wmi_devs(self, dev_id: int, arg1: int) -> bool:
        if not self._wmi_wmnb:
            return False
        try:
            self._wmi_wmnb.DEVS(dev_id, arg1 & 0xFFFFFFFF)
            return True
        except Exception as exc:
            self._last_error = f"WMI DEVS failed: {exc}"
            return False

    def _hid_set_color(self, r: int, g: int, b: int, mode: int = 0, speed_idx: int = 1) -> bool:
        if not self._hid_dev:
            return False
        try:
            # Standard ASUS Aura HID 0x5D packet (65 bytes including report ID 0x5D)
            pkt = bytearray(65)
            pkt[0] = 0x5D
            pkt[1] = 0xB3
            pkt[2] = 0x00  # zone
            pkt[3] = mode & 0xFF
            pkt[4] = r & 0xFF
            pkt[5] = g & 0xFF
            pkt[6] = b & 0xFF
            pkt[7] = speed_idx & 0xFF
            self._hid_dev.send_feature_report(bytes(pkt))
            return True
        except Exception as exc:
            self._last_error = f"HID send failed: {exc}"
            return False

    def get_brightness(self) -> Optional[int]:
        """Read current keyboard backlight brightness (0..3) from ASUS hardware."""
        val: Optional[int] = None
        if self._handle:
            val = self._ioctl_dsts(DEV_TUF_KB_BRIGHTNESS)
        elif self._wmi_wmnb:
            try:
                raw = self._wmi_wmnb.DSTS(DEV_TUF_KB_BRIGHTNESS)
                if isinstance(raw, int):
                    val = raw
            except Exception:
                val = None

        if val is None:
            return None
        if 0 <= val <= 3:
            return val
        if (val & 0x00010000) != 0:
            return val & 0x03
        return None

    def set_brightness(self, level: int) -> bool:
        """Set keyboard backlight brightness (0=Off, 1=Low, 2=Med, 3=High)."""
        level = max(0, min(3, int(level)))
        ctrl_param = 0x80 | level
        if self._handle:
            ok = self._ioctl_devs(DEV_TUF_KB_BRIGHTNESS, ctrl_param, 0)
            if not ok and level > 0:
                ok = self._ioctl_devs(DEV_TUF_KB_BRIGHTNESS, level, 0)
            return ok
        if self._wmi_wmnb:
            ok = self._wmi_devs(DEV_TUF_KB_BRIGHTNESS, ctrl_param)
            if not ok and level > 0:
                ok = self._wmi_devs(DEV_TUF_KB_BRIGHTNESS, level)
            return ok
        if self._hid_dev:
            try:
                pkt = bytearray(65)
                pkt[0] = 0x5A
                pkt[1] = 0xBA
                pkt[2] = 0xC5
                pkt[3] = 0xC4
                pkt[4] = level & 0xFF
                self._hid_dev.send_feature_report(bytes(pkt))
                return True
            except Exception as exc:
                self._last_error = f"HID brightness failed: {exc}"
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
        """Apply 1-zone RGB color/mode to the ASUS TUF A15 keyboard."""
        mode = ASUS_MODE_MAP.get(mode_name, 0)
        arg1, arg2 = pack_tuf_rgb_args(r, g, b, mode=mode, speed_idx=speed_idx, save=save)

        if self._handle:
            return self._ioctl_devs(DEV_TUF_KB, arg1, arg2)
        if self._wmi_wmnb:
            # WMI DEVS only accepts 2 uint32s (dev_id, arg1)
            return self._wmi_devs(DEV_TUF_KB, arg1)
        if self._hid_dev:
            return self._hid_set_color(r, g, b, mode=mode, speed_idx=speed_idx)
        return False

    def close(self) -> None:
        if self._handle and _kernel32 is not None:
            try:
                _kernel32.CloseHandle(self._handle)
            except Exception:
                pass
            self._handle = None
        self._wmi_wmnb = None
        if self._hid_dev:
            try:
                self._hid_dev.close()
            except Exception:
                pass
            self._hid_dev = None
