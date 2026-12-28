"""Liquid Glass QSS theme and Aura Studio multi-resolution vector logo."""

import tempfile
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPointF, QPropertyAnimation, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import QComboBox, QGraphicsOpacityEffect, QListView, QSlider

def _ensure_check_icon_path() -> str:
    """Create a crisp 32x32 checkmark PNG in temp dir for QCheckBox::indicator:checked."""
    out = Path(tempfile.gettempdir()) / "aura_studio_check.png"
    try:
        from PySide6.QtWidgets import QApplication
        if QApplication.instance() is not None:
            pm = QPixmap(32, 32)
            pm.fill(QColor(0, 0, 0, 0))
            p = QPainter(pm)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            pen = QPen(QColor("#FFFFFF"), 4.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            path = QPainterPath()
            path.moveTo(QPointF(7.5, 16.5))
            path.lineTo(QPointF(13.5, 22.5))
            path.lineTo(QPointF(24.5, 9.5))
            p.drawPath(path)
            p.end()
            pm.save(str(out), "PNG")
    except Exception:
        pass
    return out.as_posix()

def _ensure_chevron_icon_path() -> str:
    """Create a crisp 16x16 chevron-down PNG in temp dir for QComboBox::down-arrow."""
    out = Path(tempfile.gettempdir()) / "aura_studio_chevron.png"
    try:
        from PySide6.QtWidgets import QApplication
        if QApplication.instance() is not None:
            pm = QPixmap(16, 16)
            pm.fill(QColor(0, 0, 0, 0))
            p = QPainter(pm)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            pen = QPen(QColor("#C6CBD6"), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            path = QPainterPath()
            path.moveTo(QPointF(4.0, 6.0))
            path.lineTo(QPointF(8.0, 10.5))
            path.lineTo(QPointF(12.0, 6.0))
            p.drawPath(path)
            p.end()
            pm.save(str(out), "PNG")
    except Exception:
        pass
    return out.as_posix()

def create_aura_logo_pixmap(size: int = 40) -> QPixmap:
    """Draw a sleek, relatable Aura Studio RGB keyboard/prism logo."""
    pm = QPixmap(size, size)
    pm.fill(QColor(0, 0, 0, 0))
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    s = float(size)
    grad = QLinearGradient(0, 0, s, s)
    grad.setColorAt(0.0, QColor("#00D2FF"))
    grad.setColorAt(0.5, QColor("#7C5CFF"))
    grad.setColorAt(1.0, QColor("#FF2D92"))

    p.setBrush(QColor(13, 17, 28, 240))
    p.setPen(QPen(grad, max(1.6, s * 0.055)))
    margin = s * 0.06
    p.drawRoundedRect(QRectF(margin, margin, s - margin * 2, s - margin * 2), s * 0.24, s * 0.24)

    pad_x = s * 0.20
    pad_y = s * 0.28
    key_h = s * 0.12
    gap = s * 0.06
    row_colors = [
        [QColor("#00D2FF"), QColor("#38BDF8"), QColor("#6366F1")],
        [QColor("#7C5CFF"), QColor("#A855F7"), QColor("#EC4899")],
        [QColor("#00E676"), QColor("#00D2FF")],
    ]
    row_widths = [
        [0.24, 0.34, 0.30],
        [0.32, 0.26, 0.30],
        [0.24, 0.64],
    ]
    for r_idx, (cols, widths) in enumerate(zip(row_colors, row_widths)):
        y = pad_y + r_idx * (key_h + gap)
        x = pad_x
        row_avail = s - pad_x * 2 - gap * (len(cols) - 1)
        for c, w_frac in zip(cols, widths):
            kw = row_avail * w_frac
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c)
            p.drawRoundedRect(QRectF(x, y, kw, key_h), key_h * 0.4, key_h * 0.4)
            x += kw + gap

    p.end()
    return pm

def create_aura_logo_icon(size: int = 40) -> QIcon:
    """Return a multi-resolution QIcon so Windows taskbar and titlebar stay sharp."""
    icon = QIcon()
    for s in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(create_aura_logo_pixmap(s))
    return icon

AURA_DARK_QSS = """
QMainWindow {
    background-color: #080A12;
    color: #C6CBD6;
    font-family: "Inter", "Segoe UI Variable", "Segoe UI", sans-serif;
    font-size: 13px;
}

QWidget {
    color: #C6CBD6;
    font-family: "Inter", "Segoe UI Variable", "Segoe UI", sans-serif;
    font-size: 13px;
}

QDialog {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #10131D,
        stop:1 #080A12);
    color: #C6CBD6;
}

/* Level 1: Optical Glass Base Cards & Cobalt-Rim Interactive */
QFrame#GlassCard {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(255, 255, 255, 17),
        stop:0.25 rgba(255, 255, 255, 4),
        stop:0.55 rgba(23, 26, 37, 184),
        stop:1 rgba(12, 15, 23, 224));
    border: 1px solid rgba(255, 255, 255, 33);
    border-top: 1.5px solid rgba(255, 255, 255, 82);
    border-bottom: 1px solid rgba(255, 255, 255, 15);
    border-radius: 20px;
}

QFrame#GlassCard:hover {
    border: 1px solid rgba(59, 130, 246, 97);
    border-top: 1.5px solid rgba(147, 197, 253, 166);
}

/* Level 3: Optical Sidebar */
QFrame#SidebarCard {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(255, 255, 255, 24),
        stop:0.22 rgba(255, 255, 255, 5),
        stop:0.55 rgba(16, 19, 29, 240),
        stop:1 rgba(8, 10, 18, 250));
    border: 1px solid rgba(255, 255, 255, 46);
    border-top: 1.5px solid rgba(255, 255, 255, 112);
    border-bottom: 1px solid rgba(255, 255, 255, 18);
    border-radius: 20px;
}

/* Nested Child Sub-Card (no double-blur) */
QFrame#SubCard {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(255, 255, 255, 17),
        stop:0.35 rgba(255, 255, 255, 5),
        stop:1 rgba(23, 26, 37, 140));
    border: 1px solid rgba(255, 255, 255, 31);
    border-top: 1.5px solid rgba(255, 255, 255, 71);
    border-bottom: 1px solid rgba(255, 255, 255, 15);
    border-radius: 20px;
}

QLabel#Title {
    font-family: "Space Grotesk", "Inter", "Segoe UI Variable", "Segoe UI", sans-serif;
    font-size: 22px;
    font-weight: 700;
    color: #F5F6FA;
    letter-spacing: 1.4px;
}

QLabel#Subtitle {
    font-family: "Cascadia Mono", "Consolas", "Courier New", monospace;
    font-size: 11px;
    color: #949BAA;
    letter-spacing: 0.5px;
}

QLabel#SectionHeader {
    font-family: "Inter", "Segoe UI Variable", "Segoe UI", sans-serif;
    font-size: 11px;
    font-weight: 600;
    color: #F5F6FA;
    letter-spacing: 1.2px;
}

/* Graphite Pill Badge (bg-[#171A25] border-[#414655] text-[#C6CBD6] font-mono) */
QLabel#ValueBadge {
    font-family: "Cascadia Mono", "Consolas", "Courier New", monospace;
    background-color: #171A25;
    border: 1px solid #414655;
    border-radius: 13px;
    min-height: 20px;
    padding: 3px 12px;
    color: #C6CBD6;
    font-weight: 600;
    font-size: 11px;
}

/* Optical Glass Slab (.apple-glass-btn) - Full Pill Radius */
QPushButton {
    font-family: "Inter", "Segoe UI Variable", "Segoe UI", sans-serif;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(255, 255, 255, 28),
        stop:0.45 rgba(255, 255, 255, 9),
        stop:1 rgba(255, 255, 255, 4));
    color: #F5F6FA;
    border: 1px solid rgba(255, 255, 255, 46);
    border-top: 1.5px solid rgba(255, 255, 255, 107);
    border-bottom: 1px solid rgba(255, 255, 255, 20);
    border-radius: 17px;
    padding: 7px 16px;
    font-weight: 600;
}

QPushButton:hover {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(147, 197, 253, 56),
        stop:0.45 rgba(59, 130, 246, 30),
        stop:1 rgba(23, 28, 46, 200));
    border: 1px solid rgba(59, 130, 246, 135);
    border-top: 1.5px solid rgba(147, 197, 253, 185);
}

QPushButton:pressed {
    background: rgba(37, 99, 235, 62);
    border-color: rgba(147, 197, 253, 190);
}

/* Circular Icon Button */
QPushButton#IconBtn {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(255, 255, 255, 28),
        stop:0.45 rgba(255, 255, 255, 9),
        stop:1 rgba(255, 255, 255, 4));
    border: 1px solid rgba(255, 255, 255, 46);
    border-top: 1.5px solid rgba(255, 255, 255, 107);
    border-bottom: 1px solid rgba(255, 255, 255, 20);
    border-radius: 18px;
    padding: 0px;
    font-size: 16px;
}

QPushButton#IconBtn:hover {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(147, 197, 253, 82),
        stop:1 rgba(37, 99, 235, 52));
    border: 1px solid rgba(147, 197, 253, 185);
}

/* Highlighted Settings Icon Button when downloaded update is ready */
QPushButton#UpdateIconBtn {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(52, 211, 153, 215),
        stop:0.5 rgba(16, 185, 129, 175),
        stop:1 rgba(5, 150, 105, 190));
    color: #FFFFFF;
    border: 1px solid rgba(52, 211, 153, 220);
    border-top: 1.5px solid rgba(167, 243, 208, 235);
    border-bottom: 1px solid rgba(4, 120, 87, 165);
    border-radius: 18px;
    padding: 0px;
    font-size: 16px;
}

QPushButton#UpdateIconBtn:hover {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #6EE7B7,
        stop:0.5 #10B981,
        stop:1 #047857);
    border: 1px solid rgba(167, 243, 208, 235);
}

/* Interactive Optical Emerald Green Action (matches DangerBtn glass aesthetic) */
QPushButton#UpdateReadyBtn {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(16, 185, 129, 76),
        stop:1 rgba(6, 78, 59, 155));
    color: #6EE7B7;
    border: 1px solid rgba(52, 211, 153, 130);
    border-top: 1.5px solid rgba(167, 243, 208, 165);
    font-weight: 600;
}

QPushButton#UpdateReadyBtn:hover {
    background: rgba(16, 185, 129, 108);
    border-color: #34D399;
    color: #FFFFFF;
}

QPushButton#UpdateReadyBtn:disabled {
    color: rgba(110, 231, 183, 135);
    background: rgba(6, 78, 59, 95);
    border: 1px solid rgba(52, 211, 153, 75);
}

/* Refractive Cobalt CTA (#2563EB) */
QPushButton#AccentBtn {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #3B82F6,
        stop:0.45 #2563EB,
        stop:1 #1D4ED8);
    color: #FFFFFF;
    border: 1px solid rgba(59, 130, 246, 185);
    border-top: 1.5px solid rgba(147, 197, 253, 215);
    font-weight: 700;
}

QPushButton#AccentBtn:hover {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #60A5FA,
        stop:0.5 #3B82F6,
        stop:1 #1D4ED8);
}

QPushButton:disabled {
    color: rgba(198, 203, 214, 125);
    background: rgba(16, 19, 29, 175);
    border: 1px solid rgba(255, 255, 255, 28);
}

QPushButton#AccentBtn:disabled {
    color: rgba(245, 246, 250, 165);
    background: rgba(37, 99, 235, 85);
    border: 1px solid rgba(59, 130, 246, 115);
}

/* Interactive Rose Danger Action */
QPushButton#DangerBtn {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(244, 63, 94, 64),
        stop:1 rgba(136, 19, 55, 145));
    color: #FDA4AF;
    border: 1px solid rgba(244, 63, 94, 125);
    border-top: 1.5px solid rgba(253, 164, 175, 145);
}

QPushButton#DangerBtn:hover {
    background: rgba(244, 63, 94, 95);
    border-color: #F43F5E;
    color: #FFFFFF;
}

/* Colorful Optical Liquid Glass Action Buttons (Settings) */
QPushButton#CyanGlassBtn {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(6, 182, 212, 74),
        stop:1 rgba(14, 116, 144, 150));
    color: #67E8F9;
    border: 1px solid rgba(34, 211, 238, 125);
    border-top: 1.5px solid rgba(165, 243, 252, 165);
    font-weight: 600;
}

QPushButton#CyanGlassBtn:hover {
    background: rgba(6, 182, 212, 105);
    border-color: #22D3EE;
    color: #FFFFFF;
}

QPushButton#VioletGlassBtn {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(139, 92, 246, 76),
        stop:1 rgba(76, 29, 149, 155));
    color: #DDD6FE;
    border: 1px solid rgba(167, 139, 250, 125);
    border-top: 1.5px solid rgba(221, 214, 254, 165);
    font-weight: 600;
}

QPushButton#VioletGlassBtn:hover {
    background: rgba(139, 92, 246, 108);
    border-color: #A78BFA;
    color: #FFFFFF;
}

QPushButton#BlueGlassBtn {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(59, 130, 246, 74),
        stop:1 rgba(30, 58, 138, 155));
    color: #93C5FD;
    border: 1px solid rgba(96, 165, 250, 125);
    border-top: 1.5px solid rgba(191, 219, 254, 165);
    font-weight: 600;
}

QPushButton#BlueGlassBtn:hover {
    background: rgba(59, 130, 246, 108);
    border-color: #60A5FA;
    color: #FFFFFF;
}

QScrollArea#ModeScroll, QWidget#ModeContainer {
    background: transparent;
    border: none;
}

QPushButton#ModeBtn {
    text-align: left;
    padding: 7px 14px;
    border-radius: 16px;
    background: transparent;
    border: 1px solid transparent;
    color: #949BAA;
    font-weight: 600;
}

QPushButton#ModeBtn:hover {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(255, 255, 255, 22),
        stop:1 rgba(255, 255, 255, 8));
    border: 1px solid rgba(255, 255, 255, 34);
    border-top: 1px solid rgba(255, 255, 255, 65);
    color: #F5F6FA;
}

/* Optical Active Pill (.optical-active-pill) */
QPushButton#ModeBtn:checked {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(37, 99, 235, 71),
        stop:0.50 rgba(37, 99, 235, 31),
        stop:1 rgba(255, 255, 255, 10));
    border: 1px solid rgba(59, 130, 246, 115);
    border-top: 1.5px solid rgba(147, 197, 253, 166);
    border-bottom: 1px solid rgba(37, 99, 235, 64);
    color: #FFFFFF;
}

/* Recessed OpticalSelect Trigger (.optical-glass-input well) */
QComboBox {
    background: rgba(16, 19, 29, 215);
    border: 1px solid rgba(255, 255, 255, 31);
    border-top: 1px solid rgba(255, 255, 255, 20);
    border-bottom: 1.5px solid rgba(255, 255, 255, 51);
    border-radius: 12px;
    padding: 7px 12px;
    color: #F5F6FA;
    font-weight: 500;
}

QSpinBox, QLineEdit {
    background: rgba(16, 19, 29, 191);
    border: 1px solid rgba(255, 255, 255, 31);
    border-top: 1px solid rgba(255, 255, 255, 20);
    border-bottom: 1.5px solid rgba(255, 255, 255, 51);
    border-radius: 12px;
    padding: 6px 12px;
    color: #F5F6FA;
}

QComboBox:hover, QSpinBox:hover, QLineEdit:hover {
    border: 1px solid rgba(59, 130, 246, 145);
    border-top: 1.5px solid rgba(147, 197, 253, 185);
}

QComboBox::drop-down {
    subcontrol-origin: border;
    subcontrol-position: center right;
    border: none;
    width: 22px;
    padding-right: 6px;
}

QComboBox::down-arrow {
    image: url(__AURA_CHEVRON_ICON__);
    width: 12px;
    height: 12px;
}

QComboBoxPrivateContainer {
    background-color: #10131D;
    border: none;
}

QComboBox QAbstractItemView {
    background-color: #10131D;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #1D2233,
        stop:0.25 #131724,
        stop:1 #080A12);
    color: #F5F6FA;
    border: 1px solid rgba(255, 255, 255, 46);
    border-top: 1.5px solid rgba(255, 255, 255, 102);
    border-radius: 14px;
    padding: 5px;
    outline: 0px;
    selection-background-color: rgba(37, 99, 235, 110);
    selection-color: #FFFFFF;
}

QComboBox QAbstractItemView::item {
    background-color: transparent;
    padding: 3px 12px;
    border: 1px solid transparent;
    border-radius: 10px;
    min-height: 18px;
}

QComboBox QAbstractItemView::item:selected {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(37, 99, 235, 115),
        stop:1 rgba(29, 78, 216, 85));
    border: 1px solid rgba(59, 130, 246, 145);
    border-top: 1px solid rgba(147, 197, 253, 185);
    color: #FFFFFF;
}

QComboBox QAbstractItemView::item:hover:!selected {
    background: rgba(255, 255, 255, 18);
    border: 1px solid rgba(255, 255, 255, 45);
    color: #FFFFFF;
}

/* Recessed Optical Glass Text Input (.optical-glass-input) */
QLineEdit#OpticalInput {
    background: rgba(16, 19, 29, 225);
    color: #F5F6FA;
    border: 1px solid rgba(255, 255, 255, 36);
    border-top: 1px solid rgba(0, 0, 0, 140);
    border-bottom: 1.5px solid rgba(255, 255, 255, 58);
    border-radius: 12px;
    padding: 8px 12px;
    selection-background-color: #2563EB;
}

QLineEdit#OpticalInput:focus {
    border: 1px solid rgba(59, 130, 246, 165);
    border-bottom: 1.5px solid rgba(147, 197, 253, 195);
}

QMenu {
    background-color: #111624;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #20273B,
        stop:1 #0C101B);
    color: #F5F6FA;
    border: 1px solid rgba(147, 197, 253, 95);
    border-top: 1.5px solid rgba(255, 255, 255, 115);
    border-radius: 10px;
    padding: 5px;
}

QToolTip {
    background-color: #111624;
    color: #F5F6FA;
    border: 1px solid rgba(147, 197, 253, 125);
    border-radius: 8px;
    padding: 5px 9px;
    font-size: 11px;
}

QMenu::item {
    padding: 6px 16px;
    border-radius: 7px;
}

QMenu::item:selected {
    background: rgba(59, 130, 246, 85);
    color: #FFFFFF;
}

QTabWidget::pane {
    border: none;
    background: transparent;
}

QTabBar::tab {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(255, 255, 255, 18),
        stop:1 rgba(16, 19, 29, 190));
    border: 1px solid rgba(255, 255, 255, 28);
    border-top: 1px solid rgba(255, 255, 255, 58);
    border-radius: 10px;
    padding: 7px 16px;
    margin-right: 6px;
    color: #949BAA;
    font-weight: 600;
}

QTabBar::tab:selected {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(147, 197, 253, 55),
        stop:1 rgba(37, 99, 235, 38));
    border: 1px solid rgba(59, 130, 246, 150);
    border-top: 1.5px solid rgba(147, 197, 253, 195);
    color: #FFFFFF;
}

QCheckBox {
    spacing: 10px;
    color: #F5F6FA;
    padding: 3px 0px;
    font-size: 13px;
}

/* Recessed Glass Checkbox (#2563EB active) */
QCheckBox::indicator {
    width: 19px;
    height: 19px;
    border-radius: 6px;
    border: 1px solid rgba(255, 255, 255, 36);
    border-top: 1px solid rgba(255, 255, 255, 20);
    border-bottom: 1.5px solid rgba(255, 255, 255, 58);
    background: rgba(16, 19, 29, 205);
}

QCheckBox::indicator:hover {
    border-color: rgba(59, 130, 246, 145);
}

QCheckBox::indicator:checked {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #3B82F6,
        stop:1 #2563EB);
    border: 1px solid rgba(59, 130, 246, 165);
    border-top: 1.5px solid rgba(147, 197, 253, 210);
    image: url(__AURA_CHECK_ICON__);
}

QListWidget {
    background: rgba(16, 19, 29, 191);
    border: 1px solid rgba(255, 255, 255, 31);
    border-top: 1px solid rgba(255, 255, 255, 20);
    border-bottom: 1.5px solid rgba(255, 255, 255, 51);
    border-radius: 10px;
    padding: 4px;
    color: #F5F6FA;
}

QListWidget::item {
    padding: 6px 8px;
    border-radius: 7px;
    border: 1px solid transparent;
}

QListWidget::item:hover {
    background: rgba(59, 130, 246, 36);
    border: 1px solid rgba(147, 197, 253, 85);
}

QProgressBar {
    background: rgba(16, 19, 29, 191);
    border: 1px solid rgba(255, 255, 255, 24);
    border-bottom: 1px solid rgba(255, 255, 255, 45);
    border-radius: 5px;
    text-align: center;
}

QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #2563EB, stop:0.6 #3B82F6, stop:1 #60A5FA);
    border-radius: 4px;
}

QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 2px;
}

QScrollBar::handle:vertical {
    background: rgba(255, 255, 255, 38);
    border-radius: 4px;
    min-height: 24px;
}

QScrollBar::handle:vertical:hover {
    background: rgba(0, 210, 255, 140);
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
"""

def get_aura_qss() -> str:
    """Return AURA_DARK_QSS with freshly generated checkmark and chevron icon paths."""
    return (
        AURA_DARK_QSS
        .replace("__AURA_CHECK_ICON__", _ensure_check_icon_path())
        .replace("__AURA_CHEVRON_ICON__", _ensure_chevron_icon_path())
    )

def apply_expo_reveal(widget, duration_ms: int = 280) -> None:
    """Animate window entrance with smooth GPU-composited windowOpacity curve."""
    try:
        anim = QPropertyAnimation(widget, b"windowOpacity", widget)
        anim.setDuration(max(120, int(duration_ms)))
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        widget._expo_reveal_anim = anim
        anim.start()
    except Exception:
        pass


def fade_in_widget(widget, duration_ms: int = 200) -> None:
    """Briefly fade in a child widget and remove QGraphicsOpacityEffect afterward."""
    if widget is None or not widget.isVisible():
        return
    try:
        prev_anim = getattr(widget, "_fade_in_anim", None)
        if prev_anim is not None:
            prev_anim.stop()
        effect = widget.graphicsEffect()
        if not isinstance(effect, QGraphicsOpacityEffect):
            effect = QGraphicsOpacityEffect(widget)
            widget.setGraphicsEffect(effect)
        effect.setOpacity(0.0)
        anim = QPropertyAnimation(effect, b"opacity", widget)
        anim.setDuration(max(80, int(duration_ms)))
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        def _cleanup() -> None:
            if getattr(widget, "_fade_in_anim", None) is anim:
                widget._fade_in_anim = None
                widget.setGraphicsEffect(None)

        anim.finished.connect(_cleanup)
        widget._fade_in_anim = anim
        anim.start()
    except Exception:
        pass

class OpticalSlider(QSlider):
    """OpticalSlider: recessed optical track, cobalt glow fill, and glass thumb."""

    def __init__(self, orientation=Qt.Orientation.Horizontal, parent=None) -> None:
        super().__init__(orientation, parent)
        self._hovered = False
        self.setMinimumHeight(24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        pad_x = 12.0
        track_h = 8.0
        track_y = (h - track_h) * 0.5
        track_w = max(12.0, w - pad_x * 2)
        track_rect = QRectF(pad_x, track_y, track_w, track_h)

        # 1. Recessed Optical Track (.optical-glass-input cavity)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(16, 19, 29, 225))
        p.drawRoundedRect(track_rect, 4.0, 4.0)
        # Top inner shadow & bottom catchlight rim
        p.setPen(QPen(QColor(0, 0, 0, 150), 1.0))
        p.drawLine(QPointF(pad_x + 3, track_y + 0.5), QPointF(pad_x + track_w - 3, track_y + 0.5))
        p.setPen(QPen(QColor(255, 255, 255, 52), 1.0))
        p.drawLine(QPointF(pad_x + 3, track_y + track_h - 0.5), QPointF(pad_x + track_w - 3, track_y + track_h - 0.5))

        span = max(1, self.maximum() - self.minimum())
        frac = max(0.0, min(1.0, (self.value() - self.minimum()) / span))
        fill_w = track_w * frac

        # 2. Cobalt Glow Active Fill (#2563EB -> #60A5FA)
        if fill_w > 2.0:
            fill_rect = QRectF(pad_x, track_y, fill_w, track_h)
            grad = QLinearGradient(fill_rect.left(), 0, fill_rect.right(), 0)
            grad.setColorAt(0.0, QColor("#2563EB"))
            grad.setColorAt(0.65, QColor("#3B82F6"))
            grad.setColorAt(1.0, QColor("#60A5FA"))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(grad)
            p.drawRoundedRect(fill_rect, 4.0, 4.0)

        # Interior discrete step dots (endpoints align cleanly with rounded track edges)
        if span <= 5:
            for step in range(1, span):
                sx = pad_x + (track_w * step / span)
                p.setBrush(QColor(255, 255, 255, 165 if step <= self.value() else 70))
                p.setPen(Qt.PenStyle.NoPen)
                p.drawEllipse(QPointF(sx, h * 0.5), 1.7, 1.7)

        # 3. Optical Glass Thumb
        cx = pad_x + fill_w
        cy = h * 0.5
        r = 8.5 if (self._hovered or self.isSliderDown()) else 7.5

        # Subtle cobalt outer aura on hover/drag
        if self._hovered or self.isSliderDown():
            aura = QRadialGradient(QPointF(cx, cy), r + 4.5)
            aura.setColorAt(0.0, QColor(59, 130, 246, 110))
            aura.setColorAt(1.0, QColor(59, 130, 246, 0))
            p.setBrush(aura)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QPointF(cx, cy), r + 4.5, r + 4.5)

        thumb_grad = QRadialGradient(QPointF(cx, cy - r * 0.25), r * 1.15)
        thumb_grad.setColorAt(0.0, QColor("#FFFFFF"))
        thumb_grad.setColorAt(0.62, QColor("#E2E8F0"))
        thumb_grad.setColorAt(1.0, QColor("#93C5FD"))
        p.setBrush(thumb_grad)
        p.setPen(QPen(QColor("#93C5FD" if self._hovered else "#FFFFFF"), 1.4))
        p.drawEllipse(QPointF(cx, cy), r, r)
        p.end()


def create_gear_icon(size: int = 36, color: str = "#F5F6FA") -> QIcon:
    """Render a crisp, symmetrically centered vector gear icon for the Settings button."""
    import math

    pm = QPixmap(size, size)
    pm.fill(QColor(0, 0, 0, 0))
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    cx = size * 0.5
    cy = size * 0.5
    outer_r = size * 0.41
    inner_r = size * 0.30
    hole_r = size * 0.14
    teeth = 8

    path = QPainterPath()
    steps = teeth * 4
    for i in range(steps):
        ang = (2.0 * math.pi * i) / steps - math.pi / 2.0
        slot = i % 4
        r = outer_r if slot in (0, 1) else inner_r
        # Slight angular taper on each tooth
        taper = 0.03 if slot == 0 else (-0.03 if slot == 1 else 0.0)
        x = cx + r * math.cos(ang + taper)
        y = cy + r * math.sin(ang + taper)
        if i == 0:
            path.moveTo(x, y)
        else:
            path.lineTo(x, y)
    path.closeSubpath()

    hole = QPainterPath()
    hole.addEllipse(QPointF(cx, cy), hole_r, hole_r)
    path = path.subtracted(hole)

    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(color))
    p.drawPath(path)
    p.end()
    return QIcon(pm)


