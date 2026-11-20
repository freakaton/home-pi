from dataclasses import asdict, dataclass
from http import HTTPStatus

import httpx

from harvester_api.settings import settings

SESSION_HEADER = "X-Transmission-Session-Id"


@dataclass
class RpcRequest:
    method: str
    arguments: dict[str, str]


class TransmissionClient:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client
        self._session_id: str | None = None

    async def add_torrent(self, url: str, download_dir: str) -> None:
        request = RpcRequest(method="torrent-add", arguments={"filename": url, "download-dir": download_dir})
        resp = await self._rpc(request)
        body = resp.json()
        if body.get("result") != "success":
            raise RuntimeError(f"transmission rejected torrent-add: {body}")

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
