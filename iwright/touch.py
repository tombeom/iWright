"""Convert normalized coordinates and dispatch HID touch reports."""
import asyncio
from contextlib import asynccontextmanager

from pymobiledevice3.remote.core_device.hid_service import (
    UniversalHIDServiceService, touch_session as mirrored_session,
)


@asynccontextmanager
async def touch_session(rsd):
    """Avoid starting screen capture for a touch on verified iOS versions."""
    version = str(getattr(rsd, "product_version", "")).split(".")
    if version[:2] != ["27", "3"]:
        async with mirrored_session(rsd) as service:
            yield service
        return

    # On 27.3 the main digitizer works independently of the media stream.
    # Starting that stream can obscure the app during the entire gesture.
    # Never retry a dispatched gesture on another transport.
    async with UniversalHIDServiceService(rsd) as service:
        await asyncio.sleep(.3)
        yield service
        await asyncio.sleep(.1)


def point(x, y):
    if not (0 <= x <= 1 and 0 <= y <= 1):
        raise ValueError("Coordinates must be fractions in [0, 1]")
    return round(x * 65535), round(y * 65535)


async def gesture(rsd, start, end=None, duration=0.35):
    async with touch_session(rsd) as hid:
        surface = await hid.active_touchscreen_service_id()
        if end is None:
            await hid.multi_tap([start], service_id=surface)
        else:
            await hid.multi_drag([(*start, *end)], duration=duration, service_id=surface)


async def tap_sequence(rsd, position, *, count=1, hold=.05):
    if not .05 <= hold <= 10:
        raise ValueError("Hold must be between 0.05 and 10 seconds")
    async with touch_session(rsd) as hid:
        surface = await hid.active_touchscreen_service_id()
        for i in range(count):
            if i:
                await asyncio.sleep(.08)
            await hid.multi_tap([position], service_id=surface, hold=hold)


async def pinch(rsd, scale, x, y, duration):
    """Move two contacts horizontally. The whole gesture must fit on screen."""
    if not .05 <= duration <= 5 or not .1 <= scale <= 10 or scale == 1:
        raise ValueError("Expected scale 0.1–10 except 1 and duration 0.05–5")
    radius = .25 * min(1, 1 / scale)
    paths = [(*point(x + sign * radius, y), *point(x + sign * radius * scale, y))
             for sign in (-1, 1)]
    async with touch_session(rsd) as hid:
        surface = await hid.active_touchscreen_service_id()
        await hid.multi_drag(paths, duration=duration, service_id=surface)
