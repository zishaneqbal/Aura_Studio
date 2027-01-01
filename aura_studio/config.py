"""Configuration, profiles, and Windows startup persistence for Aura Studio."""

import json
import os
import sys
import winreg
from dataclasses import asdict, dataclass, field
from pathlib import Path

RGB = tuple[int, int, int]

APP_NAME = "Aura Studio"
APPDATA_DIR = Path(os.environ.get("APPDATA", Path.home())) / "AuraStudio"
LEGACY_APPDATA_DIR = Path(os.environ.get("APPDATA", Path.home())) / "TufAuraStudio"
CONFIG_PATH = APPDATA_DIR / "config.json"
RUN_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE_NAME = "AuraStudio"

DEFAULT_MODES = [
    "Static",
    "Breathing",
    "Color Cycle",
    "Strobe",
    "Rainbow Wave",
    "Music Rhythm",
    "Wallpaper Sync",
    "Screen Ambilight",
    "System Health",
    "Keystroke Reactive",
]

MODE_STYLE_OPTIONS: dict[str, tuple[str, ...]] = {
    "Static": ("Solid Zone", "Dual Split (L/R)", "Gradient Sweep", "Per-Key Paint"),
    "Breathing": ("Smooth Sine", "Dual Alternate", "Heartbeat", "Center Pulse"),
    "Color Cycle": ("Global Sync", "Slow Drift Wave", "Neon Step"),
    "Strobe": ("Sharp Flash", "Dual Strobe", "Police Split", "Sparkle"),
    "Rainbow Wave": (
        "Left → Right",
        "Right → Left",
        "Center Out",
        "Edges In",
        "Top → Bottom",
        "Bottom → Top",
        "Zig-Zag",
        "Diagonal",
    ),
    "Music Rhythm": ("Spectrum", "Bass Pulse", "Beat Flash"),
    "Screen Ambilight": ("Smooth Average", "Vibrant Boost", "Fast Reactive"),
    "System Health": ("GPU Temp", "CPU Load", "Battery"),
    "Keystroke Reactive": ("Single Key Fade", "Horizontal Wave", "Ripple Burst", "Ambient Flash"),
}

