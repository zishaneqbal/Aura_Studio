"""Real-time sensors for audio, wallpaper, screen ambilight, system thermals, and keystrokes."""

from .audio_loopback import AudioLoopbackSensor
from .keyboard_hook import KeystrokeSensor
from .screen_ambilight import ScreenAmbilightSensor
from .system_stats import SystemStatsSensor
from .wallpaper import WallpaperSensor

__all__ = [
    "AudioLoopbackSensor",
    "KeystrokeSensor",
    "ScreenAmbilightSensor",
    "SystemStatsSensor",
    "WallpaperSensor",
]
