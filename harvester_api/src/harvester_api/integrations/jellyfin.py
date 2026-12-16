import httpx
from pydantic import BaseModel, ConfigDict, TypeAdapter
from pydantic.alias_generators import to_pascal

from harvester_api import keys
from harvester_api.settings import settings

SCAN_TASK_KEY = "RefreshLibrary"


class JellyfinModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_pascal, validate_by_name=True, extra="allow")


class MetadataOptions(JellyfinModel):
    preferred_metadata_language: str | None = None
    metadata_country_code: str | None = None

    @property
    def up_to_date(self) -> bool:
        return (self.preferred_metadata_language, self.metadata_country_code) == (
            settings.metadata_language,
            settings.metadata_country,
        )

    def updated(self) -> "MetadataOptions":
        return self.model_copy(
            update={
                "preferred_metadata_language": settings.metadata_language,
                "metadata_country_code": settings.metadata_country,
            }
        )


class Library(JellyfinModel):
    item_id: str
    library_options: MetadataOptions


class LibraryOptionsUpdate(JellyfinModel):
    id: str
    library_options: MetadataOptions


LIBRARIES = TypeAdapter(list[Library])


class JellyfinClient:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client

    @property
    def configured(self) -> bool:
        return bool(keys.read_key(keys.JELLYFIN))

    @property
    def _headers(self) -> dict[str, str]:
        return {"Authorization": f'MediaBrowser Token="{keys.read_key(keys.JELLYFIN)}"'}

    async def ping(self) -> None:
        resp = await self._client.get(f"{settings.jellyfin_url}/health")
        resp.raise_for_status()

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
        return any(task.get("Key") == SCAN_TASK_KEY and task.get("State") != "Idle" for task in resp.json())

    async def apply_metadata_language(self) -> None:
        server = MetadataOptions.model_validate(await self._get("/System/Configuration"))
        if not server.up_to_date:
            await self._post("/System/Configuration", server.updated())
        for library in LIBRARIES.validate_python(await self._get("/Library/VirtualFolders")):
            if not library.library_options.up_to_date:
                update = LibraryOptionsUpdate(id=library.item_id, library_options=library.library_options.updated())
                await self._post("/Library/VirtualFolders/LibraryOptions", update)

    async def _get(self, path: str) -> object:
        resp = await self._client.get(f"{settings.jellyfin_url}{path}", headers=self._headers, timeout=30.0)
        resp.raise_for_status()
        return resp.json()

    async def _post(self, path: str, body: BaseModel) -> None:
        resp = await self._client.post(
            f"{settings.jellyfin_url}{path}",
            headers=self._headers,
            json=body.model_dump(mode="json", by_alias=True),
            timeout=30.0,
        )
        resp.raise_for_status()