RELEASE_NOTES: dict[str, list[str]] = {
    "2.4.0": [
        "Much Smaller App Size: Removed heavy extra libraries to shrink the installed app by ~40 MB without losing any features or effects.",
        "Smooth Glass Popups & Page Slides: Settings, alerts, and the Welcome Tutorial now open and close smoothly in dark frosted glass windows, and tutorial pages slide cleanly on Next and Back.",
        "Lighting Mode Switch Effects: Switching modes glides the sidebar highlight pill, blends key colors into the new effect, and sweeps a soft light wave across the keyboard preview.",
        "Better Button & Tray Feedback: Fixed the Done button in Settings, added an orange hover glow to Copy Diagnostics, and updated the tray icon tooltip to show your active profile, mode, and brightness.",
        "Lower Battery & CPU Use: Sensors and background timers now sleep completely when unused or when lights are Off, and lights recover cleanly when turned Off and back On in any mode.",
        "Better Wallpaper Sync & Speed Control: Fixed wallpaper color extraction and tuned Effect Speed so 100% speed feels smoother and more balanced.",
    ],
    "2.3.9": [
        "Smoother Transitions: Soft color fades when switching modes, profiles, or colors, faster popup animations, and key-paint glow/ripple feedback.",
        "Lower CPU & Battery Use: Smarter idle updates, cached keyboard preview drawing, smoother settings saves, and more fluid Music Rhythm bars.",
        "Faster Link App Picker: Opens right away with a smooth fade-in while loading your Start Menu apps in the background.",
        "Fixed Ambilight Cursor Flicker: Your mouse cursor no longer flickers over sliders in Screen Ambilight mode.",
        "Better Updates & Auto Cleanup: Clearer offline error messages, automatic retry when a connection stalls, and automatic cleanup of old installers and temp files after updating (settings and plugins stay safe).",
    ],
    "2.3.8": [
        "Auto-Switch for Apps & Games: Click Apps under Profiles to link installed Start Menu apps or games so your keyboard lighting switches automatically when you open them.",
        "Quick Tray Controls: Right-click the tray icon to turn lights on or off directly, with checkmarks showing your active profile and brightness.",
        "Backup & Restore: Save or restore all of your settings and profiles at once from Settings.",
        "Cleaner Settings & First-Run Guide: Redesigned Settings into a single clean layout, added always-on green dots for Caps Lock and Num Lock on the preview, and added a 5-step Welcome Tutorial for new users.",
        "Better Keystroke Reactive Sync: Fixed numpad keys, shortcut keys, and Right Ctrl on 100-key and full-size keyboards so the preview lights the exact key you press.",
    ],
    "2.3.7": [
        "Faster Startup: Installed Aura Studio now opens faster with no extra unpacking on every launch.",
        "Standard Windows Setup: Switched to a native Windows installer with a clean MIT License Agreement screen and smoother silent updates.",
        "Mice Ignored: Connected mice (USB, 2.4GHz, or Bluetooth) are no longer detected as keyboards.",
        "Glass Popups & Delete Confirm: Added a confirmation box before deleting a profile and updated all popups and tooltips to match the app's glass look.",
        "Cleaner Alignment: Reorganized Settings, centered the Settings gear and profile buttons, and blocked accidental mouse-wheel dropdown switches.",
        "Lower CPU & Battery Use: Lighter background updates in Static, Ambilight, and minimized states.",
    ],
    "2.3.6": [
        "Automatic Background Updates: New updates download quietly in the background, and the Settings icon turns green when a new update is ready to be installed.",
        "Accurate CPU Load & Live Meter: System Health mode now reads your CPU usage reliably and displays a live progress meter across your keyboard.",
        "Cleaner UI & Colorful Buttons: Hid the hex color codes from color buttons, gave Settings and Color Picker buttons matching colored glass styles, and fixed alignment in the What's New popup.",
        "No More Accidental Spacebar Popups: Pressing the Spacebar after choosing a mode type or closing Settings no longer reopens menus or Settings.",
    ],
    "2.3.5": [
        "Acer ALG Laptop Support: Added full RGB keyboard detection, brightness control, and numpad layout preview for Acer ALG laptops and Clevo-based systems.",
        "Smoother Laptop Sync: Improved background hardware communication so laptops controlled by built-in system drivers sync reliably, and automatically prompt Run as Admin if needed.",
        "1-Click Support Info: Added a Copy Diagnostics button in Settings so you can easily copy your keyboard hardware details if you ever need help.",
    ],
    "2.3.4": [
        "Better Music Lights: Keyboard lights now stay bright even when your volume is low, keep working smoothly when you switch headphones or speakers, and react more accurately to different beats across your keyboard.",
        "No More Lights Turning Off on Startup: If your keyboard is already lit when you open Aura Studio, it now stays on and switches smoothly to your chosen lighting style.",
        "Cleaner Small-Window Layout: Fixed buttons changing shape or text overlapping when you make the app window smaller.",
        "Smarter Device Add-On Alerts: Added a red dot on the Settings icon if a connected keyboard needs an extra add-on, showing only the right add-on for your exact keyboard (or an easy way to report it if one isn't available yet).",
    ],
    "2.3.3": [
        "Updated selection bars to recessed dark optical wells with visible chevrons, removing extra right-side padding and text truncation in Settings.",
        "Styled slider status badges as Graphite Pills (#171A25) and the top-right hardware status badge as a Ghost Pill.",
        "Streamlined the Settings update button into a single seamless Check for Updates -> Download Update -> Install Update flow.",
    ],
    "2.3.2": [
        "Fixed disabled button text visibility (including the Downloading update button in Settings) with explicit Optical Glass disabled styles.",
        "Improved in-app GitHub update download feedback before switching to the Install button.",
    ],
    "2.3.1": [
        "Upgraded the entire UI to the Dark Optical Liquid Glass design system across all cards, sidebars, dropdowns, checkboxes, and full-pill buttons/badges.",
        "Added custom-painted OpticalSlider controls with aligned Brightness and Effect Speed tracks, recessed wells, and frosted glass thumbs.",
        "Added Space Grotesk, Inter, and monospace HUD typography along with smooth OutExpo (0.9s) window reveal animations.",
        "Synced app background ambient aurora brightness with your keyboard brightness level.",
        "Improved in-app GitHub updater to auto-check in Settings and cleanly restart Aura Studio after silent installation.",
    ],
    "2.3.0": [
        "Added selectable Mode Types across lighting modes, including 8 Rainbow Wave directions (Left to Right, Right to Left, Center Out, Edges In, Top to Bottom, Bottom to Top, Zig-Zag, Diagonal) and 4 Keystroke Reactive styles (Single Key Fade, Horizontal Wave, Ripple Burst, Ambient Flash).",
        "Upgraded the entire UI and dropdown menus to an Optical Liquid Glass design with multi-stop depth gradients, directional specular highlights, compact non-overlapping dropdowns, and glass keycaps.",
        "Upgraded the Hardware Plugin Downloader with multi-mode chipset templates and live HID descriptor probing (including Bluetooth BEKEN keyboards), plus instant WM_DEVICECHANGE automatic hardware re-detection.",
        "Added periodic GitHub update checking (with a Settings icon badge dot), in-app downloader, and 1-click Silent Installer under App Settings, plus clean Ctrl + C terminal exit support.",
    ],
    "2.2.0": [
        "Added automatic keyboard size and structure detection (60%, 65%, 75%, TKL 80%, 96% / Laptop Numpad, and 100% Full-Size) via BIOS hardware identification, HID LampArray, and product matching, plus a manual layout override in Settings.",
        "Live keyboard preview prioritizes your built-in laptop layout in All Devices mode while syncing all connected keyboards, and adapts to your external keyboard when External Only is selected.",
        "Added universal brightness slider sync across built-in laptops and external keyboards when adjusting brightness via keyboard hardware buttons (Fn brightness keys / HID Consumer hotkeys).",
        "Improved keycap alignment, 2u vertical numpad keys, and cluster spacing across compact, TKL, and numpad layouts.",
    ],
    "2.1.0": [
        "Added a setting to automatically turn off keyboard lights when the screen turns off or the PC sleeps, and wake them back up when the screen turns on.",
        'Fixed an exit bug where closing the window with "Minimize to System Tray" unticked left a frozen tray icon behind.',
        "Improved responsiveness, battery efficiency, and multi-device hardware reliability.",
    ],
    "2.0.0": [
        "Liquid Glass UI/UX across all cards, buttons, sliders, and dropdowns.",
        "Universal multi-brand laptop support (ASUS, Samsung, Lenovo, HP, Acer, MSI, Dell/Alienware, Razer, Gigabyte, Windows 11 LampArray).",
        "Native Direct HID external keyboard support (USB, 2.4GHz receivers, Bluetooth) including Portronics / BY Tech Hydra 10.",
        "1-click hardware plugin downloader when an external keyboard needs a custom encoding.",
        "Fixed 4-step [Off, Low, Mid, Full] brightness, Spectrum 8-band EQ, Bass Pulse shockwave, and Wallpaper Sync improvements.",
        "Battery-aware adaptive refresh (up to 144 Hz on AC) and continuous screen-on sync.",
    ],
}

