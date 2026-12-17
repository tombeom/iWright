"""Text entry via virtual keyboard and clipboard."""
import asyncio

from pymobiledevice3.remote.core_device.hid_service import KEY_LEFT_GUI, touch_session
from pymobiledevice3.remote.core_device.pasteboard_service import PasteboardService


async def replace_text(rsd, text):
    if not text:
        await type_keys(rsd, [[KEY_LEFT_GUI, 0x04], [0x2A]], .1)
        return
    async with touch_session(rsd) as hid, PasteboardService(rsd) as clipboard:
        keyboard = await hid.create_keyboard_service()

        async def key(*codes):
            try:
                await hid.send_keyboard(keyboard, codes)
                await asyncio.sleep(0.06)
            finally:
                await hid.send_keyboard(keyboard)
            await asyncio.sleep(0.1)

        old = (await clipboard.get())["pasteboard"]["items"]
        try:
            await clipboard.set_text(text)
            await key(KEY_LEFT_GUI, 0x04)  # Command-A
            await key(KEY_LEFT_GUI, 0x19)  # Command-V
            await asyncio.sleep(0.5)
        finally:
            if await clipboard.get_text() == text:
                await clipboard.set(old)


async def press(rsd, shortcut):
    """US HID key names, e.g. Enter or Command+A."""
    from pymobiledevice3.remote.core_device import hid_service as hid

    keys = {name: getattr(hid, "KEY_" + name.upper()) for name in (
        "enter", "esc", "space", "backspace", "tab", "up", "down", "left", "right",
        *"abcdefghijklmnopqrstuvwxyz0123456789",
    )}
    keys.update({"return": hid.KEY_ENTER, "escape": hid.KEY_ESC})
    mods = {"cmd": hid.KEY_LEFT_GUI, "command": hid.KEY_LEFT_GUI,
            "ctrl": hid.KEY_LEFT_CTRL, "shift": hid.KEY_LEFT_SHIFT, "alt": hid.KEY_LEFT_ALT}
    *prefix, key = [token.strip().lower() for token in shortcut.split("+")]
    if key not in keys or any(x not in mods for x in prefix):
        raise ValueError("Unsupported key or modifier")
    codes = [mods[x] for x in prefix] + [keys[key]]
    if len(codes) != len(set(codes)):
        raise ValueError("Duplicate modifier")
    async with touch_session(rsd) as service:
        keyboard = await service.create_keyboard_service()
        try:
            await service.send_keyboard(keyboard, codes)
            await asyncio.sleep(.06)
        finally:
            await service.send_keyboard(keyboard)


def _dubeolsik(text):
    """Map precomposed Hangul syllables to Korean two-set key positions."""
    initials = "r R s e E f a q Q t T d w W c z x v g".split()
    vowels = "k o i O j p u P h hk ho hl y n nj np nl b m ml l".split()
    finals = [""] + "r R rt s sw sg e f fr fa fq ft fx fv fg a q qt t T d w c z x v g".split()
    for char in text:
        offset = ord(char) - 0xAC00
        if 0 <= offset < 11172:
            head, tail = divmod(offset, 28)
            first, middle = divmod(head, 21)
            yield initials[first] + vowels[middle] + finals[tail]
        elif char in " 0123456789":
            yield char
        else:
            raise ValueError("Korean layout supports Hangul syllables, spaces and digits")


def strokes(text, layout="us"):
    from pymobiledevice3.remote.core_device.hid_service import ASCII_TO_HID, KEY_LEFT_SHIFT

    if layout not in ("us", "ko"):
        raise ValueError("Expected layout us or ko")
    if layout == "ko" and isinstance(text, str):
        text = "".join(_dubeolsik(text))
    if not isinstance(text, str) or not text or not text.isascii() or not text.isprintable():
        raise ValueError("Use printable US ASCII for typing or fill() for Unicode")
    result = []
    for char in text:
        code, shift = ASCII_TO_HID[char]
        result.append([KEY_LEFT_SHIFT, code] if shift else [code])
    return result


async def type_keys(rsd, sequence, delay):
    async with touch_session(rsd) as hid:
        keyboard = await hid.create_keyboard_service()
        for codes in sequence:
            try:
                await hid.send_keyboard(keyboard, codes)
                await asyncio.sleep(.045)
            finally:
                await hid.send_keyboard(keyboard)
            await asyncio.sleep(delay)
