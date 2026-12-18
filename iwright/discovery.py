"""Bonjour advertisements are hints only. Authenticate before connecting."""
from ipaddress import IPv4Address
from pymobiledevice3.bonjour import browse_mobdev2


async def discover(timeout=3):
    devices = {}
    for item in await browse_mobdev2(timeout=timeout):
        for address in item.addresses:
            try:
                ip = IPv4Address(address.ip)
            except ValueError:
                continue
            if ip.is_private and not (ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_unspecified):
                devices[str(ip)] = dict(host=str(ip), mac=item.instance.partition('@')[0].lower(),
                    identifier=item.properties.get("identifier"),
                    tags=[v for k,v in item.properties.items() if k.startswith("authTag")])
    return list(devices.values())
