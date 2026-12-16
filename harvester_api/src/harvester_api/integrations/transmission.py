from dataclasses import asdict, dataclass
from http import HTTPStatus

import httpx
from pydantic import BaseModel, Field

from harvester_api.settings import settings

SESSION_HEADER = "X-Transmission-Session-Id"


@dataclass
class RpcRequest:
    method: str
    arguments: dict[str, str | bool]


class SessionSettings(BaseModel):
    done_script: str = Field(serialization_alias="script-torrent-done-filename")
    done_script_enabled: bool = Field(default=True, serialization_alias="script-torrent-done-enabled")
    incomplete_dir_enabled: bool = Field(default=False, serialization_alias="incomplete-dir-enabled")


class TransmissionClient:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client
        self._session_id: str | None = None

    async def ping(self) -> None:
        await self._call(RpcRequest(method="session-get", arguments={}))

    async def add_torrent(self, url: str, download_dir: str) -> None:
        await self._call(RpcRequest(method="torrent-add", arguments={"filename": url, "download-dir": download_dir}))

    async def set_session(self, session: SessionSettings) -> None:
        await self._call(RpcRequest(method="session-set", arguments=session.model_dump(by_alias=True)))

    async def _call(self, request: RpcRequest) -> None:
        resp = await self._rpc(request)
        body = resp.json()
        if body.get("result") != "success":
            raise RuntimeError(f"transmission rejected {request.method}: {body}")

    async def _rpc(self, request: RpcRequest) -> httpx.Response:
        for _ in range(2):
            headers = {SESSION_HEADER: self._session_id} if self._session_id else {}
            resp = await self._client.post(
                settings.transmission_url,
                json=asdict(request),
                headers=headers,
                timeout=30.0,
            )
            if resp.status_code == HTTPStatus.CONFLICT:
                self._session_id = resp.headers.get(SESSION_HEADER)
                if not self._session_id:
                    raise RuntimeError("transmission 409 without session id header")
                continue
            resp.raise_for_status()
            return resp
        raise RuntimeError("transmission session handshake failed")
