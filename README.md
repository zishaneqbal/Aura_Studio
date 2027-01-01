<div align="center">

# <img src="./win%20software/assets/aura_studio.png" width="38" height="38" align="absmiddle" alt="Aura Studio Icon" />&nbsp; AURA STUDIO

**Modern Liquid Glass RGB & Ambilight Studio for Windows 10 / 11**  
*Control your laptop keyboard and external RGB keyboards in one lightweight app - no heavy OEM bloatware or third-party servers required.*

<p align="center">
  <a href="https://github.com/zishaneqbal/Aura_Studio/releases/latest"><img src="https://img.shields.io/badge/version-v2.4.0-00B8D4?style=flat&amp;labelColor=161B22" alt="Version v2.4.0" /></a>
  <a href="https://github.com/zishaneqbal/Aura_Studio/releases"><img src="https://img.shields.io/github/downloads/zishaneqbal/Aura_Studio/total?style=flat&amp;label=downloads&amp;color=00C853&amp;labelColor=161B22" alt="Total Downloads" /></a>
  <a href="https://github.com/zishaneqbal/Aura_Studio"><img src="https://img.shields.io/badge/platform-Windows%2010%2F11-3B82F6?style=flat&amp;labelColor=161B22" alt="Platform Windows 10/11" /></a>
  <a href="https://python.org"><img src="https://img.shields.io/badge/python-3.13%2B-3776AB?style=flat&amp;labelColor=161B22&amp;logo=python&amp;logoColor=white" alt="Python 3.13+" /></a>
  <a href="./LICENSE"><img src="https://img.shields.io/badge/license-MIT-64748B?style=flat&amp;labelColor=161B22" alt="MIT License" /></a>
</p>

<p align="center">
  <a href="https://github.com/zishaneqbal/Aura_Studio/releases/latest/download/AuraStudio_Setup.exe"><img src="./win%20software/assets/btn-installer.svg" height="40" alt="Download Installer" /></a>&nbsp;&nbsp;
  <a href="https://github.com/zishaneqbal/Aura_Studio/releases/latest/download/AuraStudio.exe"><img src="./win%20software/assets/btn-portable.svg" height="40" alt="Portable (.exe)" /></a>&nbsp;&nbsp;
  <a href="https://github.com/zishaneqbal/Aura_Studio/releases"><img src="./win%20software/assets/btn-releases.svg" height="40" alt="All Releases" /></a>
</p>

</div>

https://github.com/user-attachments/assets/30cf313d-8b32-4a8e-8702-17df86d1503d

<p align="center">
  <sub><i>Note: This demo video has been compressed to meet GitHub's 10 MB inline upload limit.</i></sub>
</p>

---

## 🎯 Why Aura Studio?

OEM lighting suites are often heavy, slow, and locked to a single brand. **Aura Studio** replaces them with a single, fast, battery-friendly Liquid Glass studio that unifies **built-in laptop backlights** and **external RGB keyboards** (USB, 2.4GHz wireless receivers, and Bluetooth) with real-time audio, screen, wallpaper, and system-health effects.

---

## 📸 Screenshots

| Rainbow Wave (Diagonal) | Color Cycle (Global Sync) |
| :---: | :---: |
| [![Rainbow Wave Mode](./win%20software/assets/screenshots/preview-rainbow-wave.png)](./win%20software/assets/screenshots/preview-rainbow-wave.png) | [![Color Cycle Mode](./win%20software/assets/screenshots/preview-color-cycle.png)](./win%20software/assets/screenshots/preview-color-cycle.png) |
| *8 directional rainbow flows across built-in and external keys* | *Smooth full-keyboard spectrum rotation with adjustable speed and brightness* |

| System Health (Battery) | Devices & Settings |
| :---: | :---: |
| [![System Health Mode](./win%20software/assets/screenshots/preview-system-health.png)](./win%20software/assets/screenshots/preview-system-health.png) | [![Devices and Settings](./win%20software/assets/screenshots/preview-settings.png)](./win%20software/assets/screenshots/preview-settings.png) |
| *Live per-key gradient meter for GPU temp, CPU load, or battery level* | *Unified hardware output, plugins, startup, refresh rate, backup, and updates* |

---

## ✨ Key Features

