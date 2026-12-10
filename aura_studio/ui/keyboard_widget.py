"""Interactive universal keyboard visual preview & per-key color painter."""

from __future__ import annotations

from typing import Dict, List, Tuple

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget

from aura_studio.effects.engine import KEYBOARD_KEY_ROWS

RGB = Tuple[int, int, int]

KEY_WIDTHS: Dict[str, float] = {
    "BACKSPACE": 2.0,
    "TAB": 1.5,
    "\\": 1.5,
    "CAPS": 1.75,
    "ENTER": 2.25,
    "LSHIFT": 2.25,
    "RSHIFT": 1.75,
    "CTRL": 1.25,
    "FN": 1.1,
    "WIN": 1.1,
    "ALT": 1.1,
    "SPACE": 5.8,
    "RALT": 1.1,
    "RCTRL": 1.1,
}


class KeyboardWidget(QWidget):
    """Renders a universal ANSI keyboard with liquid-glass keycaps and per-key painting."""

    keyClicked = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(140)
        self._zone_color: RGB = (0, 212, 255)
        self._per_key_map: Dict[str, RGB] = {}
        self._brightness: float = 1.0
        self._key_rects: List[Tuple[str, QRectF]] = []
        self._cached_size: Tuple[int, int] = (0, 0)
        self._per_key_editable: bool = False
        self._key_font = QFont("Segoe UI", 8, QFont.Bold)

    def set_editable(self, editable: bool) -> None:
        self._per_key_editable = editable
        self.setCursor(Qt.PointingHandCursor if editable else Qt.ArrowCursor)

    def update_colors(
        self,
        zone_color: RGB,
        per_key_map: Dict[str, RGB],
        brightness: float = 1.0,
    ) -> None:
        b = max(0.0, min(1.0, brightness))
        if (
            zone_color == self._zone_color
            and abs(b - self._brightness) < 0.005
            and per_key_map == self._per_key_map
        ):
            return
        self._zone_color = zone_color
        self._per_key_map = per_key_map
        self._brightness = b
        self.update()

    def _rebuild_geometry(self, w: int, h: int) -> None:
        self._cached_size = (w, h)
        self._key_rects.clear()
        pad = 14.0
        gap = 5.0
        rows = KEYBOARD_KEY_ROWS
        num_rows = len(rows)
        row_h = (h - pad * 2 - gap * (num_rows - 1)) / num_rows

        for r_idx, row in enumerate(rows):
            total_units = sum(KEY_WIDTHS.get(k, 1.0) for k in row)
            avail_w = w - pad * 2 - gap * (len(row) - 1)
            unit_w = avail_w / max(1.0, total_units)

            x = pad
            y = pad + r_idx * (row_h + gap)
            for key_name in row:
                kw = unit_w * KEY_WIDTHS.get(key_name, 1.0)
                self._key_rects.append((key_name, QRectF(x, y, kw, row_h)))
                x += kw + gap

    def mousePressEvent(self, event) -> None:
        if not self._per_key_editable or event.button() != Qt.LeftButton:
            return
        pos = event.position()
        for key_name, rect in self._key_rects:
            if rect.contains(pos):
                self.keyClicked.emit(key_name)
                break

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        w = self.width()
        h = self.height()
        if (w, h) != self._cached_size:
            self._rebuild_geometry(w, h)

        # Translucent liquid-glass chassis background
        painter.setBrush(QColor(12, 16, 28, 175))
        painter.setPen(QPen(QColor(255, 255, 255, 32), 1.4))
        painter.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), 13, 13)

        painter.setFont(self._key_font)
        scale = self._brightness
        border_alpha = 65 + int(190 * scale)
        text_alpha = 115 + int(140 * scale)

        for key_name, rect in self._key_rects:
            raw_rgb = self._per_key_map.get(key_name, self._zone_color)
            r = int(raw_rgb[0] * scale)
            g = int(raw_rgb[1] * scale)
            b = int(raw_rgb[2] * scale)

            glow = QColor(max(35, r), max(40, g), max(52, b), border_alpha)
            fill = QColor(
                18 + int(r * 0.45),
                21 + int(g * 0.45),
                29 + int(b * 0.45),
                210,
            )
            painter.setBrush(fill)
            painter.setPen(QPen(glow, 1.4))
            painter.drawRoundedRect(rect, 6, 6)

            painter.setPen(QColor(235, 242, 252, text_alpha))
            label = key_name if len(key_name) <= 5 else key_name[:4]
            painter.drawText(rect, Qt.AlignCenter, label)
