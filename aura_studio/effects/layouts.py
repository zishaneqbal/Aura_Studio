"""Keyboard size & structure presets (60%, 65%, 75%, TKL, 96%, 100%) for preview and effect mapping."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class KeyboardLayoutSpec:
    layout_id: str
    display_name: str
    rows: List[List[str]]
    width_overrides: Dict[str, float]


# Default ANSI unit widths shared across layouts
BASE_KEY_WIDTHS: Dict[str, float] = {
    "BACKSPACE": 2.0,
    "TAB": 1.5,
    "\\": 1.5,
    "CAPS": 1.75,
    "ENTER": 2.25,
    "LSHIFT": 2.25,
    "RSHIFT": 2.75,
    "CTRL": 1.25,
    "FN": 1.25,
    "WIN": 1.25,
    "ALT": 1.25,
    "SPACE": 6.25,
    "RALT": 1.25,
    "MENU": 1.25,
    "RCTRL": 1.25,
    "NP0": 2.0,
}


def is_gap_token(key: str) -> bool:
    return key.startswith("__GAP_") and key.endswith("__")


def key_unit_width(key: str, overrides: Dict[str, float] | None = None) -> float:
    if is_gap_token(key):
        try:
            return float(key[6:-2])
        except ValueError:
            return 0.5
    if overrides and key in overrides:
        return overrides[key]
    return BASE_KEY_WIDTHS.get(key, 1.0)


def count_physical_keys(rows: List[List[str]]) -> int:
    return sum(1 for row in rows for key in row if not is_gap_token(key))


KEYBOARD_LAYOUTS: Dict[str, KeyboardLayoutSpec] = {
    "60%": KeyboardLayoutSpec(
        layout_id="60%",
        display_name="60% Mini (61-Key)",
        rows=[
            ["ESC", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "-", "=", "BACKSPACE"],
            ["TAB", "Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P", "[", "]", "\\"],
            ["CAPS", "A", "S", "D", "F", "G", "H", "J", "K", "L", ";", "'", "ENTER"],
            ["LSHIFT", "Z", "X", "C", "V", "B", "N", "M", ",", ".", "/", "RSHIFT"],
            ["CTRL", "WIN", "ALT", "SPACE", "RALT", "FN", "MENU", "RCTRL"],
        ],
        width_overrides={},
    ),
    "65%": KeyboardLayoutSpec(
        layout_id="65%",
        display_name="65% Compact (68-Key)",
        rows=[
            ["ESC", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "-", "=", "BACKSPACE", "HOME"],
            ["TAB", "Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P", "[", "]", "\\", "DEL"],
            ["CAPS", "A", "S", "D", "F", "G", "H", "J", "K", "L", ";", "'", "ENTER", "PGUP"],
            ["LSHIFT", "Z", "X", "C", "V", "B", "N", "M", ",", ".", "/", "RSHIFT", "UP", "PGDN"],
            ["CTRL", "WIN", "ALT", "SPACE", "RALT", "FN", "RCTRL", "LEFT", "DOWN", "RIGHT"],
        ],
        width_overrides={"RSHIFT": 1.75, "RALT": 1.0, "FN": 1.0, "RCTRL": 1.0},
    ),
    "75%": KeyboardLayoutSpec(
        layout_id="75%",
        display_name="75% Compact (84-Key)",
        rows=[
            ["ESC", "F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9", "F10", "F11", "F12", "HOME", "END", "DEL"],
            ["`", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "-", "=", "BACKSPACE", "PGUP"],
            ["TAB", "Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P", "[", "]", "\\", "PGDN"],
            ["CAPS", "A", "S", "D", "F", "G", "H", "J", "K", "L", ";", "'", "ENTER", "INS"],
            ["LSHIFT", "Z", "X", "C", "V", "B", "N", "M", ",", ".", "/", "RSHIFT", "UP", "PRTSC"],
            ["CTRL", "FN", "WIN", "ALT", "SPACE", "RALT", "RCTRL", "LEFT", "DOWN", "RIGHT"],
        ],
        width_overrides={"RSHIFT": 1.75, "SPACE": 6.0, "RALT": 1.0, "RCTRL": 1.0},
    ),
    "TKL": KeyboardLayoutSpec(
        layout_id="TKL",
        display_name="TKL 80% (87-Key)",
        rows=[
            [
                "ESC", "__GAP_1.0__", "F1", "F2", "F3", "F4", "__GAP_0.5__",
                "F5", "F6", "F7", "F8", "__GAP_0.5__", "F9", "F10", "F11", "F12",
                "__GAP_0.5__", "PRTSC", "SCRLK", "PAUSE",
            ],
            ["`", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "-", "=", "BACKSPACE", "__GAP_0.5__", "INS", "HOME", "PGUP"],
            ["TAB", "Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P", "[", "]", "\\", "__GAP_0.5__", "DEL", "END", "PGDN"],
            ["CAPS", "A", "S", "D", "F", "G", "H", "J", "K", "L", ";", "'", "ENTER", "__GAP_3.5__"],
            ["LSHIFT", "Z", "X", "C", "V", "B", "N", "M", ",", ".", "/", "RSHIFT", "__GAP_1.5__", "UP", "__GAP_1.0__"],
            ["CTRL", "WIN", "ALT", "SPACE", "RALT", "FN", "MENU", "RCTRL", "__GAP_0.5__", "LEFT", "DOWN", "RIGHT"],
        ],
        width_overrides={},
    ),
    "96%": KeyboardLayoutSpec(
        layout_id="96%",
        display_name="96% / Laptop Numpad (100-Key)",
        rows=[
            [
                "ESC", "F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9", "F10", "F11", "F12", "PRTSC", "DEL",
                "__GAP_0.25__", "HOME", "END", "PGUP", "PGDN",
            ],
            ["`", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "-", "=", "BACKSPACE", "__GAP_0.25__", "NLOCK", "NP/", "NP*", "NP-"],
            ["TAB", "Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P", "[", "]", "\\", "__GAP_0.25__", "NP7", "NP8", "NP9", "NP+"],
            ["CAPS", "A", "S", "D", "F", "G", "H", "J", "K", "L", ";", "'", "ENTER", "__GAP_0.25__", "NP4", "NP5", "NP6", "__GAP_1.0__"],
            ["LSHIFT", "Z", "X", "C", "V", "B", "N", "M", ",", ".", "/", "RSHIFT", "UP", "__GAP_0.25__", "NP1", "NP2", "NP3", "NPENT"],
            ["CTRL", "FN", "WIN", "ALT", "SPACE", "RALT", "RCTRL", "LEFT", "DOWN", "RIGHT", "__GAP_0.25__", "NP0", "NP.", "__GAP_1.0__"],
        ],
        width_overrides={"RSHIFT": 1.75, "SPACE": 5.0, "RALT": 1.0, "RCTRL": 1.0},
    ),
    "100%": KeyboardLayoutSpec(
        layout_id="100%",
        display_name="Full-Size 100% (104-Key)",
        rows=[
            [
                "ESC", "__GAP_1.0__", "F1", "F2", "F3", "F4", "__GAP_0.5__",
                "F5", "F6", "F7", "F8", "__GAP_0.5__", "F9", "F10", "F11", "F12",
                "__GAP_0.5__", "PRTSC", "SCRLK", "PAUSE", "__GAP_4.5__",
            ],
            [
                "`", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "-", "=", "BACKSPACE",
                "__GAP_0.5__", "INS", "HOME", "PGUP", "__GAP_0.5__", "NLOCK", "NP/", "NP*", "NP-",
            ],
            [
                "TAB", "Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P", "[", "]", "\\",
                "__GAP_0.5__", "DEL", "END", "PGDN", "__GAP_0.5__", "NP7", "NP8", "NP9", "NP+",
            ],
            [
                "CAPS", "A", "S", "D", "F", "G", "H", "J", "K", "L", ";", "'", "ENTER",
                "__GAP_4.0__", "NP4", "NP5", "NP6", "__GAP_1.0__",
            ],
            [
                "LSHIFT", "Z", "X", "C", "V", "B", "N", "M", ",", ".", "/", "RSHIFT",
                "__GAP_1.5__", "UP", "__GAP_1.5__", "NP1", "NP2", "NP3", "NPENT",
            ],
            [
                "CTRL", "WIN", "ALT", "SPACE", "RALT", "FN", "MENU", "RCTRL",
                "__GAP_0.5__", "LEFT", "DOWN", "RIGHT", "__GAP_0.5__", "NP0", "NP.", "__GAP_1.0__",
            ],
        ],
        width_overrides={},
    ),
}
