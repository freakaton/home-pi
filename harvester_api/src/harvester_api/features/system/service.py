import asyncio
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

import httpx

from harvester_api.features.library import store

from .models import Probe, Service, ServiceStatus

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


async def doctor_heartbeat() -> None:
    if not doctor_alive(datetime.now(UTC)):
        raise RuntimeError("the media doctor's heartbeat is missing or stale")


def url_probe(http: httpx.AsyncClient, url: str) -> Probe:
    async def probe() -> None:
        (await http.get(url)).raise_for_status()

    return probe


async def check_services(services: Sequence[Service], http: httpx.AsyncClient) -> list[ServiceStatus]:
    probes = [url_probe(http, s.check) if isinstance(s.check, str) else s.check for s in services]
    ups = await asyncio.gather(*(answers(probe) for probe in probes))
    return [ServiceStatus(service, up) for service, up in zip(services, ups, strict=True)]
