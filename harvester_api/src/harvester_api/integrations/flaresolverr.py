import httpx

from harvester_api.settings import settings


class FlareSolverrClient:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client

    async def ping(self) -> None:
        resp = await self._client.get(f"{settings.flaresolverr_url}/health")
        resp.raise_for_status()