- **💎 Optical Liquid Glass UI/UX** - Level 3 frameless Optical Glass popups with spring pop/fade open & close animations and dimmed backdrop scrim, sliding sidebar mode pill, per-key color dissolve + optical sweep flash when switching lighting modes, directional slide page transitions in the 5-step **Welcome Tutorial**, animated mode option panels & dropdowns, orange hover glow on **Copy Diagnostics**, custom `OpticalSlider` controls, responsive pill buttons (`2 * border-radius <= height`), `Space Grotesk` / `Inter` / monospace typography, key-paint hover glow & click ripples, live `CAPS`/`NUM` lock dots on the preview, and brightness-reactive ambient aurora backdrop with auto-detected keyboard layout preview (`60%`, `65%`, `75%`, `TKL`, `96%`, `100%`).
- **🎚️ Universal 4-Step Hardware Brightness** - Clean `[Off, Low, Mid, Full]` control across all modes, with automatic startup hardware sync and bidirectional updates when pressing hardware keyboard brightness buttons (`Fn` keys / HID Consumer hotkeys).
- **⚡ Smooth, Lightweight & Battery-Friendly** - Slimmer runtime with zero `numpy`/`Pillow` bloat (pure-Python radix-2 FFT, `memoryview` Ambilight sampling, and Qt `QImageReader` wallpaper extraction), zero-allocation backdrop buffer, non-blocking hardware I/O thread with idle frame deduplication, cached HiDPI keyboard preview chassis, paused threads/hooks & timers when idle in `Static` or `Off` brightness, dGPU-safe System Health polling (only queries NVIDIA GPU when `GPU Temp` is selected), cached foreground app/PID matching, mode- and battery-aware adaptive refresh (up to **144 Hz** on AC), `WM_DEVICECHANGE` instant hardware auto-detection, flicker-free Screen Ambilight capture, and automatic screen-on continuous sync.
- **🗂️ Profiles, App Auto-Switch, Backup & System Tray** - Switch between `Default`, `Gaming`, `Chill`, `Cinema`, `Thermals`, and `Focus` (create, rename, safely delete with confirmation, or link Start Menu apps/games via instant cached **Apps** picker for automatic switching), back up/restore all settings and profiles as `.json` in Settings, and see live profile/mode/brightness in the tray tooltip while controlling lights on/off, brightness, and profiles (with active checkmarks) right from the Optical Glass system tray menu.
- **🔌 Exact-Match Keyboard Plugins & Auto Background Updater** - Automatically ignores mice (USB, 2.4GHz, Bluetooth), highlights missing external keyboard plugins via a red Settings dot, installs only exact `VID:PID`-compatible plugins (with direct GitHub issue reporting), includes 1-click **Copy Diagnostics**, and automatically downloads GitHub updates in the background with IPv4 fallback, friendly error messages, and automatic post-update cleanup of old installers, temp files, and redundant runtime files (highlighting Settings green with a 1-click **Restart to update** button).

---

## 🎨 10 Real-Time Lighting Modes

| Mode | Description |
| :--- | :--- |
| **Static** | Solid color, Dual Split (L/R), Gradient Sweep, or click-to-paint custom per-key colors directly on the preview |
| **Breathing** | Smooth Sine, Dual Alternate, Heartbeat, or Center Pulse with adjustable `1-100%` speed |
| **Color Cycle** | Global Sync, Slow Drift Wave, or Neon Step spectrum rotation across all keys and zones |
| **Strobe** | Sharp Flash, Dual Strobe, Police Split, or Sparkle with customizable speed |
| **Rainbow Wave** | 8 directional flows: `Left → Right`, `Right → Left`, `Center Out`, `Edges In`, `Top → Bottom`, `Bottom → Top`, `Zig-Zag`, and `Diagonal` |
| **Music Rhythm** | Real-time Windows WASAPI loopback FFT with Automatic Gain Control (AGC) for low system volumes, automatic audio output device hot-swap sync, and independent Bass/Mid/Treble beat tracking across **Spectrum** (8-band vertical EQ), **Bass Pulse** (3-zone radial beat shockwave), **Beat Flash** (L→R beat wave), and **9 color palettes** (`Rainbow`, `Cool`, `Bright`, `Party`, `Cyberpunk`, `Sunset`, `Ocean`, `Aurora`, `Fire`) |
| **Wallpaper Sync** | Extracts distinct vibrant colors from your Windows 11 desktop wallpaper |
| **Screen Ambilight** | Real-time primary monitor color sampling (`Smooth Average`, `Vibrant Boost`, `Fast Reactive`) |
| **System Health** | Real-time per-key progress meter and smooth color gradient driven by **GPU Temp**, **CPU Load**, or **Battery %** |
| **Keystroke Reactive** | Instant `10 ms` detection with accurate numpad, 100-key/full-size shortcut, and left/right modifier syncing across `Single Key Fade`, `Horizontal Wave`, `Ripple Burst`, and `Ambient Flash` |

---

## 🖥️ Universal Hardware Support