MUSIC_PALETTES: dict[str, list[RGB]] = {
    "Rainbow": [(255, 0, 85), (255, 165, 0), (0, 230, 118), (0, 212, 255), (124, 92, 255)],
    "Cool": [(0, 212, 255), (56, 189, 248), (99, 102, 241), (168, 85, 247)],
    "Bright": [(255, 235, 59), (0, 245, 212), (255, 64, 129)],
    "Party": [(255, 0, 128), (255, 214, 10), (0, 255, 170), (138, 43, 226)],
    "Cyberpunk": [(0, 212, 255), (255, 0, 128)],
    "Sunset": [(255, 59, 48), (255, 149, 0), (255, 214, 10)],
    "Ocean": [(0, 119, 182), (0, 212, 255), (144, 224, 239)],
    "Aurora": [(0, 230, 118), (0, 212, 255), (124, 92, 255)],
    "Fire": [(255, 20, 0), (255, 110, 0), (255, 220, 60)],
}

BRIGHTNESS_LABELS = ("Off", "Low", "Mid", "Full")
BRIGHTNESS_SCALES = (0.0, 0.35, 0.68, 1.0)

@dataclass
class Profile:
    name: str = "Default"
    mode: str = "Music Rhythm"
    color: list[int] = field(default_factory=lambda: [0, 212, 255])
    secondary_color: list[int] = field(default_factory=lambda: [168, 85, 247])
    brightness: int = 3  # 0=Off, 1=Low, 2=Mid, 3=Full
    speed: int = 60        # 1..100 %
    music_style: str = "Spectrum"  # Spectrum | Bass Pulse | Beat Flash
    music_palette: str = "Rainbow"
    music_sensitivity: float = 1.4
    ambilight_smoothing: float = 0.25
    health_source: str = "GPU Temp"  # GPU Temp | CPU Load | Battery
    reactive_decay_ms: int = 350
    per_key_colors: dict[str, list[int]] = field(default_factory=dict)
    mode_styles: dict[str, str] = field(default_factory=dict)
    app_exe: str = ""  # Optional comma-separated foreground .exe names for auto-switch

    def get_mode_style(self, mode: str | None = None) -> str:
        m = mode or self.mode
        if m == "Music Rhythm":
            return self.music_style
        if m == "System Health":
            return self.health_source
        opts = MODE_STYLE_OPTIONS.get(m, ())
        val = self.mode_styles.get(m, "")
        if val in opts:
            return val
        return opts[0] if opts else ""

    def set_mode_style(self, mode: str, style: str) -> None:
        if mode == "Music Rhythm":
            self.music_style = style
        elif mode == "System Health":
            self.health_source = style
        self.mode_styles[mode] = style

