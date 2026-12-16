import asyncio
from collections.abc import Awaitable, Callable, Mapping
from datetime import UTC, datetime, timedelta

import httpx

from harvester_api.features.library import store

from .models import Service, ServiceStatus

Probe = Callable[[], Awaitable[None]]
PROBE_SECONDS = 5
HEARTBEAT_STALE = timedelta(minutes=1)


async def answers(probe: Probe) -> bool:
    try:
        async with asyncio.timeout(PROBE_SECONDS):
            await probe()
    except (httpx.HTTPError, RuntimeError, TimeoutError):
        return False
    return True


def doctor_alive(now: datetime) -> bool:
    beat = store.last_heartbeat()
    return beat is not None and now - beat < HEARTBEAT_STALE


async def check_services(probes: Mapping[Service, Probe]) -> list[ServiceStatus]:
    ups = await asyncio.gather(*(answers(probe) for probe in probes.values()))
    statuses = [ServiceStatus(service, up) for service, up in zip(probes, ups, strict=True)]
    return [*statuses, ServiceStatus("media-doctor", doctor_alive(datetime.now(UTC)))]
