"""Locate elements in fresh accessibility snapshots."""
import asyncio
import unicodedata

from . import keyboard
from .accessibility import clear_buttons
from .exceptions import AmbiguousElementError, InputVerificationError
from .touch import point, tap_sequence


def normalize(s):
    return unicodedata.normalize("NFC", s).strip()


class Locator:
    def __init__(self, device, name=None, role=None, *, exact=True, index=None):
        if name is None and not role:
            raise ValueError("Provide a name or role")
        self.device, self.role = device, role
        self.name = normalize(name) if name is not None else None
        if self.name == "":
            raise ValueError("Missing accessible name")
        self.exact, self.index = exact, index

    def nth(self, index):
        """Select a zero-based visible match in accessibility order."""
        if type(index) is not int or index < 0:
            raise ValueError("Expected a nonnegative index")
        return Locator(self.device, self.name, self.role, exact=self.exact, index=index)

    def _all(self, screen):
        def matches(item):
            if self.role is not None and item.role != self.role:
                return False
            if self.name is None:
                return True
            label = normalize(item.label)
            return label == self.name if self.exact else self.name.casefold() in label.casefold()

        found = tuple(e for e in screen.elements if matches(e))
        if self.index is None:
            return found
        return found[self.index:self.index + 1]

    def all(self, timeout=15):
        return self._all(self.device.snapshot(timeout))

    def count(self, timeout=15):
        return len(self.all(timeout))

    def is_visible(self, timeout=15):
        return bool(self.all(timeout))

    def _match(self, screen):
        found = self._all(screen)
        if len(found) > 1:
            raise AmbiguousElementError("Multiple matches; narrow the role or use nth()")
        return found[0] if found else None

    async def _wait(self, stable=False):
        previous = None
        while True:
            screen = await self.device._backend.read()
            item = self._match(screen)
            if item and (not stable or (item.enabled and previous == (item, screen.width, screen.height))):
                return screen, item
            previous = (item, screen.width, screen.height)
            await asyncio.sleep(0.15)

    def wait_for(self, timeout=12):
        return self.device._call(self._wait(), timeout)[1]

    def wait_for_hidden(self, timeout=12):
        async def hidden():
            while self._all(await self.device._backend.read()):
                await asyncio.sleep(.2)
        self.device._call(hidden(), timeout)

    def scroll_into_view(self, *, max_swipes=4, timeout=30, direction="up"):
        """Direction describes finger movement, not list movement."""
        if direction not in ("up", "down"):
            raise ValueError("Expected up or down")
        start, end = (.72, .37) if direction == "up" else (.37, .72)
        if not isinstance(max_swipes, int) or max_swipes < 0:
            raise ValueError("max_swipes must be a nonnegative integer")

        async def find():
            for attempt in range(max_swipes + 1):
                screen = await self.device._backend.read()
                if item := self._match(screen):
                    return item
                if attempt == max_swipes:
                    break
                if not screen.elements or screen.width >= screen.height:
                    raise RuntimeError("Expected a populated portrait screen")
                await self.device._backend.gesture(point(.5, start), point(.5, end), .45)
                await asyncio.sleep(.4)
            raise LookupError("Element not found within the swipe limit")

        return self.device._call(find(), timeout)

    def get_value(self, timeout=12):
        return self.wait_for(timeout).value

    async def _click(self, fill=None, *, count=1, hold=None, typing=None):
        screen, item = await self._wait(stable=True)
        if screen.width >= screen.height:
            raise ValueError("Only single-display portrait mode is supported")
        if fill is not None and item.role not in ("text_field", "search_field"):
            raise ValueError("fill requires a normal editable field")
        x, y, w, h = item.frame
        center = point((x + w / 2) / screen.width, (y + h / 2) / screen.height)
        if count == 2 or hold is not None:
            await tap_sequence(self.device._backend.rsd, center, count=count,
                               hold=.05 if hold is None else hold)
            return
        if fill is None or not item.editing:
            await self.device._backend.gesture(center)
        if fill is not None:
            for _ in range(5):
                await asyncio.sleep(.15)
                current = await self.device._backend.read()
                focused = self._match(current)
                if focused and focused.key == item.key and focused.editing and focused.enabled:
                    break
            else:
                raise InputVerificationError("Field focus unconfirmed; no text sent")
            if fill == "" and not focused.value:
                return
            clear = _clear_point(current, focused) if fill == "" else None
            if clear:
                await self.device._backend.gesture(clear)
            elif typing is None:
                await self.device._backend.replace_text(fill)
            else:
                if focused.value:
                    raise InputVerificationError("Use clear() before typing in a nonempty field")
                await keyboard.type_keys(self.device._backend.rsd, *typing)
            for _ in range(5):
                await asyncio.sleep(.15)
                after = self._match(await self.device._backend.read())
                if after and after.key == item.key and after.value == fill:
                    return
            raise InputVerificationError("Text sent but unverified; inspect before retrying")

    def type(self, text, *, delay=.08, layout="us", timeout=35):
        """Type into an empty field using individual hardware keyboard events."""
        if not .01 <= delay <= 5:
            raise ValueError("Delay must be between 0.01 and 5 seconds")
        sequence = keyboard.strokes(text, layout)
        self.device._call(self._click(text, typing=(sequence, delay)), timeout)

    def activate(self, *, caption, expect, timeout=40):
        """Experimental AX press. Require the exact inspector caption and a new UI marker.

        Inspecting may scroll the app. An unconfirmed action is never replayed.
        """
        if not self.name or not self.exact or self.index is not None:
            raise ValueError("Activation requires a unique exact name")
        if not isinstance(expect, Locator) or expect.device is not self.device:
            raise ValueError("Expected a locator on the same device")
        if not normalize(caption).startswith(self.name + ",") and normalize(caption) != self.name:
            raise ValueError("Caption must match the target name")
        return self.device._call(self._activate(normalize(caption), expect), timeout)

    async def _activate(self, caption, expect):
        from pymobiledevice3.services.accessibilityaudit import AccessibilityAudit

        backend = self.device._backend
        screen, item = await self._wait(stable=True)
        if item.role != "button" or expect._all(screen):
            raise InputVerificationError("Expected a button and an absent result marker")
        async with AccessibilityAudit(backend.rsd) as audit:
            async for focus in audit.iter_elements():
                if normalize(focus.caption or "") != caption:
                    continue
                identifier = focus.element.identifier
                if len(identifier) < 4 or int.from_bytes(identifier[:4], "little") != item.key[0]:
                    raise InputVerificationError("The focused app changed")
                current = await backend.read()
                target = self._match(current)
                if not target or target.key != item.key or not target.enabled or expect._all(current):
                    raise InputVerificationError("Target changed during inspection")
                await audit.perform_press(identifier)
                await asyncio.sleep(.3)
                break
            else:
                raise LookupError("Inspector did not find the specified caption")
        for _ in range(3):
            if result := expect._match(await backend.read()):
                return result
            await asyncio.sleep(.25)
        raise InputVerificationError("AX action unconfirmed; no touch was retried")

    def click(self, timeout=20):
        self.device._call(self._click(), timeout)

    def fill(self, text, timeout=35):
        if not isinstance(text, str):
            raise TypeError("Expected text")
        self.device._call(self._click(text), timeout)

    def double_click(self, timeout=20):
        self.device._call(self._click(count=2), timeout)

    def long_press(self, duration=.75, timeout=25):
        if duration is None:
            raise ValueError("Expected duration")
        self.device._call(self._click(hold=duration), timeout)

    def clear(self, timeout=35):
        self.fill("", timeout)

def _clear_point(screen, field):
    """Only use a unique clear button contained within this search field."""
    matches = clear_buttons(screen.elements, field)
    if screen.width >= screen.height or len(matches) != 1 or not matches[0].enabled:
        return None
    x, y, w, h = matches[0].frame
    return point((x + w / 2) / screen.width, (y + h / 2) / screen.height)
