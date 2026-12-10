"""Global keystroke listener for instant reactive flash & per-key ripple effects."""

from __future__ import annotations

import ctypes
import threading
import time
from typing import Dict, Optional

_KEY_ALIAS_MAP: Dict[str, str] = {
    "SHIFT": "LSHIFT",
    "SHIFT_L": "LSHIFT",
    "SHIFT_R": "RSHIFT",
    "CTRL": "CTRL",
    "CTRL_L": "CTRL",
    "CTRL_R": "RCTRL",
    "ALT": "ALT",
    "ALT_L": "ALT",
    "ALT_R": "RALT",
    "ALT_GR": "RALT",
    "CMD": "WIN",
    "CMD_L": "WIN",
    "CMD_R": "WIN",
    "CAPS_LOCK": "CAPS",
    "DELETE": "DEL",
    "RETURN": "ENTER",
    "ESCAPE": "ESC",
    "GRAVE": "`",
    "MINUS": "-",
    "EQUAL": "=",
    "BRACKETLEFT": "[",
    "BRACKETRIGHT": "]",
    "BACKSLASH": "\\",
    "SEMICOLON": ";",
    "APOSTROPHE": "'",
    "COMMA": ",",
    "PERIOD": ".",
    "SLASH": "/",
}

_VK_OEM_MAP: Dict[int, str] = {
    192: "`",
    189: "-",
    187: "=",
    219: "[",
    221: "]",
    220: "\\",
    186: ";",
    222: "'",
    188: ",",
    190: ".",
    191: "/",
}

# Complete Win32 Virtual-Key -> Logical Key Name map for reliable GetAsyncKeyState polling
_WIN32_VK_MAP: Dict[int, str] = {
    0x1B: "ESC",
    0x70: "F1", 0x71: "F2", 0x72: "F3", 0x73: "F4",
    0x74: "F5", 0x75: "F6", 0x76: "F7", 0x77: "F8",
    0x78: "F9", 0x79: "F10", 0x7A: "F11", 0x7B: "F12",
    0x2E: "DEL",
    0x08: "BACKSPACE",
    0x09: "TAB",
    0x14: "CAPS",
    0x0D: "ENTER",
    0xA0: "LSHIFT", 0xA1: "RSHIFT",
    0xA2: "CTRL", 0xA3: "RCTRL",
    0x5B: "WIN", 0x5C: "WIN",
    0xA4: "ALT", 0xA5: "RALT",
    0x20: "SPACE",
    0x25: "LEFT", 0x26: "UP", 0x27: "RIGHT", 0x28: "DOWN",
    0x24: "HOME", 0x21: "PGUP", 0x22: "PGDN",
    **{vk: chr(vk) for vk in range(0x30, 0x3A)},  # 0-9
    **{vk: chr(vk) for vk in range(0x41, 0x5B)},  # A-Z
    **_VK_OEM_MAP,
}


class KeystrokeSensor:
    """Tracks global keypresses via pynput hook and 10ms Win32 GetAsyncKeyState thread."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._last_press_time: float = 0.0
        self._key_times: Dict[str, float] = {}
        self._listener = None
        self._prev_down: Dict[int, bool] = {}
        self._running = False
        self._enabled = False
        self._poll_thread: Optional[threading.Thread] = None

    def set_active(self, enabled: bool) -> None:
        self._enabled = enabled

    def start(self) -> None:
        if not self._running:
            self._running = True
            self._poll_thread = threading.Thread(target=self._poll_loop, name="KeyPoll", daemon=True)
            self._poll_thread.start()

        if self._listener is not None:
            return
        try:
            from pynput import keyboard  # type: ignore

            def on_press(key) -> None:
                now = time.monotonic()
                name = self._normalize_key(key)
                with self._lock:
                    self._last_press_time = now
                    if name:
                        self._key_times[name] = now

            self._listener = keyboard.Listener(on_press=on_press)
            self._listener.daemon = True
            self._listener.start()
        except Exception:
            self._listener = None

    def stop(self) -> None:
        self._running = False
        if self._poll_thread and self._poll_thread.is_alive():
            self._poll_thread.join(timeout=0.5)
        self._poll_thread = None
        if self._listener is not None:
            try:
                self._listener.stop()
            except Exception:
                pass
            self._listener = None

    def _poll_loop(self) -> None:
        while self._running:
            if not self._enabled:
                time.sleep(0.15)
                continue
            self._poll_win32_keys(time.monotonic())
            time.sleep(0.01)

    def _poll_win32_keys(self, now: float) -> None:
        """Poll Win32 GetAsyncKeyState across all Windows apps."""
        try:
            get_key = ctypes.windll.user32.GetAsyncKeyState
            get_key.argtypes = [ctypes.c_int]
            get_key.restype = ctypes.c_short
        except Exception:
            return

        pressed_names = []
        for vk, name in _WIN32_VK_MAP.items():
            state = get_key(vk)
            is_down = bool(state & 0x8000)
            was_down = self._prev_down.get(vk, False)
            self._prev_down[vk] = is_down
            if is_down or (not was_down and (state & 0x0001)):
                pressed_names.append(name)

        if pressed_names:
            with self._lock:
                self._last_press_time = now
                for name in pressed_names:
                    self._key_times[name] = now

    def trigger_key(self, name: str) -> None:
        """Manually register a key press."""
        now = time.monotonic()
        norm = _KEY_ALIAS_MAP.get(name.upper(), name.upper())
        with self._lock:
            self._last_press_time = now
            if norm:
                self._key_times[norm] = now

    def get_activity(self, decay_ms: int = 350) -> tuple[float, Dict[str, float]]:
        """Return (global_intensity 0..1, {key_name: intensity 0..1})."""
        now = time.monotonic()
        self._poll_win32_keys(now)
        decay_s = max(0.05, decay_ms / 1000.0)
        with self._lock:
            elapsed = now - self._last_press_time
            global_intensity = max(0.0, 1.0 - (elapsed / decay_s)) if self._last_press_time > 0 else 0.0

            active_keys: Dict[str, float] = {}
            expired = []
            for k, ts in self._key_times.items():
                dt = now - ts
                if dt >= decay_s:
                    expired.append(k)
                else:
                    active_keys[k] = 1.0 - (dt / decay_s)
            for k in expired:
                del self._key_times[k]

        return global_intensity, active_keys

    @staticmethod
    def _normalize_key(key) -> str:
        try:
            if hasattr(key, "char") and key.char and ord(key.char) >= 32:
                return key.char.upper()
            if hasattr(key, "vk") and key.vk is not None:
                vk = int(key.vk)
                if 65 <= vk <= 90:
                    return chr(vk)
                if 48 <= vk <= 57:
                    return chr(vk)
                if vk in _VK_OEM_MAP:
                    return _VK_OEM_MAP[vk]
            if hasattr(key, "name") and key.name:
                raw = key.name.upper()
                return _KEY_ALIAS_MAP.get(raw, raw)
        except Exception:
            pass
        return ""
