"""Synchronous device automation over Wi-Fi."""
from .accessibility import Element, Screen
from .exceptions import (
    AmbiguousElementError, DeviceIdentityError, DeviceStateError, IDeviceError,
    InputVerificationError, MissingAppFrame,
)
from .locator import Locator
from .idevice import IDevice, sync_idevice

__all__ = [
    "sync_idevice", "IDevice", "Locator", "Element", "Screen", "IDeviceError",
    "AmbiguousElementError", "DeviceIdentityError", "DeviceStateError", "InputVerificationError", "MissingAppFrame",
]
