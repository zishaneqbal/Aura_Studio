"""Interactive universal keyboard visual preview & per-key color painter."""

import time

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen, QPixmap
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
        self._chassis_cache: QPixmap | None = None
        self._chassis_cache_key: tuple[int, int, float] = (0, 0, 0.0)
        self._hovered_key: str | None = None
        self._click_ripples: dict[str, float] = {}
        self._sweep_start: float = 0.0
        self._sweep_tint: RGB = (147, 197, 253)
        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(16)
        self._anim_timer.timeout.connect(self._on_anim_tick)

    def _on_anim_tick(self) -> None:
        now = time.monotonic()
        expired = [k for k, ts in self._click_ripples.items() if (now - ts) >= 0.28]
        for k in expired:
            self._click_ripples.pop(k, None)
        sweep_active = self._sweep_start > 0.0 and (now - self._sweep_start) < 0.34
        if not sweep_active:
            self._sweep_start = 0.0
        if not self._click_ripples and not sweep_active:
            self._anim_timer.stop()
        self.update()

    def trigger_mode_sweep(self, tint: RGB | None = None) -> None:
        """Play a smooth left-to-right Optical Glass light sweep across keycaps on mode switch."""
        if tint is not None and len(tint) == 3:
            self._sweep_tint = (
                min(255, int(tint[0] * 0.55 + 115)),
                min(255, int(tint[1] * 0.55 + 125)),
                min(255, int(tint[2] * 0.55 + 140)),
            )
        else:
            self._sweep_tint = (147, 197, 253)
        self._sweep_start = time.monotonic()
        if not self._anim_timer.isActive():
            self._anim_timer.start()
        self.update()

    def _get_chassis_pixmap(self, w: int, h: int) -> QPixmap:
        dpr = max(1.0, float(self.devicePixelRatioF()))
        key = (w, h, dpr)
        if self._chassis_cache is not None and self._chassis_cache_key == key:
            return self._chassis_cache
        pm = QPixmap(int(round(w * dpr)), int(round(h * dpr)))
        pm.setDevicePixelRatio(dpr)
        pm.fill(QColor(0, 0, 0, 0))
        cp = QPainter(pm)
        cp.setRenderHint(QPainter.RenderHint.Antialiasing)
        # Optical Liquid Glass chassis background with top specular glare & prismatic edge
        cp.setBrush(QColor(12, 15, 23, 210))
        cp.setPen(QPen(QColor(255, 255, 255, 36), 1.4))
        cp.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), 14, 14)
        rim_grad = QLinearGradient(14, 0, max(15, w - 14), 0)
        rim_grad.setColorAt(0.0, QColor(255, 255, 255, 0))
        rim_grad.setColorAt(0.25, QColor(147, 197, 253, 85))
        rim_grad.setColorAt(0.50, QColor(255, 255, 255, 130))
        rim_grad.setColorAt(0.75, QColor(147, 197, 253, 85))
        rim_grad.setColorAt(1.0, QColor(255, 255, 255, 0))
        cp.setPen(QPen(rim_grad, 1.4))
        cp.drawLine(14, 2, max(14, w - 14), 2)
        cp.end()
        self._chassis_cache = pm
        self._chassis_cache_key = key
        return pm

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
        self.setMouseTracking(editable)
        self.setCursor(Qt.CursorShape.PointingHandCursor if editable else Qt.CursorShape.ArrowCursor)
        if not editable and self._hovered_key is not None:
            self._hovered_key = None
            self.setToolTip("")
            self.update()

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

    def mouseMoveEvent(self, event) -> None:
        if not self._per_key_editable:
            return
        pos = event.position()
        hit: str | None = None
        for key_name, rect in self._key_rects:
            if rect.contains(pos):
                hit = key_name
                break
        if hit != self._hovered_key:
            self._hovered_key = hit
            self.setToolTip(f"Click to paint {hit}" if hit else "")
            self.update()

    def leaveEvent(self, event) -> None:
        if self._hovered_key is not None:
            self._hovered_key = None
            self.setToolTip("")
            self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if not self._per_key_editable or event.button() != Qt.MouseButton.LeftButton:
            return
        pos = event.position()
        for key_name, rect in self._key_rects:
            if rect.contains(pos):
                self._click_ripples[key_name] = time.monotonic()
                if not self._anim_timer.isActive():
                    self._anim_timer.start()
                self.update()
                self.keyClicked.emit(key_name)
                break

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()
        if (w, h) != self._cached_size:
            self._rebuild_geometry(w, h)

        # Blit cached Optical Liquid Glass chassis background
        painter.drawPixmap(0, 0, self._get_chassis_pixmap(w, h))

        painter.setFont(self._key_font)
        scale = self._brightness
        border_alpha = min(255, 75 + int(180 * scale))
        text_alpha = min(255, 130 + int(125 * scale))
        now = time.monotonic() if (self._click_ripples or self._sweep_start > 0.0) else 0.0
        sweep_pos = -1.0
        sweep_fade = 0.0
        if self._sweep_start > 0.0:
            s_prog = (now - self._sweep_start) / 0.34
            if 0.0 <= s_prog < 1.0:
                s_ease = 1.0 - (1.0 - s_prog) ** 3
                sweep_pos = -0.12 + 1.24 * s_ease
                sweep_fade = (1.0 - s_prog) ** 0.75
        sr, sg, sb = self._sweep_tint
        kb_w = max(1.0, float(w))

        for key_name, rect in self._key_rects:
            raw_rgb = self._per_key_map.get(key_name, self._zone_color)
            r = int(raw_rgb[0] * scale)
            g = int(raw_rgb[1] * scale)
            b = int(raw_rgb[2] * scale)

            sweep_lvl = 0.0
            if sweep_fade > 0.0:
                kx = rect.center().x() / kb_w
                dx = (kx - sweep_pos) / 0.14
                # Avoid math.exp import via fast algebraic falloff (zero imports)
                band = 1.0 / (1.0 + dx * dx * dx * dx)
                sweep_lvl = band * sweep_fade

            is_hovered = self._per_key_editable and key_name == self._hovered_key
            glow_r = min(255, int(max(44, r) + sr * 0.45 * sweep_lvl))
            glow_g = min(255, int(max(50, g) + sg * 0.45 * sweep_lvl))
            glow_b = min(255, int(max(64, b) + sb * 0.45 * sweep_lvl))
            glow = QColor(glow_r, glow_g, glow_b, min(255, border_alpha + int(110 * sweep_lvl)))

            # Translucent Optical Liquid Glass keycap gradient (frosted top -> deep glass body)
            key_grad = QLinearGradient(rect.left(), rect.top(), rect.left(), rect.bottom())
            key_grad.setColorAt(
                0.0,
                QColor(
                    min(255, 36 + int(r * 0.56) + int(sr * 0.28 * sweep_lvl)),
                    min(255, 42 + int(g * 0.56) + int(sg * 0.28 * sweep_lvl)),
                    min(255, 56 + int(b * 0.56) + int(sb * 0.30 * sweep_lvl)),
                    195,
                ),
            )
            key_grad.setColorAt(
                1.0,
                QColor(
                    min(255, 12 + int(r * 0.36) + int(sr * 0.16 * sweep_lvl)),
                    min(255, 15 + int(g * 0.36) + int(sg * 0.16 * sweep_lvl)),
                    min(255, 22 + int(b * 0.36) + int(sb * 0.18 * sweep_lvl)),
                    218,
                ),
            )
            painter.setBrush(key_grad)
            if is_hovered:
                painter.setPen(QPen(QColor(225, 240, 255, 235), 1.9))
            elif sweep_lvl > 0.08:
                painter.setPen(QPen(glow, 1.55 + 0.55 * sweep_lvl))
            else:
                painter.setPen(QPen(glow, 1.45 + 0.20 * scale))
            painter.drawRoundedRect(rect, 6, 6)
            # Crisp top glass specular highlight on each keycap
            spec_a = 95 if is_hovered else min(230, 56 + int(75 * scale) + int(115 * sweep_lvl))
            painter.setPen(QPen(QColor(255, 255, 255, spec_a), 1.1))
            painter.drawLine(
                int(rect.left() + 4),
                int(rect.top() + 1),
                int(rect.right() - 4),
                int(rect.top() + 1),
            )

            # Click ripple feedback in editable mode
            rip_ts = self._click_ripples.get(key_name)
            if rip_ts is not None:
                prog = (now - rip_ts) / 0.28
                if 0.0 <= prog < 1.0:
                    ease = 1.0 - (1.0 - prog) ** 3
                    grow = ease * 3.5
                    alpha = int((1.0 - ease) * 210)
                    painter.setBrush(QColor(255, 255, 255, int(alpha * 0.25)))
                    painter.setPen(QPen(QColor(225, 240, 255, alpha), 1.6))
                    painter.drawRoundedRect(rect.adjusted(-grow, -grow, grow, grow), 6 + grow * 0.4, 6 + grow * 0.4)

            painter.setPen(QColor(235, 242, 252, text_alpha))
            label = _KEY_DISPLAY_LABELS.get(key_name, key_name if len(key_name) <= 5 else key_name[:4])
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, label)

            if key_name in self._lock_keys_active:
                painter.setBrush(QColor(52, 211, 153, 245))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawEllipse(QRectF(rect.right() - 8.5, rect.top() + 3.5, 5.0, 5.0))
