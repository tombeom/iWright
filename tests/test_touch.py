import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from iwright import touch, Locator, InputVerificationError
from iwright.accessibility import Element, Screen


class TouchTests(unittest.IsolatedAsyncioTestCase):
    async def test_transport(self):
        for version, direct in [('27.3', True), ('27.3.1', True), ('26.2', False)]:
            with patch.object(touch, 'UniversalHIDServiceService') as raw, \
                    patch.object(touch, 'mirrored_session') as media, \
                    patch.object(touch.asyncio, 'sleep', AsyncMock()):
                await touch.gesture(SimpleNamespace(product_version=version), (10, 11))
                self.assertEqual(raw.called, direct)
                self.assertEqual(media.called, not direct)
                service = (raw if direct else media).return_value.__aenter__.return_value
                service.multi_tap.assert_awaited_once()

    async def test_no_retry(self):
        with patch.object(touch, 'UniversalHIDServiceService') as raw, \
                patch.object(touch, 'mirrored_session') as media:
            service = raw.return_value.__aenter__.return_value
            service.multi_tap.side_effect = TimeoutError
            with self.assertRaises(TimeoutError):
                await touch.gesture(SimpleNamespace(product_version='27.3'), (1, 2))
            media.assert_not_called()

    async def test_activation(self):
        button = Element('Open', 'button', '', (0, 0, 30, 30), True, False, (10, 2))
        result = Element('New', 'text', '', (0, 0, 30, 30), True, False, (10, 3))
        before, after = Screen(100, 200, (button,)), Screen(100, 200, (result,))
        for success in [True, False]:
            device = SimpleNamespace(_backend=AsyncMock())
            device._backend.read.side_effect = [before]*3 + [after if success else before]*3
            with patch('pymobiledevice3.services.accessibilityaudit.AccessibilityAudit') as cls:
                ax = cls.return_value.__aenter__.return_value
                async def focus():
                    yield SimpleNamespace(caption='Open, Button', element=SimpleNamespace(identifier=b'\x0a\0\0\0'))
                ax.iter_elements = focus
                action = Locator(device, 'Open')._activate('Open, Button', Locator(device, 'New'))
                if success:
                    self.assertEqual(await action, result)
                else:
                    with self.assertRaises(InputVerificationError):
                        await action
                ax.perform_press.assert_awaited_once()
                device._backend.gesture.assert_not_awaited()
