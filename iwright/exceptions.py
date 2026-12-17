"""Exceptions raised by the public API."""


class IDeviceError(Exception):
    """Base class for library-specific errors."""


class AmbiguousElementError(IDeviceError, ValueError):
    """More than one element matched the requested locator."""


class DeviceIdentityError(IDeviceError, ConnectionError):
    """Pairing failed or a different device responded."""


class MissingAppFrame(IDeviceError, ValueError):
    """No application frame was available in the accessibility snapshot."""


class InputVerificationError(IDeviceError, RuntimeError):
    """The target field or its final value could not be confirmed."""


class DeviceStateError(IDeviceError, RuntimeError):
    """The requested state could not be established safely."""
