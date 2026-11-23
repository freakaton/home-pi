from collections.abc import Iterator
from http import HTTPStatus

import httpx
import pytest
from fastapi.testclient import TestClient

from harvester_api import keys

from .conftest import Upstream

API_KEY = "test-jellyfin"


def jellyfin_down(_: httpx.Request) -> httpx.Response:
    return httpx.Response(HTTPStatus.SERVICE_UNAVAILABLE)


@pytest.fixture
def jellyfin_key() -> Iterator[None]:
    keys.write_key(keys.JELLYFIN, API_KEY)
    yield
    keys.write_key(keys.JELLYFIN, "")


def test_rescan_without_a_jellyfin_key_is_refused(client: TestClient) -> None:
    response = client.post("/library/rescan")
    assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE


def test_no_scan_is_running_without_a_jellyfin_key(client: TestClient) -> None:
    assert client.get("/library/scan-status").json() == {"running": False}


@pytest.mark.usefixtures("jellyfin_key")
def test_rescan_sets_the_metadata_language_then_refreshes_the_library(client: TestClient, upstream: Upstream) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.method == "GET":
            return httpx.Response(HTTPStatus.OK, json=[] if "VirtualFolders" in request.url.path else {})
        return httpx.Response(HTTPStatus.NO_CONTENT)

    upstream("jellyfin", handler)
    assert client.post("/library/rescan").json() == {"ok": True}
    assert [request.url.path.removeprefix("/jellyfin") for request in seen] == [
        "/System/Configuration",
        "/System/Configuration",
        "/Library/VirtualFolders",
        "/Library/Refresh",
    ]
    assert API_KEY in seen[-1].headers["Authorization"]


@pytest.mark.usefixtures("jellyfin_key")
def test_scan_status_follows_the_jellyfin_library_refresh(client: TestClient, upstream: Upstream) -> None:
    tasks = [{"Key": "RefreshLibrary", "State": "Running"}]
    upstream("jellyfin", lambda _: httpx.Response(HTTPStatus.OK, json=tasks))
    assert client.get("/library/scan-status").json() == {"running": True}


@pytest.mark.usefixtures("jellyfin_key")
@pytest.mark.parametrize(("method", "path"), [("POST", "/library/rescan"), ("GET", "/library/scan-status")])
def test_jellyfin_failing_is_a_bad_gateway(client: TestClient, upstream: Upstream, method: str, path: str) -> None:
    upstream("jellyfin", jellyfin_down)
    response = client.request(method, path)
    assert response.status_code == HTTPStatus.BAD_GATEWAY
    assert response.json()["detail"].startswith("jellyfin:")
