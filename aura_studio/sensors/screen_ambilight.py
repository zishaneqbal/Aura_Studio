"""Fast screen color sampling for Screen Ambilight mode using mss + numpy."""

from __future__ import annotations

import colorsys
from typing import Optional, Tuple

import numpy as np

RGB = Tuple[int, int, int]


class ScreenAmbilightSensor:
    """Samples the primary monitor at high speed with exponential smoothing."""

    def __init__(self) -> None:
        self._sct = None
        self._smoothed: Tuple[float, float, float] = (0.0, 212.0, 255.0)

    def _ensure_sct(self) -> bool:
        if self._sct is not None:
            return True
        try:
            import mss  # type: ignore

            self._sct = mss.mss()
            return True
        except Exception:
            return False

    def sample(self, smoothing: float = 0.25) -> RGB:
        if not self._ensure_sct():
            return (0, 212, 255)
        try:
            monitor = self._sct.monitors[1]
            shot = self._sct.grab(monitor)
            # BGRA buffer -> downsample by stride 24 for ultra-low CPU
            arr = np.frombuffer(shot.raw, dtype=np.uint8).reshape(shot.height, shot.width, 4)
            sub = arr[::24, ::24, :3]  # B, G, R
            b_mean = float(np.mean(sub[:, :, 0]))
            g_mean = float(np.mean(sub[:, :, 1]))
            r_mean = float(np.mean(sub[:, :, 2]))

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
