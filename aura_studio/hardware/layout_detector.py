"""Automatic detection of connected keyboard size and physical structure."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Optional, Tuple

from aura_studio.effects.layouts import KEYBOARD_LAYOUTS

_CACHED_LAPTOP_MODEL: Optional[str] = None


@dataclass(frozen=True)
class DetectedKeyboardLayout:
    layout_id: str      # "60%" | "65%" | "75%" | "TKL" | "96%" | "100%"
    display_name: str   # e.g. "65% Compact (68-Key)"
    device_name: str    # e.g. "BY Tech Hydra 10" or "ASUS TUF Gaming A15"
    source: str         # "external" | "builtin"


def get_laptop_model_name() -> str:
    """Return cached laptop model/family string via Registry BIOS (with WMI fallback)."""
    global _CACHED_LAPTOP_MODEL
    if _CACHED_LAPTOP_MODEL is not None:
        return _CACHED_LAPTOP_MODEL
    parts = []
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\BIOS"
        ) as key:
            for val_name in ("SystemProductName", "SystemFamily", "BaseBoardProduct"):
                try:
                    val, _ = winreg.QueryValueEx(key, val_name)
                    if isinstance(val, str) and val.strip() and val.strip() not in parts:
                        parts.append(val.strip())
                except OSError:
                    pass
    except Exception:
        pass
    if not parts:
        try:
            import win32com.client  # type: ignore

            wmi = win32com.client.GetObject(r"winmgmts:\\.\root\cimv2")
            for cs in wmi.InstancesOf("Win32_ComputerSystem"):
                m = (getattr(cs, "Model", "") or "").strip()
                if m:
                    parts.append(m)
                break
        except Exception:
            pass
    model = " ".join(parts)
    _CACHED_LAPTOP_MODEL = model
    return model


def infer_layout_from_led_count(led_count: int) -> Optional[str]:
    """Infer standard form factor from reported HID/LampArray LED count."""
    if led_count <= 0:
        return None
    if led_count <= 63:
        return "60%"
    if led_count <= 73:
        return "65%"
    if led_count <= 85:
        return "75%"
    if led_count <= 94:
        return "TKL"
    if led_count <= 102:
        return "96%"
    return "100%"


def _contains_token(text: str, tokens: Tuple[str, ...]) -> bool:
    for tok in tokens:
        if len(tok) <= 3 and tok.isalnum():
            if re.search(rf"(?<![a-z0-9]){re.escape(tok)}(?![a-z0-9])", text):
                return True
        elif tok in text:
            return True
    return False


def infer_external_layout(
    name: str,
    vid: int = 0,
    pid: int = 0,
    led_count: int = 0,
    protocol: str = "",
) -> str:
    """Infer external keyboard form factor from VID/PID, product name, or LED count."""
    # Exact known hardware IDs
    if (vid, pid) == (0x258A, 0x010C):
        return "65%"

    low = (name or "").lower()

    # Check most specific form-factor keywords first
    if _contains_token(
        low,
        (
            "60%", "61-key", "61 key", "rk61", "gk61", "sk61", "anne pro",
            "huntsman mini", "k65 mini", "apex pro mini", "alloy origins 60",
            "gmmk compact", "poker", "mini",
        ),
    ):
        return "60%"

    if _contains_token(
        low,
        (
            "65%", "68-key", "68 key", "hydra 10", "hydra10", "rk68", "g68",
            "rog falchion", "blackwidow v3 mini", "k65 pro", "k6", "k7", "q2", "v2",
        ),
    ):
        return "65%"

    if _contains_token(
        low,
        ("75%", "84-key", "84 key", "rk84", "th80", "gmmk pro", "azoth", "k2", "k3", "q1", "v1"),
    ):
        return "75%"

    if _contains_token(
        low,
        ("tkl", "80%", "tenkeyless", "87-key", "87 key", "g pro", "g915 tkl", "alloy origins core"),
    ):
        return "TKL"

    if _contains_token(
        low,
        ("96%", "98%", "1800", "100-key", "100 key", "rk96", "rk100", "k4", "q5"),
    ):
        return "96%"

    if _contains_token(
        low,
        (
            "100%", "104-key", "104 key", "108-key", "108 key", "full-size",
            "full size", "k70", "k95", "k100", "g815", "g915", "g512", "g513",
            "alloy elite", "q6", "k10",
        ),
    ):
        return "100%"

    # LampArray or non-default LED count is authoritative when name has no size hint
    if led_count > 0 and (protocol.lower() == "lamparray" or led_count != 104):
        inferred = infer_layout_from_led_count(led_count)
        if inferred:
            return inferred

    return "100%"


def infer_laptop_layout(manufacturer: str = "", model: str = "") -> str:
    """Infer built-in laptop keyboard structure (compact 75% vs 96% with numpad)."""
    combined = f"{manufacturer} {model}".lower()
    if not combined.strip():
        return "75%"

    # Compact 13"/14" or tenkeyless laptops
    if _contains_token(
        combined,
        (
            "g14", "x14", "t14", "x1", "blade 14", "blade 15", "zenbook",
            "transcend 14", "yoga", "surface", "macbook", "13", "14",
        ),
    ):
        return "75%"

    # 15.6"-18" gaming / workstation laptops with integrated numpad
    if _contains_token(
        combined,
        (
            "tuf", "fa506", "fx506", "fa507", "fx507", "fx505", "fa706", "fa707",
            "a15", "f15", "a17", "f17", "g15", "g16", "g17", "g18",
            "g513", "g533", "g614", "g634", "g713", "g733", "g814", "g834",
            "strix", "scar", "legion", "loq", "ideapad", "victus", "omen 16",
            "omen 17", "pavilion 15", "envy 16", "nitro", "helios", "predator",
            "katana", "raider", "vector", "sword", "pulse", "stealth 16",
            "alg", "al15", "al16",
            "inspiron 15", "inspiron 16", "precision", "thinkpad p",
            "thinkpad t15", "thinkpad t16", "thinkpad e15", "thinkpad e16",
            "galaxy book pro 16", "galaxy book ultra", "15", "16", "17", "18",
        ),
    ):
        return "96%"

    return "75%"


def detect_keyboard_layout(
    device_target: str,
    direct_devices: Iterable[object],
    disabled_devices: Iterable[str],
    usb_keyboard_names: Iterable[str] = (),
    manufacturer: str = "",
    laptop_model: Optional[str] = None,
    override_layout: str = "Auto",
) -> DetectedKeyboardLayout:
    """Detect the active keyboard's form factor and structure for live preview."""
    if override_layout in KEYBOARD_LAYOUTS:
        spec = KEYBOARD_LAYOUTS[override_layout]
        return DetectedKeyboardLayout(
            layout_id=override_layout,
            display_name=spec.display_name,
            device_name="Manual Override",
            source="override",
        )

    disabled = set(disabled_devices)

    if device_target == "external":
        for dev in direct_devices:
            name = getattr(dev, "name", "")
            if not name or name in disabled:
                continue
            lid = infer_external_layout(
                name=name,
                vid=int(getattr(dev, "vendor_id", 0)),
                pid=int(getattr(dev, "product_id", 0)),
                led_count=int(getattr(dev, "led_count", 0)),
                protocol=str(getattr(dev, "protocol", "")),
            )
            spec = KEYBOARD_LAYOUTS[lid]
            return DetectedKeyboardLayout(
                layout_id=lid,
                display_name=spec.display_name,
                device_name=name,
                source="external",
            )

        for kb_label in usb_keyboard_names:
            if kb_label and kb_label not in disabled:
                lid = infer_external_layout(name=kb_label)
                spec = KEYBOARD_LAYOUTS[lid]
                return DetectedKeyboardLayout(
                    layout_id=lid,
                    display_name=spec.display_name,
                    device_name=kb_label,
                    source="external",
                )

    model = laptop_model if laptop_model is not None else get_laptop_model_name()
    lid = infer_laptop_layout(manufacturer=manufacturer, model=model)
    spec = KEYBOARD_LAYOUTS[lid]
    dev_label = f"{manufacturer} {model}".strip() or "Built-in Keyboard"
    return DetectedKeyboardLayout(
        layout_id=lid,
        display_name=spec.display_name,
        device_name=dev_label,
        source="builtin",
    )
