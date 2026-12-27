"""Interactive universal keyboard visual preview & per-key color painter."""

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QWidget

from aura_studio.effects.layouts import KEYBOARD_LAYOUTS, is_gap_token, key_unit_width

RGB = tuple[int, int, int]

# Friendly compact labels for numpad / modifier keys in preview
_KEY_DISPLAY_LABELS: dict[str, str] = {
    "BACKSPACE": "BKSP",
    "LSHIFT": "SHFT",
    "RSHIFT": "SHFT",
    "RCTRL": "CTRL",
    "PRTSC": "PRTS",
    "SCRLK": "SCRL",
    "PAUSE": "PAUS",
    "NLOCK": "NUM",
    "NPENT": "ENT",
    "NP/": "/",
    "NP*": "*",
    "NP-": "-",
    "NP+": "+",
    "NP.": ".",
    "NP0": "0",
    "NP1": "1",
    "NP2": "2",
    "NP3": "3",
    "NP4": "4",
    "NP5": "5",
    "NP6": "6",
    "NP7": "7",
    "NP8": "8",
    "NP9": "9",
    "LEFT": "←",
    "RIGHT": "→",
    "UP": "↑",
    "DOWN": "↓",
}

class KeyboardWidget(QWidget):
    """Renders a universal ANSI keyboard with liquid-glass keycaps and per-key painting."""

    keyClicked = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(140)
        self._zone_color: RGB = (0, 212, 255)
        self._per_key_map: dict[str, RGB] = {}
        self._brightness: float = 1.0
        self._key_rects: list[tuple[str, QRectF]] = []
        self._cached_size: tuple[int, int] = (0, 0)
        self._per_key_editable: bool = False
        self._layout_id: str = "75%"
        self._key_font = QFont("Segoe UI", 8, QFont.Weight.Bold)
        self._lock_keys_active: set[str] = set()

    def set_lock_indicators(self, caps_on: bool, num_on: bool) -> None:
        active = set()
        if caps_on:
            active.add("CAPS")
        if num_on:
            active.add("NLOCK")
        if active != self._lock_keys_active:
            self._lock_keys_active = active
            self.update()

    @property
    def layout_id(self) -> str:
        return self._layout_id

    def set_layout(self, layout_id: str) -> None:
        if layout_id not in KEYBOARD_LAYOUTS or layout_id == self._layout_id:
            return
        self._layout_id = layout_id
        self._cached_size = (0, 0)
        pt = 7 if layout_id in ("96%", "100%") else 8
        self._key_font = QFont("Segoe UI", pt, QFont.Weight.Bold)
        self.update()

    def set_editable(self, editable: bool) -> None:
        self._per_key_editable = editable
        self.setCursor(Qt.CursorShape.PointingHandCursor if editable else Qt.CursorShape.ArrowCursor)

    def update_colors(
        self,
        zone_color: RGB,
        per_key_map: dict[str, RGB],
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
        gap = 4.0 if self._layout_id in ("96%", "100%") else 5.0
        spec = KEYBOARD_LAYOUTS.get(self._layout_id, KEYBOARD_LAYOUTS["75%"])
        rows = spec.rows
        overrides = spec.width_overrides
        num_rows = len(rows)
        row_h = (h - pad * 2 - gap * (num_rows - 1)) / max(1, num_rows)
        inner_w = max(10.0, w - pad * 2)

        tall_keys = {"NP+", "NPENT"} if self._layout_id in ("96%", "100%") else set()
        for r_idx, row in enumerate(rows):
            total_units = sum(key_unit_width(k, overrides) for k in row)
            unit_w = inner_w / max(1.0, total_units)

            x = pad
            y = pad + r_idx * (row_h + gap)
            for key_name in row:
                units = key_unit_width(key_name, overrides)
                slot_w = unit_w * units
                if not is_gap_token(key_name):
                    kw = max(4.0, slot_w - gap)
                    kh = (row_h * 2 + gap) if key_name in tall_keys else row_h
                    self._key_rects.append((key_name, QRectF(x + gap * 0.5, y, kw, kh)))
                x += slot_w

    def mousePressEvent(self, event) -> None:
        if not self._per_key_editable or event.button() != Qt.MouseButton.LeftButton:
            return
        pos = event.position()
        for key_name, rect in self._key_rects:
            if rect.contains(pos):
                self.keyClicked.emit(key_name)
                break

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()
        if (w, h) != self._cached_size:
            self._rebuild_geometry(w, h)

        # Optical Liquid Glass chassis background with top specular glare & prismatic edge
        painter.setBrush(QColor(12, 15, 23, 210))
        painter.setPen(QPen(QColor(255, 255, 255, 36), 1.4))
        painter.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), 14, 14)
        rim_grad = QLinearGradient(14, 0, max(15, w - 14), 0)
        rim_grad.setColorAt(0.0, QColor(255, 255, 255, 0))
        rim_grad.setColorAt(0.25, QColor(147, 197, 253, 85))
        rim_grad.setColorAt(0.50, QColor(255, 255, 255, 130))
        rim_grad.setColorAt(0.75, QColor(147, 197, 253, 85))
        rim_grad.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(rim_grad, 1.4))
        painter.drawLine(14, 2, max(14, w - 14), 2)

        painter.setFont(self._key_font)
        scale = self._brightness
        border_alpha = 65 + int(190 * scale)
        text_alpha = 115 + int(140 * scale)

        for key_name, rect in self._key_rects:
            raw_rgb = self._per_key_map.get(key_name, self._zone_color)
            r = int(raw_rgb[0] * scale)
            g = int(raw_rgb[1] * scale)
            b = int(raw_rgb[2] * scale)

            glow = QColor(max(38, r), max(44, g), max(58, b), border_alpha)
            fill = QColor(
                18 + int(r * 0.45),
                21 + int(g * 0.45),
                30 + int(b * 0.45),
                215,
            )
            painter.setBrush(fill)
            painter.setPen(QPen(glow, 1.35))
            painter.drawRoundedRect(rect, 6, 6)
            # Subtle top glass specular highlight on each keycap
            painter.setPen(QPen(QColor(255, 255, 255, 42 + int(45 * scale)), 1.0))
            painter.drawLine(
                int(rect.left() + 4),
                int(rect.top() + 1),
                int(rect.right() - 4),
                int(rect.top() + 1),
            )

            painter.setPen(QColor(235, 242, 252, text_alpha))
            label = _KEY_DISPLAY_LABELS.get(key_name, key_name if len(key_name) <= 5 else key_name[:4])
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, label)

            if key_name in self._lock_keys_active:
                painter.setBrush(QColor(52, 211, 153, 245))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawEllipse(QRectF(rect.right() - 8.5, rect.top() + 3.5, 5.0, 5.0))
