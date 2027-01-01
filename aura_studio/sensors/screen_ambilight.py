"""Fast screen color sampling for Screen Ambilight mode using mss."""

import colorsys
import importlib
import time

RGB = tuple[int, int, int]


class ScreenAmbilightSensor:
    """Samples the primary monitor at high speed with exponential smoothing."""

    def __init__(self) -> None:
        self._sct = None
        self._smoothed: tuple[float, float, float] = (0.0, 212.0, 255.0)
        self._last_grab: float = 0.0

    def _ensure_sct(self) -> bool:
        if self._sct is not None:
            return True
        try:
            import mss  # type: ignore

            # Disable GDI CAPTUREBLT on Windows so rapid BitBlt grabs do not make
            # the mouse cursor flicker (notably over sliders and hand cursors).
            # mss 10+ defines CAPTUREBLT in mss.windows.gdi; older versions in mss.windows.
            for mod_name in ("mss.windows.gdi", "mss.windows"):
                try:
                    mod = importlib.import_module(mod_name)
                    if hasattr(mod, "CAPTUREBLT"):
                        setattr(mod, "CAPTUREBLT", 0)
                except Exception:
                    pass

            self._sct = mss.mss()
            return True
        except Exception:
            return False

    def sample(self, smoothing: float = 0.25) -> RGB:
        now = time.monotonic()
        if (now - self._last_grab) < 0.032:
            return (int(self._smoothed[0]), int(self._smoothed[1]), int(self._smoothed[2]))
        if not self._ensure_sct():
            return (0, 212, 255)
        self._last_grab = now
        try:
            monitor = self._sct.monitors[1]
            shot = self._sct.grab(monitor)
            # BGRA buffer -> downsample by stride 24 for ultra-low CPU
            w = int(shot.width)
            h = int(shot.height)
            raw = memoryview(shot.raw)
            row_stride = w * 4
            px_step = 24 * 4
            b_sum = 0
            g_sum = 0
            r_sum = 0
            count = 0
            for y in range(0, h, 24):
                row_off = y * row_stride
                row_end = row_off + row_stride
                for idx in range(row_off, row_end, px_step):
                    b_sum += raw[idx]
                    g_sum += raw[idx + 1]
                    r_sum += raw[idx + 2]
                    count += 1
            if count <= 0:
                return (int(self._smoothed[0]), int(self._smoothed[1]), int(self._smoothed[2]))
            b_mean = b_sum / count
            g_mean = g_sum / count
            r_mean = r_sum / count

            # Normalize brightness so the keyboard Brightness slider (0-100%) controls intensity,
            # rather than dark-mode UIs making the keyboard look dim at 100% brightness.
            h, s, v = colorsys.rgb_to_hsv(r_mean / 255.0, g_mean / 255.0, b_mean / 255.0)
            s = min(1.0, s * 1.45)
            v = 0.15 if v < 0.04 else max(0.85, min(1.0, v * 2.4))
            r, g, b = colorsys.hsv_to_rgb(h, s, v)
            target = (r * 255.0, g * 255.0, b * 255.0)

            alpha = max(0.05, min(1.0, 1.0 - smoothing))
            sr = self._smoothed[0] + alpha * (target[0] - self._smoothed[0])
            sg = self._smoothed[1] + alpha * (target[1] - self._smoothed[1])
            sb = self._smoothed[2] + alpha * (target[2] - self._smoothed[2])
            self._smoothed = (sr, sg, sb)
            return (int(sr), int(sg), int(sb))
        except Exception:
            return (int(self._smoothed[0]), int(self._smoothed[1]), int(self._smoothed[2]))

    def close(self) -> None:
        if self._sct is not None:
            try:
                self._sct.close()
            except Exception:
                pass
            self._sct = None