_GLASS_TONES = {
    "info": ("i", "rgba(59, 130, 246, 54)", "#93C5FD", "rgba(96, 165, 250, 155)"),
    "success": ("✓", "rgba(16, 185, 129, 54)", "#6EE7B7", "rgba(52, 211, 153, 155)"),
    "warning": ("!", "rgba(245, 158, 11, 52)", "#FCD34D", "rgba(251, 191, 36, 155)"),
    "danger": ("!", "rgba(244, 63, 94, 48)", "#FDA4AF", "rgba(244, 63, 94, 145)"),
}


def build_glass_message_dialog(
    parent,
    title: str,
    message: str,
    subtitle: str = "",
    tone: str = "info",
    confirm_text: str = "OK",
    confirm_role: str = "AccentBtn",
    cancel_text: str | None = None,
):
    """Build a Dark Optical Liquid Glass modal dialog for confirmations and alerts."""
    from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout

    glyph, bg_rgba, fg_hex, border_rgba = _GLASS_TONES.get(tone, _GLASS_TONES["info"])

    dlg = QDialog(parent)
    dlg.setWindowTitle(title)
    dlg.setWindowIcon(create_aura_logo_icon(32))
    dlg.setMinimumWidth(420)
    dlg.setStyleSheet(get_aura_qss())

    lay = QVBoxLayout(dlg)
    lay.setContentsMargins(20, 18, 20, 16)
    lay.setSpacing(12)

    hdr = QHBoxLayout()
    hdr.setSpacing(12)
    badge = QLabel(glyph)
    badge.setFixedSize(36, 36)
    badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
    badge.setStyleSheet(
        f"background: {bg_rgba}; color: {fg_hex}; "
        f"border: 1px solid {border_rgba}; border-radius: 18px; "
        "font-size: 16px; font-weight: 800;"
    )
    hdr.addWidget(badge, 0, Qt.AlignmentFlag.AlignVCenter)

    title_col = QVBoxLayout()
    title_col.setContentsMargins(0, 0, 0, 0)
    title_col.setSpacing(2)
    t_lbl = QLabel(title)
    t_lbl.setObjectName("Title")
    t_lbl.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
    title_col.addWidget(t_lbl)
    if subtitle:
        s_lbl = QLabel(subtitle)
        s_lbl.setObjectName("Subtitle")
        s_lbl.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        title_col.addWidget(s_lbl)
    hdr.addLayout(title_col)
    hdr.addStretch()
    lay.addLayout(hdr)

    card = QFrame()
    card.setObjectName("SubCard")
    c_lay = QVBoxLayout(card)
    c_lay.setContentsMargins(14, 12, 14, 12)
    msg_lbl = QLabel(message)
    msg_lbl.setWordWrap(True)
    msg_lbl.setStyleSheet("color: #DCE4F2; font-size: 12px;")
    c_lay.addWidget(msg_lbl)
    lay.addWidget(card, 1)

    foot = QHBoxLayout()
    foot.setSpacing(10)
    foot.addStretch()
    if cancel_text:
        cancel_btn = QPushButton(cancel_text)
        cancel_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        cancel_btn.clicked.connect(dlg.reject)
        foot.addWidget(cancel_btn)
    confirm_btn = QPushButton(confirm_text)
    if confirm_role:
        confirm_btn.setObjectName(confirm_role)
    confirm_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    confirm_btn.clicked.connect(dlg.accept)
    if tone == "danger" and cancel_text and cancel_btn is not None:
        cancel_btn.setDefault(True)
    else:
        confirm_btn.setDefault(True)
    foot.addWidget(confirm_btn)
    lay.addLayout(foot)

    apply_expo_reveal(dlg, duration_ms=260)
    return dlg


