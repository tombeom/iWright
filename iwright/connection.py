"""Authenticated Wi-Fi transport and userspace tunnel lifecycle."""
import asyncio
import plistlib
from contextlib import asynccontextmanager
from pathlib import Path

from pymobiledevice3.lockdown import create_using_tcp
from pymobiledevice3.remote.tunnel_service import CoreDeviceTunnelProxy
from pymobiledevice3.remote.userspace_tunnel import TunnelProvider, UserspaceRsdTunnel

from .exceptions import DeviceIdentityError


@asynccontextmanager
async def session(host, udid, pairing_file):
    from .device import Device

    record = plistlib.loads(Path(pairing_file).read_bytes())
    if not udid or not all(record.get(k) for k in ("HostID", "HostCertificate", "HostPrivateKey", "SystemBUID")):
        raise ValueError("Require UDID and a valid pairing record")
    # Retry only initial TCP setup. Never replay a user action.
    for attempt in range(3):
        try:
            connection = await create_using_tcp(host, identifier=udid, pair_record=record, autopair=False)
            break
        except (TimeoutError, ConnectionRefusedError):
            if attempt == 2:
                raise
            await asyncio.sleep(attempt + 1)
    async with connection as client:
        if not client.paired or (client.udid or "").casefold() != udid.casefold():
            raise DeviceIdentityError("Device identity or trust check failed")

        async def provider():
            return TunnelProvider(await CoreDeviceTunnelProxy.create(client))

        # TcpLockdownClient owns and answers the Wi-Fi heartbeat.
        async with UserspaceRsdTunnel(provider_factory=provider) as rsd:
            yield Device(rsd, client)
