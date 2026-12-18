"""App processes, including suspended apps with a live PID."""
import asyncio
from posixpath import dirname
from urllib.parse import unquote, urlsplit

from pymobiledevice3.remote.core_device.app_service import AppServiceService
from pymobiledevice3.services.dvt.instruments.dvt_provider import DvtProvider
from pymobiledevice3.services.dvt.instruments.process_control import ProcessControl


def canonical(path):
    return path.removeprefix('/private') if path.startswith('/private/var/') else path


def match_processes(apps, processes):
    paths = {canonical(a['path'].rstrip('/')): a['bundleIdentifier'] for a in apps
             if a.get('path') and a.get('bundleIdentifier') and not a.get('isInternal') and not a.get('isHidden')}
    result = {}
    for p in processes:
        url = (p.get('executableURL') or {}).get('relative', '')
        bundle = paths.get(canonical(dirname(unquote(urlsplit(url).path))))
        pid = p.get('processIdentifier')
        if bundle and isinstance(pid, int) and pid > 1:
            result[bundle] = pid
    return result


async def running_apps(rsd, apps=None):
    async with AppServiceService(rsd) as service:
        if apps is None:
            apps = await service.list_apps(include_hidden_apps=False, include_internal_apps=False)
        return match_processes(apps, await service.list_processes())


async def terminate(rsd, bundle):
    pid = (await running_apps(rsd)).get(bundle)
    if not pid:
        return False
    async with DvtProvider(rsd) as dvt, ProcessControl(dvt) as control:
        lookup = control.process_identifier_for_bundle_identifier
        if await lookup(bundle) != pid:
            raise RuntimeError("App process changed")
        await control.kill(pid)
        for _ in range(15):
            await asyncio.sleep(.15)
            if await lookup(bundle) != pid:
                return True
        raise RuntimeError("Termination not confirmed")
