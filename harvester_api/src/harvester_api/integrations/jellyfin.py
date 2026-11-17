import httpx

from ..settings import settings

SCAN_TASK_KEY = "RefreshLibrary"


class JellyfinClient:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client
        self._headers = {"Authorization": f'MediaBrowser Token="{settings.jellyfin_api_key}"'}

    @property
    def configured(self) -> bool:
        return bool(settings.jellyfin_api_key)

    async def refresh_library(self) -> None:
        resp = await self._client.post(
            f"{settings.jellyfin_url}/Library/Refresh",
            headers=self._headers,
            timeout=30.0,
        )
        resp.raise_for_status()

    async def scan_running(self) -> bool:
        resp = await self._client.get(
            f"{settings.jellyfin_url}/ScheduledTasks",
            headers=self._headers,
            timeout=30.0,
        )
        resp.raise_for_status()
        return any(
            task.get("Key") == SCAN_TASK_KEY and task.get("State") != "Idle" for task in resp.json()
        )
