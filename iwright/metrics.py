"""Short, on-demand measurements scoped to one connected phone."""
import asyncio
import logging
from time import monotonic

from pymobiledevice3.services.diagnostics import BatteryInfo, DiagnosticsService
from pymobiledevice3.services.dvt.instruments.dvt_provider import DvtProvider
from pymobiledevice3.services.dvt.instruments.graphics import Graphics
from pymobiledevice3.services.dvt.instruments.sysmontap import Sysmontap

log = logging.getLogger(__name__)


def battery_fields(raw):
    info = BatteryInfo.from_ioregistry(raw)
    adapter = raw.get("AdapterDetails") or {}
    if info.external_connected is False or not isinstance(adapter, dict):
        adapter = {}
    design, capacity = info.design_capacity, info.full_charge_capacity
    ratio = round(100 * capacity / design, 1) if design and design > 0 and capacity and capacity > 0 else None
    return dict(level=info.level, charging=info.is_charging, full=info.fully_charged,
                external=info.external_connected, temperature=info.temperature,
                voltageMv=info.voltage, cycles=info.cycle_count,
                designMah=design, capacityMah=capacity, capacityPercent=ratio,
                wireless=adapter.get("IsWireless"), adapterMv=adapter.get("AdapterVoltage"),
                adapterMa=adapter.get("Current"), adapterWatts=adapter.get("Watts"))


async def battery(client):
    # The first diagnostics connection can be closed just after pairing.
    try:
        async with asyncio.timeout(2):
            for attempt in range(2):
                try:
                    async with DiagnosticsService(client) as diagnostics:
                        raw = await diagnostics.get_battery()
                        if raw:
                            return battery_fields(raw)
                except Exception:
                    if attempt:
                        raise
                if not attempt:
                    await asyncio.sleep(.1)
    except Exception as exc:
        log.warning("Battery unavailable (%s)", type(exc).__name__)
    return {}


async def cpu(rsd):
    try:
        async with asyncio.timeout(4), DvtProvider(rsd) as dvt:
            # iOS needs both attribute lists populated. Don't request process names.
            async with Sysmontap(dvt, ["pid"], ["physMemSize"], interval_ms=500) as tap:
                baseline = False
                async for row in tap:
                    if not isinstance(row, dict) or "SystemCPUUsage" not in row:
                        continue
                    if not baseline:
                        baseline = True
                        continue
                    total = row["SystemCPUUsage"].get("CPU_TotalLoad")
                    cores = row.get("CPUCount")
                    if cores and total is not None and 0 <= total <= cores * 100:
                        return round(total / cores, 1)
    except Exception as exc:
        log.warning("CPU unavailable (%s)", type(exc).__name__)
    return None


async def graphics(rsd):
    try:
        async with asyncio.timeout(4), DvtProvider(rsd) as dvt, Graphics(dvt) as stream:
            baseline = False
            async for row in stream:
                if not isinstance(row, dict) or "Device Utilization %" not in row:
                    continue
                if not baseline:
                    baseline = True
                    continue
                gpu = row["Device Utilization %"]
                fps = row.get("CoreAnimationFramesPerSecond")
                return dict(gpu=gpu if 0 <= gpu <= 100 else None,
                            fps=fps if fps is not None and fps >= 0 else None)
    except Exception as exc:
        log.warning("GPU unavailable (%s)", type(exc).__name__)
    return {}


async def performance(rsd, detailed):
    if not detailed:
        return {"cpu": await cpu(rsd)}
    usage, extra = await asyncio.gather(cpu(rsd), graphics(rsd))
    return {"cpu": usage, **extra}


class Metrics:
    def __init__(self, client, rsd):
        self.client, self.rsd = client, rsd
        self.task = None
        self.detailed = False
        self.started = 0

    async def start(self, detailed=False):
        # Called under the device lock. Reuse concurrent reads from other tabs.
        expired = monotonic() - self.started >= (5 if detailed else 14)
        upgrade = detailed and not self.detailed
        if self.task is None or (self.task.done() and (expired or upgrade)):
            self.started = monotonic()
            self.detailed = detailed
            self.power = await battery(self.client)
            self.task = asyncio.create_task(performance(self.rsd, detailed))
        return self.power, self.task

    async def close(self):
        if self.task:
            await asyncio.gather(self.task, return_exceptions=True)
