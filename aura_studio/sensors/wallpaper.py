"""Windows 11 desktop wallpaper path detection & distinct vibrant palette extraction."""

import colorsys
import ctypes
import os
import threading
import time
from pathlib import Path

from PySide6.QtCore import QCoreApplication, Qt
from PySide6.QtGui import QImage, QImageReader

RGB = tuple[int, int, int]

SPI_GETDESKWALLPAPER = 0x0073

def get_windows_wallpaper_path() -> Path | None:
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

def extract_wallpaper_palette(image_path: Path, count: int = 4) -> list[RGB]:
    """Extract distinct, vibrant accent colors from a wallpaper image using Qt QImage."""
    try:
        reader = QImageReader(str(image_path))
        reader.setDecideFormatFromContent(True)
        img = reader.read()
        if img.isNull():
            return [(0, 212, 255)]
        small = img.scaled(
            80,
            80,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        ).convertToFormat(QImage.Format.Format_RGB888)

        w = small.width()
        h = small.height()
        bpl = small.bytesPerLine()
        bits = small.constBits()
        data = memoryview(bits) if isinstance(bits, memoryview) else bytes(bits)

        # Quantize into 4-bit-per-channel buckets (16x16x16) for clean dominant color clusters
        buckets: dict[int, list[int]] = {}
        for y in range(h):
            row_off = y * bpl
            for x in range(w):
                idx = row_off + x * 3
                r = data[idx]
                g = data[idx + 1]
                b = data[idx + 2]
                key = ((r >> 4) << 8) | ((g >> 4) << 4) | (b >> 4)
                acc = buckets.get(key)
                if acc is None:
                    buckets[key] = [1, r, g, b]
                else:
                    acc[0] += 1
                    acc[1] += r
                    acc[2] += g
                    acc[3] += b

        candidates: list[tuple[float, RGB]] = []
        for freq, r_sum, g_sum, b_sum in buckets.values():
            r = r_sum // freq
            g = g_sum // freq
            b = b_sum // freq
            _, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
            if v < 0.08:
                continue
            # Strongly favor saturated, colorful accents over gray/black/white
            vibrancy = (s ** 1.6) * (0.35 + 0.65 * v)
            score = freq * (0.05 + vibrancy * 4.0)
            if s < 0.18:
                score *= 0.12
            candidates.append((score, (r, g, b)))

        candidates.sort(key=lambda x: x[0], reverse=True)

        # Pick truly distinct colors (wide RGB distance) so similar shades don't repeat
        picked: list[RGB] = []
        for _, raw_rgb in candidates:
            h_v, s, v = colorsys.rgb_to_hsv(raw_rgb[0] / 255.0, raw_rgb[1] / 255.0, raw_rgb[2] / 255.0)
            if s >= 0.18:
                s = min(1.0, max(0.40, s * 1.2))
                v = max(0.88, v)
            else:
                v = max(0.55, min(0.92, v * 1.4))
            nr, ng, nb = colorsys.hsv_to_rgb(h_v, s, v)
            norm_rgb = (int(nr * 255), int(ng * 255), int(nb * 255))
            if all(_color_dist_sq(norm_rgb, existing) >= 5200 for existing in picked):
                picked.append(norm_rgb)
                if len(picked) >= count:
                    break

        # Fill remaining slots if wallpaper is monochromatic
        if len(picked) < count:
            for _, raw_rgb in candidates:
                h_v, s, v = colorsys.rgb_to_hsv(raw_rgb[0] / 255.0, raw_rgb[1] / 255.0, raw_rgb[2] / 255.0)
                if s >= 0.18:
                    v = max(0.88, v)
                    s = min(1.0, s * 1.15)
                nr, ng, nb = colorsys.hsv_to_rgb(h_v, s, v)
                norm_rgb = (int(nr * 255), int(ng * 255), int(nb * 255))
                if all(_color_dist_sq(norm_rgb, existing) >= 1800 for existing in picked):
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
        self._last_sig: tuple[str, float, int] | None = None
        self._lock = threading.Lock()
        self._polling = False
        self._palette: list[RGB] = [(0, 212, 255), (120, 90, 255)]

    def get_palette(self, active: bool = True) -> list[RGB]:
        if active:
            now = time.monotonic()
            if (
                QCoreApplication.instance() is not None
                and (now - self._last_check) >= self.poll_interval
                and not self._polling
            ):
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
