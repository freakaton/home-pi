import asyncio
import logging
import math
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime

from harvester_api.domain.torrents import Indexer, SearchResult
from harvester_api.integrations.prowlarr import ProwlarrClient

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class IndexerFinished:
    indexer: str


@dataclass(frozen=True)
class TrackerOutage:
    since: datetime | None
    retry_minutes: int


@dataclass(frozen=True)
class Tracker:
    indexer: Indexer
    outage: TrackerOutage | None


async def search_all_indexers(prowlarr: ProwlarrClient, query: str) -> AsyncIterator[SearchResult]:
    indexers = [i for i in await prowlarr.list_indexers() if i.enabled]
    queue: asyncio.Queue[SearchResult | IndexerFinished] = asyncio.Queue()

    async def producer(indexer_id: int, indexer: str) -> None:
        try:
            for hit in await prowlarr.search(indexer_id, query):
                await queue.put(hit)
        except Exception as exc:  # noqa: BLE001 - one broken indexer must not fail the whole search
            logger.warning("indexer %s unavailable: %s", indexer, exc)
        finally:
            await queue.put(IndexerFinished(indexer=indexer))

    tasks = [asyncio.create_task(producer(i.id, i.name)) for i in indexers]
    finished = 0
    try:
        while finished < len(indexers):
            event = await queue.get()
            if isinstance(event, IndexerFinished):
                finished += 1
                continue
            yield event
    finally:
        for task in tasks:
            task.cancel()


async def tracker_health(prowlarr: ProwlarrClient) -> list[Tracker]:
    indexers, statuses = await asyncio.gather(prowlarr.list_indexers(), prowlarr.list_indexer_statuses())
    now = datetime.now(UTC)
    outages = {
        status.indexer_id: TrackerOutage(
            since=status.initial_failure,
            retry_minutes=math.ceil((status.disabled_till - now).total_seconds() / 60),
        )
        for status in statuses
        if status.disabled_till and status.disabled_till > now
    }
    enabled = sorted((i for i in indexers if i.enabled), key=lambda i: i.name.lower())
    return [Tracker(indexer=i, outage=outages.get(i.id)) for i in enabled]
