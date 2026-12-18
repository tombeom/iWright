"""Synchronous device controls with a dedicated event loop for the tunnel."""
import asyncio
import threading
from contextlib import AsyncExitStack, contextmanager
from pathlib import Path

from . import power, touch, keyboard, apps, metrics
from .connection import session
from .locator import Locator
from .touch import point


class IDevice:
    def __init__(self, loop, device):
        self.loop, self._backend = loop, device
        self._lock = threading.Lock()

    def _call(self, coro, timeout=20):
        async def bounded():
            async with asyncio.timeout(timeout):
                return await coro
        with self._lock:
            if not self.loop.is_running():
                coro.close()
                raise RuntimeError("Session closed")
            return asyncio.run_coroutine_threadsafe(bounded(), self.loop).result()

    def is_screen_on(self):
        return self._call(power.screen_on(self._backend.rsd))

    def is_locked(self):
        return self._call(power.locked(self._backend.client))

    def wait_for_unlock(self, timeout=60):
        """Wait for user authentication without entering any credentials."""
        self._call(power.wait_unlocked(self._backend.client), timeout)

    def wake(self):
        """Wake the display, without unlocking. True if the display changed."""
        return self._call(power.set_screen(self._backend.rsd, True))

    def sleep(self):
        """Turn off the display. This can lock the device."""
        return self._call(power.set_screen(self._backend.rsd, False))

    def home(self):
        self._call(power.button(self._backend.rsd, 0x40))

    def snapshot(self, timeout=15):
        """Return screen dimensions in points and visible elements."""
        return self._call(self._backend.read(), timeout)

    def read(self, timeout=15):
        return self.snapshot(timeout).elements

    def get_by_text(self, name, *, exact=True):
        return Locator(self, name, exact=exact)

    def get_by_role(self, role, *, name=None, exact=True):
        return Locator(self, name, role, exact=exact)

    def wait_for_text(self, name, *, exact=True, timeout=12):
        return self.get_by_text(name, exact=exact).wait_for(timeout)

    def list_apps(self, timeout=30):
        """Return CoreDevice app records, excluding hidden and internal apps."""
        return self._call(self._backend.list_apps(), timeout)

    def running_apps(self, installed=None):
        """Return bundle ID to PID, optionally reusing list_apps()."""
        return self._call(apps.running_apps(self._backend.rsd, installed), 30)

    def is_running(self, bundle_id):
        return bundle_id in self.running_apps()

    def terminate(self, bundle_id):
        return self._call(apps.terminate(self._backend.rsd, bundle_id), 30)

    def restart(self, bundle_id):
        return self.launch(bundle_id, restart=True)

    def battery(self):
        return self._call(metrics.battery(self._backend.client))

    def performance(self, detailed=True):
        return self._call(metrics.performance(self._backend.rsd, detailed))

    def volume_up(self):
        self._call(power.button(self._backend.rsd, 0xe9))

    def volume_down(self):
        self._call(power.button(self._backend.rsd, 0xea))

    def mute(self):
        self._call(power.button(self._backend.rsd, 0xe2))

    def launch(self, bundle_id, *, restart=False):
        return self._call(self._backend.launch(bundle_id, restart=restart))

    def press(self, key):
        self._call(keyboard.press(self._backend.rsd, key))

    def double_tap(self, x, y):
        self._call(touch.tap_sequence(self._backend.rsd, point(x, y), count=2))

    def long_press(self, x, y, duration=.75):
        self._call(touch.tap_sequence(self._backend.rsd, point(x, y), hold=duration))

    def drag(self, x1, y1, x2, y2, duration=.5):
        if not .05 <= duration <= 5:
            raise ValueError("Invalid duration")
        self._call(self._backend.gesture(point(x1, y1), point(x2, y2), duration))

    def pinch(self, scale, *, x=.5, y=.5, duration=.5):
        self._call(touch.pinch(self._backend.rsd, scale, x, y, duration))

    def screenshot(self, path=None):
        data = self._call(self._backend.screenshot())
        if path is not None:
            Path(path).write_bytes(data)
        return data

    def tap(self, x, y):
        self._call(self._backend.gesture(point(x, y)))

    def swipe(self, direction, duration=0.35):
        gestures = {"up": ((.5, .75), (.5, .25)), "down": ((.5, .25), (.5, .75)),
                      "left": ((.75, .5), (.25, .5)), "right": ((.25, .5), (.75, .5))}
        if direction not in gestures:
            raise ValueError("Expected up, down, left or right")
        start, end = gestures[direction]
        if not 0.05 <= duration <= 5:
            raise ValueError("Invalid duration")
        self._call(self._backend.gesture(point(*start), point(*end), duration))


@contextmanager
def sync_idevice(host, *, udid, pairing_file, timeout=30, auto_wake=False,
                 keep_awake=False, sleep_on_exit=False):
    """Keep heartbeat and tunnel alive between synchronous calls."""
    if not all(isinstance(x, bool) for x in (auto_wake, keep_awake, sleep_on_exit)):
        raise TypeError("Screen options must be boolean")
    loop = asyncio.new_event_loop()
    stack = AsyncExitStack()
    ready = threading.Event()

    def serve():
        asyncio.set_event_loop(loop)
        loop.call_soon(ready.set)
        loop.run_forever()
        pending = asyncio.all_tasks(loop)
        for task in pending:
            task.cancel()
        loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
        loop.run_until_complete(loop.shutdown_asyncgens())
        loop.close()

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    ready.wait()
    device = IDevice(loop, None)
    try:
        device._backend = device._call(stack.enter_async_context(session(host, udid, pairing_file)), timeout)
        rsd = device._backend.rsd
        if sleep_on_exit:
            stack.push_async_callback(power.set_screen, rsd, False)
        if auto_wake:
            device.wake()
        if keep_awake:
            device._call(stack.enter_async_context(power.stay_awake(rsd)))
        yield device
    except BaseException as error:
        try:
            device._call(stack.aclose(), 25)
        except Exception as cleanup:
            error.add_note(f"iWright cleanup failed: {type(cleanup).__name__}")
        raise
    else:
        device._call(stack.aclose(), 25)
    finally:
        loop.call_soon_threadsafe(loop.stop)
        thread.join()
