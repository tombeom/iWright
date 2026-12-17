import os
from . import sync_idevice

with sync_idevice(os.environ["IWRIGHT_HOST"], udid=os.environ["IWRIGHT_UDID"],
                 pairing_file=os.environ.get("IWRIGHT_PAIR_FILE", "/run/pair.plist")) as device:
    for item in device.read():
        print(item.role, item.label, item.frame)