### Built-in Laptop Keyboards
- **ASUS**: `ATKACPI` (`\\.\ATKACPI`), `AsusAtkWmi_WMNB`, and ASUS Aura HID (`0x0B05`)
- **Samsung**: Galaxy Book / Odyssey WMI (`SABI` / `SamsungKeyboardBacklight`) & HID (`0x04E8`)
- **Lenovo**: Legion / LOQ / IdeaPad / ThinkPad WMI & ITE RGB HID (`0x048D`)
- **HP**: Omen / Victus / Pavilion `hpqBIntM` WMI & HP HID (`0x03F0`, `0x103C`)
- **Acer**: Predator / Nitro (`AcerGamingFunction` / `WMID_Gaming_RGB_KB` WMI) & **Acer ALG** (`InsydeDCHU.dll` / `CLEVO_GET` WMI)
- **MSI**: SteelSeries (`0x1038`) & Mystic Light (`0x1462`) HID
- **Dell / Alienware**: AlienFX HID (`0x187C`, `0x0D62`)
- **Razer Blade**: Razer HID (`0x1532`)
- **Gigabyte / Clevo / Tongfang**: ITE RGB HID (`0x048D`)
- **Windows 11 Built-in Dynamic Lighting**: Standard `HID LampArray` (`UsagePage 0x59`)

### External RGB Keyboards (USB, 2.4GHz Receiver & Bluetooth)
- **Native Direct HID** - `HID LampArray`, `QMK / VIA / VIAL`, `Portronics / BY Tech Hydra 10` (`0x258A:0x010C`), `Logitech HID++ 2.0`, `ASUS Aura`, `Razer Chroma`, `Corsair`, `SteelSeries`, and `HyperX`.
- **1-Click Plugin Support** - Any other keyboard is detected with its transport (`USB`, `2.4GHz`, or `Bluetooth`) and can download its HID plugin in one click.

---

## 🚀 Getting Started

### Option 1: Install on Windows (Recommended)
1. **[Download AuraStudio_Setup.exe](https://github.com/zishaneqbal/Aura_Studio/releases/latest/download/AuraStudio_Setup.exe)** *(or from [GitHub Releases](https://github.com/zishaneqbal/Aura_Studio/releases/latest))*.
2. Run the standard Windows Setup Wizard, accept the MIT License Agreement, and choose your install folder & options (Desktop/Start Menu shortcuts, optional Windows Auto-Start, and Add/Remove Programs uninstaller).

### Option 2: Portable App
- **[Download AuraStudio.exe](https://github.com/zishaneqbal/Aura_Studio/releases/latest/download/AuraStudio.exe)** and run it directly - no installation required.

> **Windows SmartScreen Note:** Because Aura Studio is an independent open-source app without a paid code-signing certificate yet, Windows may show *"Windows protected your PC"* on first launch. Click **More info** -> **Run anyway** to continue safely.

### Option 3: Run & Build from Source
```powershell
# 1. Create and activate virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt

# 3. Launch Aura Studio
python .\main.py

# 4. Run unit & UI tests
python -m unittest discover -s tests -v
```

To rebuild `AuraStudio.exe` and `AuraStudio_Setup.exe` *(requires [Inno Setup 6](https://jrsoftware.org/isinfo.php): `winget install JRSoftware.InnoSetup`)*:
```powershell
cd ".\win software"
..\.venv\Scripts\python.exe .\build_package.py
```

> **Note:** On ASUS laptops, click **Run as Admin** in the top-right if `\\.\ATKACPI` requires administrator elevation on your BIOS version.

---

## 📁 Project Structure

```text
Keyboard/
├── main.py                        # Application entry point & Win32 AppUserModelID setup
├── requirements.txt               # Python dependencies
├── aura_studio/
│   ├── config.py                  # Profiles, palettes, brightness scales & config migration
│   ├── effects/engine.py          # Real-time RGB & audio/sensor effect engine
│   ├── hardware/
│   │   ├── asus_acpi.py           # ASUS ATKACPI / WMI / Aura HID driver
│   │   ├── universal_laptop.py    # Multi-brand laptop backlight & RGB backend
│   │   ├── direct_hid.py          # Direct USB / 2.4GHz / Bluetooth HID & Hydra 10 protocol
│   │   ├── plugin_manager.py      # 1-click hardware encoding & plugin downloader
│   │   └── controller.py          # Async non-blocking hardware I/O coordinator
│   ├── sensors/                   # WASAPI audio FFT, keystroke hook, ambilight, wallpaper, stats
│   └── ui/                        # Liquid Glass theme, main window, keyboard preview, settings, tray
├── tests/test_core.py             # Unit & offscreen UI tests
└── win software/                  # PyInstaller spec, Inno Setup script, assets & build script
```
