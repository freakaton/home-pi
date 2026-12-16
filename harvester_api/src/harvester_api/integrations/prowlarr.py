from typing import Any

import httpx

from harvester_api import keys
from harvester_api.domain.torrents import Indexer, IndexerStatus, SearchResult
from harvester_api.settings import settings


def _site_url(row: dict[str, Any]) -> str | None:
    configured = next(
        (field.get("value") for field in row.get("fields", []) if field.get("name") == "baseUrl"),
        None,
    )
    return configured or next(iter(row.get("indexerUrls") or []), None)


class ProwlarrClient:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client

    @property
    def _headers(self) -> dict[str, str]:
        return {"X-Api-Key": keys.read_key(keys.PROWLARR)}

    async def ping(self) -> None:
        resp = await self._client.get(f"{settings.prowlarr_url}/ping")
        resp.raise_for_status()

    async def list_indexers(self) -> list[Indexer]:
        resp = await self._client.get(
            f"{settings.prowlarr_url}/api/v1/indexer",
            headers=self._headers,
        )
        resp.raise_for_status()
        return [
            Indexer(
                id=row["id"],
                name=row["name"],
                enabled=row.get("enable", False),
                url=_site_url(row),
            )
            for row in resp.json()
        ]

    async def list_indexer_statuses(self) -> list[IndexerStatus]:
        resp = await self._client.get(
            f"{settings.prowlarr_url}/api/v1/indexerstatus",
            headers=self._headers,
        )
        resp.raise_for_status()
        return [IndexerStatus.model_validate(row) for row in resp.json()]

    async def search(self, indexer_id: int, query: str) -> list[SearchResult]:
        resp = await self._client.get(
            f"{settings.prowlarr_url}/api/v1/search",
            headers=self._headers,
            params={"query": query, "indexerIds": indexer_id, "type": "search"},
            timeout=60.0,
        )
        resp.raise_for_status()
        return [SearchResult.model_validate(row) for row in resp.json()]
