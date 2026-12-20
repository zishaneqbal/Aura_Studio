# Contributing to Aura Studio

Thank you for helping improve Aura Studio! Contributions of all kinds are welcome, including bug fixes, new laptop/external keyboard protocol plugins, UI enhancements, and documentation improvements.

## Getting Started

1. Ensure **Python 3.10+** is installed on Windows 10 / 11.
2. Fork the repository and clone your fork locally:
   ```powershell
   git clone https://github.com/<your-username>/Aura_Studio.git
   cd Aura_Studio
   ```
3. Create a Python virtual environment and install dependencies:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
4. Run the application locally:
   ```powershell
   python .\main.py
   ```
5. Run the unit and UI test suite before opening a Pull Request:
   ```powershell
   python -m unittest discover -s tests -v
   ```

## Adding Support for a New Keyboard

If your external RGB keyboard (USB, 2.4GHz receiver, or Bluetooth) or built-in laptop keyboard is not yet supported:
- Open **Devices & Settings** in Aura Studio and use **Report Issue on GitHub** (when prompted) or **Copy Diagnostics** to include your hardware report:
  - Device name and brand
  - Vendor ID (`VID`) and Product ID (`PID`)
  - Connection transport (`USB`, `2.4GHz`, or `Bluetooth`)
  - Any known HID `UsagePage` / `Report ID`, WMI class, or open-source protocol reference

## Code Guidelines

- Use native Python 3.10+ type hints (`dict[...]`, `list[...]`, `X | None`, `collections.abc`) rather than legacy `typing.Dict`/`List`/`Optional` or `from __future__ import annotations`.
- Follow existing module organization under `aura_studio/hardware/`, `aura_studio/effects/`, `aura_studio/sensors/`, and `aura_studio/ui/`.
- Keep all hardware I/O non-blocking so the UI stays smooth at up to 144 Hz.
- Use standard ASCII hyphens (`-`) in docs, UI strings, and comments (avoid Unicode em dashes).
- Ensure all unit tests in `tests/test_core.py` pass without errors before submitting a PR.
