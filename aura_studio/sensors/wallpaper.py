"""Windows 11 desktop wallpaper path detection & distinct vibrant palette extraction."""

from __future__ import annotations

import colorsys
import ctypes
import os
import threading
import time
from pathlib import Path
from typing import List, Optional, Tuple

from PIL import Image

RGB = Tuple[int, int, int]

SPI_GETDESKWALLPAPER = 0x0073


def get_windows_wallpaper_path() -> Optional[Path]:
    """Query the current Windows 11 desktop wallpaper file path."""
    buf = ctypes.create_unicode_buffer(512)
    ok = ctypes.windll.user32.SystemParametersInfoW(SPI_GETDESKWALLPAPER, len(buf), buf, 0)
    if ok and buf.value:
        p = Path(buf.value)
        if p.exists() and p.is_file():
            return p

    # Check Windows 11 Themes CachedFiles (newest transcoded wallpaper)
    themes_dir = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Themes"
    cached_dir = themes_dir / "CachedFiles"
    if cached_dir.exists():
        try:
            imgs = sorted(
                (f for f in cached_dir.iterdir() if f.is_file()),
                key=lambda f: f.stat().st_mtime,
                reverse=True,
            )
            if imgs:
                return imgs[0]
        except OSError:
            pass

    transcoded = themes_dir / "TranscodedWallpaper"
    if transcoded.exists():
        return transcoded
    return None


def _color_dist_sq(c1: RGB, c2: RGB) -> int:
    return (c1[0] - c2[0]) ** 2 + (c1[1] - c2[1]) ** 2 + (c1[2] - c2[2]) ** 2


def extract_wallpaper_palette(image_path: Path, count: int = 4) -> List[RGB]:
    """Extract distinct, vibrant accent colors from a wallpaper image."""
    try:
        with Image.open(image_path) as img:
            small = img.convert("RGB").resize((80, 80), Image.Resampling.BILINEAR)
            quantized = small.quantize(colors=24, method=Image.Quantize.MEDIANCUT)
            palette_data = quantized.getpalette() or []
            color_counts = quantized.getcolors() or []

            candidates: List[Tuple[float, RGB]] = []
            for freq, idx in color_counts:
                base = idx * 3
                if base + 2 >= len(palette_data):
                    continue
                r, g, b = palette_data[base], palette_data[base + 1], palette_data[base + 2]
                h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
                if v < 0.08:
                    continue
                # Strongly favor saturated, colorful accents over gray/black/white
                vibrancy = (s ** 1.6) * (0.35 + 0.65 * v)
                score = freq * (0.05 + vibrancy * 4.0)
                if s < 0.18:
                    score *= 0.15
                candidates.append((score, (r, g, b)))

            candidates.sort(key=lambda x: x[0], reverse=True)

            # Pick distinct colors (minimum RGB distance) so palette isn't 4 identical shades
            picked: List[RGB] = []
            for _, raw_rgb in candidates:
                h, s, v = colorsys.rgb_to_hsv(raw_rgb[0] / 255.0, raw_rgb[1] / 255.0, raw_rgb[2] / 255.0)
                s = min(1.0, max(0.35, s * 1.2) if s > 0.12 else s)
                v = max(0.88, v)
                nr, ng, nb = colorsys.hsv_to_rgb(h, s, v)
                norm_rgb = (int(nr * 255), int(ng * 255), int(nb * 255))
                if all(_color_dist_sq(norm_rgb, existing) >= 2200 for existing in picked):
                    picked.append(norm_rgb)
                    if len(picked) >= count:
                        break

            # Fill remaining slots if wallpaper is monochromatic
            if len(picked) < count:
                for _, raw_rgb in candidates:
                    h, s, v = colorsys.rgb_to_hsv(raw_rgb[0] / 255.0, raw_rgb[1] / 255.0, raw_rgb[2] / 255.0)
                    v = max(0.88, v)
                    nr, ng, nb = colorsys.hsv_to_rgb(h, min(1.0, s * 1.15), v)
                    norm_rgb = (int(nr * 255), int(ng * 255), int(nb * 255))
                    if norm_rgb not in picked:
                        picked.append(norm_rgb)
                        if len(picked) >= count:
                            break

            return picked or [(0, 212, 255)]
    except Exception:
        return [(0, 212, 255)]


class WallpaperSensor:
    """Polls Windows 11 wallpaper on demand in a background thread."""

    def __init__(self, poll_interval: float = 3.0) -> None:
        self.poll_interval = poll_interval
        self._last_check = 0.0
        self._last_sig: Optional[Tuple[str, float, int]] = None
        self._lock = threading.Lock()
        self._polling = False
        self._palette: List[RGB] = [(0, 212, 255), (120, 90, 255)]

    def get_palette(self, active: bool = True) -> List[RGB]:
        if active:
            now = time.monotonic()
            if (now - self._last_check) >= self.poll_interval and not self._polling:
                self._last_check = now
                self._polling = True
                threading.Thread(target=self._poll_bg, daemon=True).start()
        with self._lock:
            return list(self._palette)

    def _poll_bg(self) -> None:
        try:
            path = get_windows_wallpaper_path()
            if not path:
                return
            try:
                st = path.stat()
                sig = (str(path), st.st_mtime, st.st_size)
            except OSError:
                sig = (str(path), 0.0, 0)

            if sig != self._last_sig:
                self._last_sig = sig
                pal = extract_wallpaper_palette(path, count=4)
                with self._lock:
                    self._palette = pal
        finally:
            self._polling = False