def _default_profiles() -> dict[str, Profile]:
    return {
        "Default": Profile(
            name="Default",
            mode="Music Rhythm",
            color=[0, 212, 255],
            secondary_color=[168, 85, 247],
            brightness=3,
            speed=60,
        ),
        "Gaming": Profile(
            name="Gaming",
            mode="Keystroke Reactive",
            color=[255, 59, 48],
            secondary_color=[255, 184, 0],
            brightness=3,
            speed=75,
        ),
        "Chill": Profile(
            name="Chill",
            mode="Wallpaper Sync",
            color=[124, 92, 255],
            secondary_color=[0, 212, 255],
            brightness=2,
            speed=40,
        ),
        "Cinema": Profile(
            name="Cinema",
            mode="Screen Ambilight",
            color=[255, 255, 255],
            secondary_color=[0, 180, 255],
            brightness=3,
            speed=55,
        ),
        "Thermals": Profile(
            name="Thermals",
            mode="System Health",
            color=[0, 212, 255],
            secondary_color=[255, 69, 58],
            brightness=3,
            speed=50,
            health_source="GPU Temp",
        ),
        "Focus": Profile(
            name="Focus",
            mode="Static",
            color=[56, 189, 248],
            secondary_color=[99, 102, 241],
            brightness=2,
            speed=50,
        ),
    }

@dataclass
class AppConfig:
    schema_version: int = 4
    last_seen_version: str = ""
    active_profile: str = "Default"
    minimize_to_tray: bool = True
    start_minimized: bool = False
    auto_start: bool = False
    follow_screen_power: bool = True
    device_target: str = "all"  # all | builtin | external
    preview_layout: str = "Auto"  # Auto | 60% | 65% | 75% | TKL | 96% | 100%
    disabled_devices: list[str] = field(default_factory=list)
    fps_limit: int = 30
    first_run_done: bool = False
    app_auto_switch: bool = False
    profiles: dict[str, Profile] = field(default_factory=_default_profiles)