def show_glass_message(
    parent,
    title: str,
    message: str,
    subtitle: str = "",
    tone: str = "info",
    confirm_text: str = "OK",
    confirm_role: str = "AccentBtn",
    cancel_text: str | None = None,
) -> bool:
    """Display a Dark Optical Liquid Glass modal and return True if confirmed."""
    from PySide6.QtWidgets import QDialog

    dlg = build_glass_message_dialog(
        parent=parent,
        title=title,
        message=message,
        subtitle=subtitle,
        tone=tone,
        confirm_text=confirm_text,
        confirm_role=confirm_role,
        cancel_text=cancel_text,
    )
    return dlg.exec() == QDialog.DialogCode.Accepted


def prompt_glass_text(
    parent,
    title: str,
    label: str,
    text: str = "",
    confirm_text: str = "Save",
) -> tuple[str, bool]:
    """Display a Dark Optical Liquid Glass text prompt modal and return (value, accepted)."""
    from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSizePolicy, QVBoxLayout

    dlg = QDialog(parent)
    dlg.setWindowTitle(title)
    dlg.setWindowIcon(create_aura_logo_icon(32))
    dlg.setMinimumWidth(400)
    dlg.setStyleSheet(get_aura_qss())

    lay = QVBoxLayout(dlg)
    lay.setContentsMargins(20, 18, 20, 16)
    lay.setSpacing(12)

    hdr = QHBoxLayout()
    hdr.setSpacing(12)
    logo = QLabel()
    logo.setFixedSize(36, 36)
    logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
    logo.setPixmap(create_aura_logo_pixmap(34))
    hdr.addWidget(logo, 0, Qt.AlignmentFlag.AlignVCenter)

    t_lbl = QLabel(title)
    t_lbl.setObjectName("Title")
    t_lbl.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
    hdr.addWidget(t_lbl, 0, Qt.AlignmentFlag.AlignVCenter)
    hdr.addStretch()
    lay.addLayout(hdr)

    card = QFrame()
    card.setObjectName("SubCard")
    c_lay = QVBoxLayout(card)
    c_lay.setContentsMargins(14, 12, 14, 12)
    c_lay.setSpacing(8)
    lbl = QLabel(label)
    lbl.setStyleSheet("color: #C6CBD6; font-size: 12px;")
    edit = QLineEdit(text)
    edit.setObjectName("OpticalInput")
    edit.selectAll()
    edit.returnPressed.connect(dlg.accept)
    c_lay.addWidget(lbl)
    c_lay.addWidget(edit)
    lay.addWidget(card, 1)

    foot = QHBoxLayout()
    foot.setSpacing(10)
    foot.addStretch()
    cancel_btn = QPushButton("Cancel")
    cancel_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    cancel_btn.clicked.connect(dlg.reject)
    ok_btn = QPushButton(confirm_text)
    ok_btn.setObjectName("AccentBtn")
    ok_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    ok_btn.clicked.connect(dlg.accept)
    foot.addWidget(cancel_btn)
    foot.addWidget(ok_btn)
    lay.addLayout(foot)

    apply_expo_reveal(dlg, duration_ms=260)
    edit.setFocus()
    accepted = dlg.exec() == QDialog.DialogCode.Accepted
    return edit.text(), accepted


