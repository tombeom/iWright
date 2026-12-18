"""Persistent keyboard for a sequence of physical key events."""
import asyncio
from contextlib import asynccontextmanager
from .touch import touch_session

# KeyboardEvent.code -> USB HID keyboard page. The phone's layout handles IME.
CODES = {
    **{f"Key{chr(65+i)}": 4+i for i in range(26)},
    **{f"Digit{digit}": 30+i for i, digit in enumerate("1234567890")},
    **{f"Numpad{digit}": 89+i for i, digit in enumerate("1234567890")},
    "Enter": 40, "Escape": 41, "Backspace": 42, "Tab": 43, "Space": 44,
    "Minus": 45, "Equal": 46, "BracketLeft": 47, "BracketRight": 48,
    "Backslash": 49, "Semicolon": 51, "Quote": 52, "Backquote": 53,
    "Comma": 54, "Period": 55, "Slash": 56, "CapsLock": 57,
    "Home": 74, "PageUp": 75, "Delete": 76, "End": 77, "PageDown": 78,
    "ArrowRight": 79, "ArrowLeft": 80, "ArrowDown": 81, "ArrowUp": 82,
    "NumpadDivide": 84, "NumpadMultiply": 85, "NumpadSubtract": 86,
    "NumpadAdd": 87, "NumpadEnter": 88, "NumpadDecimal": 99,
}


@asynccontextmanager
async def keyboard_session(rsd):
    async with touch_session(rsd) as hid:
        keyboard = await hid.create_keyboard_service()

        async def press(code, modifiers=0):
            if code not in CODES or not 0 <= modifiers <= 15:
                raise ValueError("Unsupported key")
            combo = [0xE0+i for i in range(4) if modifiers & (1 << i)]
            try:
                await hid.send_keyboard(keyboard, [*combo, CODES[code]])
                await asyncio.sleep(.045)
            finally:
                await hid.send_keyboard(keyboard)
            await asyncio.sleep(.02)

        yield press