def _get_config_path() -> Path:
    """Return writable config path (%APPDATA%/AuraStudio/config.json or local fallback)."""
    try:
        APPDATA_DIR.mkdir(parents=True, exist_ok=True)
        return CONFIG_PATH
    except OSError:
        return Path(__file__).resolve().parent.parent / "config.json"

def _migrate_profile_v1_to_v2(p: Profile) -> None:
    """Normalize brightness to 0..3 [Off, Low, Mid, Full] and speed to 1..100."""
    b = int(p.brightness)
    if b > 3:
        if b <= 0:
            p.brightness = 0
        elif b <= 40:
            p.brightness = 1
        elif b <= 75:
            p.brightness = 2
        else:
            p.brightness = 3
    else:
        p.brightness = max(0, min(3, b))

    if p.speed <= 2:
        p.speed = [25, 55, 90][max(0, min(2, p.speed))]
    else:
        p.speed = max(1, min(100, int(p.speed)))

def load_config() -> AppConfig:
    """Load configuration from %APPDATA%/AuraStudio/config.json (with legacy fallback)."""
    path = _get_config_path()
    legacy_path = LEGACY_APPDATA_DIR / "config.json"

    if not path.exists() and legacy_path.exists():
        try:
            path.write_text(legacy_path.read_text(encoding="utf-8"), encoding="utf-8")
        except OSError:
            pass

    if not path.exists():
        cfg = AppConfig()
        save_config(cfg)
        return cfg

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        schema_ver = int(raw.get("schema_version", 1))
        profiles: dict[str, Profile] = {}
        for pname, pdata in raw.get("profiles", {}).items():
            prof = Profile(**{
                k: v for k, v in pdata.items() if k in Profile.__dataclass_fields__
            })
            if schema_ver < 4:
                _migrate_profile_v1_to_v2(prof)
            else:
                prof.brightness = max(0, min(3, int(prof.brightness)))
                prof.speed = max(1, min(100, int(prof.speed)))
            profiles[pname] = prof

        if not profiles:
            profiles = _default_profiles()
        elif schema_ver < 3:
            for pname, pdefault in _default_profiles().items():
                if pname not in profiles:
                    profiles[pname] = pdefault

        active = raw.get("active_profile", "Default")
        if active not in profiles:
            active = next(iter(profiles))

        target = raw.get("device_target", "all")
        if target not in ("all", "builtin", "external"):
            target = "all"

        disabled = raw.get("disabled_devices", raw.get("disabled_openrgb_devices", []))

        cfg = AppConfig(
            schema_version=4,
            last_seen_version=str(raw.get("last_seen_version", "")),
            active_profile=active,
            minimize_to_tray=raw.get("minimize_to_tray", True),
            start_minimized=raw.get("start_minimized", False),
            auto_start=raw.get("auto_start", False),
            follow_screen_power=raw.get("follow_screen_power", True),
            device_target=target,
            preview_layout=str(raw.get("preview_layout", "Auto")),
            disabled_devices=list(disabled),
            fps_limit=int(raw.get("fps_limit", 30)),
            first_run_done=bool(raw.get("first_run_done", False)),
            app_auto_switch=bool(raw.get("app_auto_switch", False)),
            profiles=profiles,
        )
        if schema_ver < 4:
            save_config(cfg)
        return cfg
    except Exception:
        return AppConfig()

def save_config(cfg: AppConfig) -> None:
    """Persist configuration to disk."""
    try:
        path = _get_config_path()
        data = asdict(cfg)
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except OSError:
        pass

def set_windows_autostart(enabled: bool, start_minimized: bool = True) -> bool:
    """Register or unregister Aura Studio in Windows Startup (HKCU)."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                flag = " --minimized" if start_minimized else ""
                if getattr(sys, "frozen", False):
                    cmd = f'"{sys.executable}"{flag}'
                else:
                    script = Path(__file__).resolve().parent.parent / "main.py"
                    cmd = f'"{sys.executable}" "{script}"{flag}'
                winreg.SetValueEx(key, RUN_VALUE_NAME, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, RUN_VALUE_NAME)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False
