"""Liquid Glass QSS theme and Aura Studio multi-resolution vector logo."""

from __future__ import annotations

import tempfile
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap


def _ensure_check_icon_path() -> str:
    """Create a crisp 32x32 checkmark PNG in temp dir for QCheckBox::indicator:checked."""
    out = Path(tempfile.gettempdir()) / "aura_studio_check.png"
    try:
        from PySide6.QtWidgets import QApplication
        if QApplication.instance() is not None:
            pm = QPixmap(32, 32)
            pm.fill(QColor(0, 0, 0, 0))
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing)
            pen = QPen(QColor("#071018"), 4.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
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


def create_aura_logo_pixmap(size: int = 40) -> QPixmap:
    """Draw a sleek, relatable Aura Studio RGB keyboard/prism logo."""
    pm = QPixmap(size, size)
    pm.fill(QColor(0, 0, 0, 0))
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)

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
            p.setPen(Qt.NoPen)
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
    color: #F5F6FA;
    font-family: "Segoe UI Variable", "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}

QWidget {
    color: #F5F6FA;
    font-family: "Segoe UI Variable", "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}

QDialog {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #10131D,
        stop:1 #080A12);
    color: #F5F6FA;
}

/* Optical Liquid Glass Level 1: Cards & Embedded Panels */
QFrame#GlassCard {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(255, 255, 255, 18),
        stop:0.25 rgba(255, 255, 255, 5),
        stop:0.55 rgba(23, 26, 37, 186),
        stop:1 rgba(12, 15, 23, 224));
    border: 1px solid rgba(255, 255, 255, 34);
    border-top: 1.5px solid rgba(255, 255, 255, 82);
    border-bottom: 1px solid rgba(255, 255, 255, 16);
    border-radius: 16px;
}

QFrame#SubCard {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(255, 255, 255, 16),
        stop:0.28 rgba(255, 255, 255, 4),
        stop:0.58 rgba(23, 26, 37, 176),
        stop:1 rgba(14, 17, 26, 218));
    border: 1px solid rgba(255, 255, 255, 30);
    border-top: 1.5px solid rgba(255, 255, 255, 72);
    border-bottom: 1px solid rgba(255, 255, 255, 14);
    border-radius: 14px;
}

QLabel#Title {
    font-size: 20px;
    font-weight: 800;
    color: #FFFFFF;
    letter-spacing: 1.8px;
}

QLabel#Subtitle {
    font-size: 11px;
    color: #949BAA;
}

QLabel#SectionHeader {
    font-size: 11px;
    font-weight: 700;
    color: #C6CBD6;
    letter-spacing: 1.0px;
}

QLabel#ValueBadge {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(147, 197, 253, 52),
        stop:0.45 rgba(59, 130, 246, 32),
        stop:1 rgba(17, 24, 39, 180));
    border: 1px solid rgba(59, 130, 246, 125);
    border-top: 1.5px solid rgba(147, 197, 253, 175);
    border-radius: 9px;
    padding: 2px 8px;
    color: #93C5FD;
    font-weight: 700;
    font-size: 12px;
}

QPushButton {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(255, 255, 255, 26),
        stop:0.30 rgba(255, 255, 255, 8),
        stop:0.65 rgba(34, 38, 51, 185),
        stop:1 rgba(16, 19, 29, 220));
    color: #F5F6FA;
    border: 1px solid rgba(255, 255, 255, 36);
    border-top: 1.5px solid rgba(255, 255, 255, 80);
    border-bottom: 1px solid rgba(255, 255, 255, 16);
    border-radius: 11px;
    padding: 7px 13px;
    font-weight: 600;
}

QPushButton:hover {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(147, 197, 253, 58),
        stop:0.35 rgba(59, 130, 246, 32),
        stop:1 rgba(23, 28, 46, 215));
    border: 1px solid rgba(59, 130, 246, 135);
    border-top: 1.5px solid rgba(147, 197, 253, 185);
}

QPushButton:pressed {
    background: rgba(59, 130, 246, 48);
    border-color: rgba(147, 197, 253, 190);
}

QPushButton#IconBtn {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(255, 255, 255, 32),
        stop:0.4 rgba(255, 255, 255, 10),
        stop:1 rgba(18, 22, 33, 215));
    border: 1px solid rgba(255, 255, 255, 42);
    border-top: 1.5px solid rgba(255, 255, 255, 92);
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

QPushButton#AccentBtn {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #67E8F9,
        stop:0.45 #00D2FF,
        stop:1 #0284C7);
    color: #061018;
    border: 1px solid rgba(186, 230, 253, 195);
    border-top: 1.5px solid #FFFFFF;
    font-weight: 700;
}

QPushButton#AccentBtn:hover {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #A5F3FC,
        stop:0.5 #38BDF8,
        stop:1 #0EA5E9);
}

QPushButton#DangerBtn {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(255, 90, 90, 48),
        stop:1 rgba(120, 28, 38, 140));
    color: #FF9B9B;
    border: 1px solid rgba(255, 100, 100, 95);
    border-top: 1.5px solid rgba(255, 175, 175, 120);
}

