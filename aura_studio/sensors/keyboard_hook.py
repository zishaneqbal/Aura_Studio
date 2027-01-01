"""Global keystroke listener for instant reactive flash & per-key ripple effects."""

import ctypes
import threading
import time

_LLKHF_EXTENDED = 0x01
_WM_KEYDOWN = 0x0100
_WM_SYSKEYDOWN = 0x0104

_KEY_ALIAS_MAP: dict[str, str] = {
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
    "NUM_LOCK": "NLOCK",
    "SCROLL_LOCK": "SCRLK",
    "PRINT_SCREEN": "PRTSC",
    "INSERT": "INS",
    "DELETE": "DEL",
    "PAGE_UP": "PGUP",
    "PAGE_DOWN": "PGDN",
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

_VK_OEM_MAP: dict[int, str] = {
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

_VK_NUMPAD_MAP: dict[int, str] = {
    0x60: "NP0",
    0x61: "NP1",
    0x62: "NP2",
    0x63: "NP3",
    0x64: "NP4",
    0x65: "NP5",
    0x66: "NP6",
    0x67: "NP7",
    0x68: "NP8",
    0x69: "NP9",
    0x6A: "NP*",
    0x6B: "NP+",
    0x6D: "NP-",
    0x6E: "NP.",
    0x6F: "NP/",
    0x90: "NLOCK",
}

# Keys where the same Win32 VK code is shared between a dedicated key (extended=True)
# and a numpad key when NumLock is OFF (extended=False).
_VK_EXTENDED_SPLIT: dict[int, tuple[str, str]] = {
    # vk: (name_when_extended, name_when_not_extended)
    0x0D: ("NPENT", "ENTER"),
    0x24: ("HOME", "NP7"),
    0x26: ("UP", "NP8"),
    0x21: ("PGUP", "NP9"),
    0x25: ("LEFT", "NP4"),
    0x0C: ("NP5", "NP5"),
    0x27: ("RIGHT", "NP6"),
    0x23: ("END", "NP1"),
    0x28: ("DOWN", "NP2"),
    0x22: ("PGDN", "NP3"),
    0x2D: ("INS", "NP0"),
    0x2E: ("DEL", "NP."),
}

# Complete Win32 Virtual-Key -> Logical Key Name map for reliable GetAsyncKeyState polling
_WIN32_VK_MAP: dict[int, str] = {
    0x1B: "ESC",
    0x70: "F1", 0x71: "F2", 0x72: "F3", 0x73: "F4",
    0x74: "F5", 0x75: "F6", 0x76: "F7", 0x77: "F8",
    0x78: "F9", 0x79: "F10", 0x7A: "F11", 0x7B: "F12",
    0x2C: "PRTSC", 0x91: "SCRLK", 0x13: "PAUSE",
    0x2D: "INS", 0x2E: "DEL", 0x23: "END",
    0x08: "BACKSPACE",
    0x09: "TAB",
    0x14: "CAPS",
    0x0D: "ENTER",
    0xA0: "LSHIFT", 0xA1: "RSHIFT",
    0xA2: "CTRL", 0xA3: "RCTRL",
    0x5B: "WIN", 0x5C: "WIN", 0x5D: "MENU",
    0xA4: "ALT", 0xA5: "RALT",
    0x20: "SPACE",
    0x25: "LEFT", 0x26: "UP", 0x27: "RIGHT", 0x28: "DOWN",
    0x24: "HOME", 0x21: "PGUP", 0x22: "PGDN",
    **{vk: chr(vk) for vk in range(0x30, 0x3A)},  # 0-9
    **{vk: chr(vk) for vk in range(0x41, 0x5B)},  # A-Z
    **_VK_OEM_MAP,
    **_VK_NUMPAD_MAP,
}


_HOOK_EXCLUSIVE_VKS: frozenset[int] = frozenset(_VK_EXTENDED_SPLIT) | {
    0x10, 0x11, 0x12,
    0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5,
}


def resolve_win32_vk(vk: int, extended: bool = False, scan_code: int = 0) -> str:
    """Map a Win32 virtual key (+ extended flag & scan code) to the exact layout key name."""
    if vk in _VK_EXTENDED_SPLIT:
        ext_name, base_name = _VK_EXTENDED_SPLIT[vk]
        return ext_name if extended else base_name
    if vk in _VK_NUMPAD_MAP:
        return _VK_NUMPAD_MAP[vk]
    # Ignore fake Left Ctrl injected by Windows on AltGr (Right Alt) presses
    if vk == 0xA2 and scan_code == 0x21D:
        return ""
    if vk in (0x10, 0xA0, 0xA1):
        return "RSHIFT" if (vk == 0xA1 or scan_code == 0x36) else "LSHIFT"
    if vk in (0x11, 0xA2, 0xA3):
        return "RCTRL" if (vk == 0xA3 or extended) else "CTRL"
    if vk in (0x12, 0xA4, 0xA5):
        return "RALT" if (vk == 0xA5 or extended) else "ALT"
    return _WIN32_VK_MAP.get(vk, "")


class KeystrokeSensor:
    """Tracks global keypresses via pynput win32 hook (exact numpad/extended) and 10ms Win32 poll."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._last_press_time: float = 0.0
        self._key_times: dict[str, float] = {}
        self._listener = None
        self._hook_saw_event = False
        self._prev_down: dict[int, bool] = {}
        self._stop_event: threading.Event | None = None
        self._enabled = False
        self._poll_thread: threading.Thread | None = None
        self._stop_cleanup_thread: threading.Thread | None = None

    def set_active(self, enabled: bool) -> None:
        with self._state_lock:
            if enabled == self._enabled:
                return
            self._enabled = enabled
            if enabled:
                self._start_locked()
            else:
                self._stop_locked(wait=False)

    def start(self) -> None:
        with self._state_lock:
            self._start_locked()

    def _start_locked(self) -> None:
        cleanup_t = self._stop_cleanup_thread
        if cleanup_t is not None and cleanup_t.is_alive():
            cleanup_t.join(timeout=0.35)
        self._stop_cleanup_thread = None

        if self._stop_event is None or self._stop_event.is_set():
            stop_ev = threading.Event()
            self._stop_event = stop_ev
            self._poll_thread = threading.Thread(
                target=self._poll_loop, args=(stop_ev,), name="KeyPoll", daemon=True
            )
            self._poll_thread.start()

        if self._listener is not None:
            return
        try:
            from pynput import keyboard  # type: ignore

            def win32_filter(msg, data) -> bool:
                if not self._enabled:
                    return True
                try:
                    if msg in (_WM_KEYDOWN, _WM_SYSKEYDOWN):
                        vk = int(getattr(data, "vkCode", 0))
                        flags = int(getattr(data, "flags", 0))
                        scan = int(getattr(data, "scanCode", 0))
                        extended = bool(flags & _LLKHF_EXTENDED)
                        name = resolve_win32_vk(vk, extended=extended, scan_code=scan)
                        now = time.monotonic()
                        with self._lock:
                            self._hook_saw_event = True
                            self._last_press_time = now
                            if name:
                                self._key_times[name] = now
                except Exception:
                    pass
                return True

            def on_press(key) -> None:
                # Avoid overwriting exact win32_filter disambiguation (e.g. NP7 vs 7 or NPENT vs ENTER)
                if not self._enabled or self._hook_saw_event:
                    return
                now = time.monotonic()
                name = self._normalize_key(key)
                with self._lock:
                    self._last_press_time = now
                    if name:
                        self._key_times[name] = now

            self._listener = keyboard.Listener(
                on_press=on_press,
                win32_event_filter=win32_filter,
            )
            self._listener.daemon = True
            self._listener.start()
        except Exception:
            self._listener = None

    def stop(self) -> None:
        with self._state_lock:
            self._enabled = False
            thread = self._stop_locked(wait=True)
        if thread and thread.is_alive():
            thread.join(timeout=0.5)

    def _stop_locked(self, wait: bool) -> threading.Thread | None:
        if self._stop_event is not None:
            self._stop_event.set()
            self._stop_event = None
        thread = self._poll_thread
        if not wait:
            self._poll_thread = None
        listener = self._listener
        self._listener = None
        self._hook_saw_event = False
        if listener is not None:
            if wait:
                try:
                    listener.stop()
                except Exception:
                    pass
            else:
                def _stop_async() -> None:
                    try:
                        listener.stop()
                    except Exception:
                        pass

                t = threading.Thread(target=_stop_async, daemon=True)
                self._stop_cleanup_thread = t
                t.start()
        with self._lock:
            self._key_times.clear()
            self._prev_down.clear()
            self._last_press_time = 0.0
        return thread

    def _poll_loop(self, stop_ev: threading.Event) -> None:
        while not stop_ev.is_set() and self._enabled:
            self._poll_win32_keys(time.monotonic())
            if stop_ev.wait(0.01):
                break

    def _poll_win32_keys(self, now: float) -> None:
        """Poll Win32 GetAsyncKeyState across all Windows apps."""
        try:
            get_key = ctypes.windll.user32.GetAsyncKeyState
            get_key.argtypes = [ctypes.c_int]
            get_key.restype = ctypes.c_short
        except Exception:
            return

        # Once the low-level win32 hook is receiving events, skip VKs shared between
        # numpad and dedicated nav/enter keys so polling never lights the wrong twin.
        skip_hook_vks = self._hook_saw_event
        pressed_names = []
        for vk, name in _WIN32_VK_MAP.items():
            if skip_hook_vks and vk in _HOOK_EXCLUSIVE_VKS:
                continue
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

    def get_activity(self, decay_ms: int = 350) -> tuple[float, dict[str, float]]:
        """Return (global_intensity 0..1, {key_name: intensity 0..1})."""
        now = time.monotonic()
        self._poll_win32_keys(now)
        decay_s = max(0.05, decay_ms / 1000.0)
        with self._lock:
            elapsed = now - self._last_press_time
            global_intensity = max(0.0, 1.0 - (elapsed / decay_s)) if self._last_press_time > 0 else 0.0

            active_keys: dict[str, float] = {}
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
            # Check VK first so numpad keys (vk 0x60..0x6F) are not collapsed to top-row digits/symbols
            if hasattr(key, "vk") and key.vk is not None:
                vk = int(key.vk)
                if vk in _VK_NUMPAD_MAP:
                    return _VK_NUMPAD_MAP[vk]
                if 65 <= vk <= 90:
                    return chr(vk)
                if 48 <= vk <= 57:
                    return chr(vk)
                if vk in _VK_OEM_MAP:
                    return _VK_OEM_MAP[vk]
            if hasattr(key, "char") and key.char and ord(key.char) >= 32:
                return key.char.upper()
            if hasattr(key, "name") and key.name:
                raw = key.name.upper()
                return _KEY_ALIAS_MAP.get(raw, raw)
        except Exception:
            pass
        return ""
