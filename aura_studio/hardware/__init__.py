"""Hardware backends for built-in laptop RGB and Direct USB/2.4GHz/BT HID."""

from .asus_acpi import AsusAcpiBackend, is_admin, relaunch_as_admin
from .controller import RGBController
from .direct_hid import DirectHidDevice, DirectHidManager, list_all_input_keyboards
from .plugin_manager import HardwarePluginSpec, UnsupportedDevice, download_plugin_for_device
from .universal_laptop import UniversalLaptopBackend

__all__ = [
    "AsusAcpiBackend",
    "DirectHidDevice",
    "DirectHidManager",
    "HardwarePluginSpec",
    "RGBController",
    "UniversalLaptopBackend",
    "UnsupportedDevice",
    "download_plugin_for_device",
    "is_admin",
    "list_all_input_keyboards",
    "relaunch_as_admin",
]
