from http import HTTPStatus

import httpx
from pydantic import BaseModel

from harvester_api.settings import settings

from .jellyfin import JellyfinModel

APP_NAME = "home-pi"
CLIENT = f'MediaBrowser Client="{APP_NAME}", Device="harvester-api", DeviceId="{APP_NAME}-setup", Version="0.1.0"'


class PublicInfo(JellyfinModel):
    startup_wizard_completed: bool


class SignIn(JellyfinModel):
    access_token: str


class ApiKey(JellyfinModel):
    app_name: str
    access_token: str


class ApiKeys(JellyfinModel):
    items: list[ApiKey]


class VirtualFolder(JellyfinModel):
    locations: list[str]


class NewLibrary(BaseModel):
    name: str
    collection_type: str
    path: str


def _token(token: str) -> dict[str, str]:
    return {"Authorization": f'{CLIENT}, Token="{token}"'}


class JellyfinSetupClient:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client

    async def wizard_completed(self) -> bool:
        resp = await self._request("GET", "/System/Info/Public")
        return PublicInfo.model_validate(resp.json()).startup_wizard_completed

    async def complete_wizard(self, user: str, password: str) -> None:
        await self._request(
            "POST",
            "/Startup/Configuration",
            json={
                "UICulture": "en-US",
                "MetadataCountryCode": settings.metadata_country,
                "PreferredMetadataLanguage": settings.metadata_language,
            },
        )
        await self._request("GET", "/Startup/User")
        await self._request("POST", "/Startup/User", json={"Name": user, "Password": password})
        await self._request(
            "POST",
            "/Startup/RemoteAccess",
            json={"EnableRemoteAccess": True, "EnableAutomaticPortMapping": False},
        )
        await self._request("POST", "/Startup/Complete")

    async def key_works(self, key: str) -> bool:
        resp = await self._client.get(f"{settings.jellyfin_url}/System/Info", headers=_token(key), timeout=30.0)
        if resp.status_code == HTTPStatus.UNAUTHORIZED:
            return False
        resp.raise_for_status()
        return True

    async def sign_in(self, user: str, password: str) -> str:
        resp = await self._client.post(
            f"{settings.jellyfin_url}/Users/AuthenticateByName",
            json={"Username": user, "Pw": password},
            headers={"Authorization": CLIENT},
            timeout=30.0,
        )
        if resp.status_code == HTTPStatus.UNAUTHORIZED:
            raise RuntimeError("jellyfin refused JELLYFIN_ADMIN_USER and JELLYFIN_ADMIN_PASSWORD")
        resp.raise_for_status()
        return SignIn.model_validate(resp.json()).access_token

    async def find_or_create_api_key(self, token: str) -> str:
        if existing := await self._find_key(token):
            return existing
        await self._request("POST", "/Auth/Keys", token=token, params={"app": APP_NAME})
        if created := await self._find_key(token):
            return created
        raise RuntimeError(f"jellyfin did not list the {APP_NAME} API key it created")

    async def library_paths(self, token: str) -> set[str]:
        resp = await self._request("GET", "/Library/VirtualFolders", token=token)
        folders = [VirtualFolder.model_validate(row) for row in resp.json()]
        return {path for folder in folders for path in folder.locations}

    async def add_library(self, token: str, library: NewLibrary) -> None:
        await self._request(
            "POST",
            "/Library/VirtualFolders",
            token=token,
            params={
                "name": library.name,
                "collectionType": library.collection_type,
                "paths": library.path,
                "refreshLibrary": "true",
            },
            json={"LibraryOptions": {}},
        )

    async def _find_key(self, token: str) -> str | None:
        resp = await self._request("GET", "/Auth/Keys", token=token)
        found = [key for key in ApiKeys.model_validate(resp.json()).items if key.app_name == APP_NAME]
        return found[0].access_token if found else None

    async def _request(
        self,
        method: str,
        path: str,
        *,
        token: str | None = None,
        params: dict[str, str] | None = None,
        json: dict[str, object] | None = None,
    ) -> httpx.Response:
        resp = await self._client.request(
            method,
            f"{settings.jellyfin_url}{path}",
            headers=_token(token) if token else {},
            params=params,
            json=json,
            timeout=30.0,
        )
        resp.raise_for_status()
        return resp