class LiquidComboBox(QComboBox):
    """Liquid-glass QComboBox that ignores Spacebar/wheel changes and supports Alt+Letter jumps."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.activated.connect(lambda _idx: self.clearFocus())
        try:
            view = self.view()
            if isinstance(view, QListView):
                view.setSpacing(2)
        except Exception:
            pass

    def showPopup(self) -> None:
        try:
            self.view().window().setFixedWidth(self.width())
        except Exception:
            pass
        super().showPopup()

    def hidePopup(self) -> None:
        super().hidePopup()
        self.clearFocus()

    def wheelEvent(self, event) -> None:
        event.ignore()

    def keyPressEvent(self, event) -> None:
        key = event.key()
        if key == Qt.Key.Key_Space:
            event.ignore()
            return
        if key in (
            Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_PageUp, Qt.Key.Key_PageDown,
            Qt.Key.Key_Home, Qt.Key.Key_End, Qt.Key.Key_Return, Qt.Key.Key_Enter,
            Qt.Key.Key_Escape, Qt.Key.Key_Tab, Qt.Key.Key_Backtab,
        ):
            super().keyPressEvent(event)
            return

        txt = (event.text() or "").strip()
        mods = event.modifiers()
        if txt and len(txt) == 1 and txt.isalnum():
            if mods & (Qt.KeyboardModifier.AltModifier | Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.MetaModifier):
                ch = txt.lower()
                cur = self.currentIndex()
                count = self.count()
                for offset in range(1, count + 1):
                    idx = (cur + offset) % count
                    if self.itemText(idx).lower().startswith(ch):
                        self.setCurrentIndex(idx)
                        break
            event.accept()
            return
        super().keyPressEvent(event)