QPushButton#DangerBtn:hover {
    background: rgba(255, 85, 85, 85);
    border-color: #FF6B6B;
}

QPushButton#ModeBtn {
    text-align: left;
    padding: 8px 12px;
    border-radius: 10px;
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

QPushButton#ModeBtn:checked {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 rgba(59, 130, 246, 72),
        stop:0.55 rgba(0, 210, 255, 44),
        stop:1 rgba(124, 92, 255, 38));
    border: 1px solid rgba(59, 130, 246, 165);
    border-top: 1.5px solid rgba(147, 197, 253, 210);
    color: #FFFFFF;
}

QComboBox, QSpinBox, QLineEdit {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(255, 255, 255, 22),
        stop:0.35 rgba(255, 255, 255, 6),
        stop:1 rgba(14, 17, 26, 220));
    border: 1px solid rgba(255, 255, 255, 34);
    border-top: 1.5px solid rgba(255, 255, 255, 70);
    border-radius: 10px;
    padding: 6px 10px;
    color: #F5F6FA;
}

QComboBox:hover, QSpinBox:hover, QLineEdit:hover {
    border: 1px solid rgba(59, 130, 246, 145);
    border-top: 1.5px solid rgba(147, 197, 253, 185);
}

QComboBox::drop-down {
    border: none;
    width: 24px;
}

QComboBoxPrivateContainer {
    background-color: #111624;
    border: none;
}

QComboBox QAbstractItemView {
    background-color: #111624;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #20273B,
        stop:0.25 #151A2A,
        stop:1 #0C101B);
    color: #F5F6FA;
    border: 1px solid rgba(147, 197, 253, 95);
    border-top: 1.5px solid rgba(255, 255, 255, 115);
    border-radius: 10px;
    padding: 4px;
    outline: 0px;
    selection-background-color: rgba(59, 130, 246, 110);
    selection-color: #FFFFFF;
}

QComboBox QAbstractItemView::item {
    background-color: transparent;
    padding: 2px 10px;
    border: 1px solid transparent;
    border-radius: 6px;
    min-height: 16px;
}

QComboBox QAbstractItemView::item:selected {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 rgba(59, 130, 246, 120),
        stop:1 rgba(0, 210, 255, 85));
    border: 1px solid rgba(147, 197, 253, 165);
    color: #FFFFFF;
}

QComboBox QAbstractItemView::item:hover:!selected {
    background: rgba(255, 255, 255, 18);
    border: 1px solid rgba(255, 255, 255, 45);
    color: #FFFFFF;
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

QSlider::groove:horizontal {
    height: 9px;
    background: rgba(255, 255, 255, 18);
    border: 1px solid rgba(255, 255, 255, 24);
    border-radius: 4px;
}

QSlider::sub-page:horizontal {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #00D2FF, stop:0.55 #38BDF8, stop:1 #8B5CF6);
    border-radius: 4px;
}

QSlider::handle:horizontal {
    background: qradialgradient(cx:0.5, cy:0.45, radius:0.55, fx:0.5, fy:0.35,
        stop:0 #FFFFFF, stop:0.52 #E6FAFF, stop:0.68 #00D2FF, stop:1 #0095CC);
    border: 2px solid rgba(255, 255, 255, 190);
    width: 18px;
    height: 18px;
    margin: -6px 0;
    border-radius: 10px;
}

QSlider::handle:horizontal:hover {
    background: qradialgradient(cx:0.5, cy:0.45, radius:0.55, fx:0.5, fy:0.35,
        stop:0 #FFFFFF, stop:0.45 #FFFFFF, stop:0.60 #38E4FF, stop:1 #7C5CFF);
    border: 2px solid #FFFFFF;
}

QSlider::handle:horizontal:pressed {
    background: #00D2FF;
    border: 2px solid #FFFFFF;
}

QCheckBox {
    spacing: 8px;
    color: #DCE4F2;
}

QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border-radius: 6px;
    border: 1px solid rgba(255, 255, 255, 55);
    background: rgba(255, 255, 255, 14);
}

QCheckBox::indicator:hover {
    border-color: #00D2FF;
}

QCheckBox::indicator:checked {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #38E4FF, stop:1 #00B8E6);
    border-color: #5EE7FF;
    image: url(__AURA_CHECK_ICON__);
}

QListWidget {
    background: rgba(12, 16, 28, 190);
    border: 1px solid rgba(255, 255, 255, 24);
    border-radius: 10px;
    padding: 4px;
    color: #ECF1FA;
}

QListWidget::item {
    padding: 6px 8px;
    border-radius: 7px;
}

QListWidget::item:hover {
    background: rgba(0, 210, 255, 32);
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

DARK_TUF_QSS = AURA_DARK_QSS


def get_aura_qss() -> str:
    """Return AURA_DARK_QSS with a freshly generated checkmark icon path."""
    return AURA_DARK_QSS.replace("__AURA_CHECK_ICON__", _ensure_check_icon_path())
