"""Read the backlight and passcode lock independently; never enter a passcode."""
import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from pymobiledevice3.remote.core_device.device_info import DeviceInfoService, select_display
from pymobiledevice3.remote.core_device.hid_service import (
    HID_BUTTON_STATE_DOWN, HID_BUTTON_STATE_UP, IndigoHIDService,
)
from pymobiledevice3.services.power_assertion import PowerAssertionService

from .exceptions import DeviceStateError, InputVerificationError


async def screen_on(rsd):
    async with DeviceInfoService(rsd) as info:
        panel = select_display(await info.get_display_info())
    state = panel.get("backlightState")
    if state == "off":
        return False
    if state in ("activeOn", "inactiveOn", "on"):
        return True
    raise DeviceStateError("Unknown display state; no power button sent")


async def button(rsd, usage):
    async with IndigoHIDService(rsd) as hid:
        await hid.send_button(12, usage, HID_BUTTON_STATE_DOWN)
        try:
            await asyncio.sleep(0.05)
        finally:
            await hid.send_button(12, usage, HID_BUTTON_STATE_UP)


async def set_screen(rsd, enabled):
    """Return True only if a transition was requested and observed."""
    if await screen_on(rsd) == enabled:
        return False
    # Home wakes an idle device. A second power press could reverse the action.
    await button(rsd, 0x40 if enabled else 0x30)
    for delay in (0.65, 0.45, 0.8, 1.0):
        await asyncio.sleep(delay)
        if await screen_on(rsd) == enabled:
            return True
    raise InputVerificationError("Screen transition not confirmed; check is_screen_on()")


async def locked(client):
    value = await client.get_value(key="PasswordProtected")
    if not isinstance(value, bool):
        raise DeviceStateError("Unknown passcode lock state")
    return value


async def wait_unlocked(client):
    while await locked(client):
        await asyncio.sleep(1)


@asynccontextmanager
async def stay_awake(rsd):
    """Renew a time-limited power assertion while the session is active."""
    async def acquire():
        async with PowerAssertionService(rsd) as agent:
            async with agent.create_power_assertion(
                "PreventUserIdleSystemSleep", "iWright", 300, "Active automation session"
            ):
                pass

    async def renew():
        while True:
            await asyncio.sleep(120)
            try:
                async with asyncio.timeout(10):
                    await acquire()
            except Exception as exc:
                logging.getLogger(__name__).warning("Sleep prevention renewal failed (%s)", type(exc).__name__)

    await acquire()
    task = asyncio.create_task(renew())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
