"""Async device operations used by IDevice."""
from pymobiledevice3.remote.core_device.app_service import AppServiceService
from pymobiledevice3.services.dvt.instruments.dvt_provider import DvtProvider
from pymobiledevice3.services.dvt.instruments.screenshot import Screenshot

from . import keyboard, touch
from .accessibility import snapshot


class Device:
    def __init__(self, rsd, client):
        self.client = client
        self.rsd = rsd

    async def read(self):
        return await snapshot(self.rsd)

    async def list_apps(self):
        async with AppServiceService(self.rsd) as service:
            return await service.list_apps(include_hidden_apps=False, include_internal_apps=False)

    async def launch(self, bundle_id, *, restart=False):
        async with AppServiceService(self.rsd) as service:
            return await service.launch_application(bundle_id, kill_existing=restart)

    async def screenshot(self):
        async with DvtProvider(self.rsd) as dvt, Screenshot(dvt) as camera:
            return await camera.get_screenshot()

    async def gesture(self, start, end=None, duration=0.35):
        await touch.gesture(self.rsd, start, end, duration)

    async def replace_text(self, text):
        await keyboard.replace_text(self.rsd, text)
