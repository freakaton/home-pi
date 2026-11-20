import json
from http import HTTPStatus

import httpx
import pytest
from fastapi.testclient import TestClient

from harvester_api.domain.torrents import Indexer, SearchResult
from harvester_api.features.search.service import search_all_indexers
from harvester_api.settings import settings

from .conftest import Upstream

MAGNET = "magnet:?xt=urn:btih:nosferatu"
ALPHA = Indexer(id=1, name="Alpha Index", enabled=True)
BRAVO = Indexer(id=2, name="Bravo Tracker", enabled=True)
CHARLIE = Indexer(id=3, name="Charlie Bay", enabled=False)
INDEXERS = [ALPHA, BRAVO, CHARLIE]
REFUSED = "invalid or corrupt torrent"
INDEXER_ROWS = [{"id": i.id, "name": i.name, "enable": i.enabled} for i in INDEXERS]
TORRENT_FILE = "https://dl.example/t.torrent"
REDIRECT = "https://dl.example/redirect"


def hit(guid: str = "g1", *, magnet: str | None = None, download: str | None = None) -> SearchResult:
    return SearchResult.model_validate(
        {"guid": guid, "title": "Nosferatu", "indexer": "Alpha Index", "magnetUrl": magnet, "downloadUrl": download}
    )


class FakeProwlarr:
    def __init__(self) -> None:
        self.searched: list[tuple[int, str]] = []

    async def list_indexers(self) -> list[Indexer]:
        return INDEXERS

    async def search(self, indexer_id: int, query: str) -> list[SearchResult]:
        self.searched.append((indexer_id, query))
        if indexer_id == BRAVO.id:
            raise httpx.ReadTimeout("tracker is slow")
        return [hit(magnet=MAGNET)]


def prowlarr_api(request: httpx.Request) -> httpx.Response:
    if request.url.path.endswith("/indexer"):
        return httpx.Response(HTTPStatus.OK, json=INDEXER_ROWS)
    if request.url.params["indexerIds"] == str(ALPHA.id):
        rows = [
            {"guid": "g1", "title": "Nosferatu 1922 1080p", "indexer": "Alpha Index", "magnetUrl": MAGNET},
            {"guid": "g2", "title": "Nosferatu Nothing To Grab", "indexer": "Alpha Index"},
        ]
        return httpx.Response(HTTPStatus.OK, json=rows)
    return httpx.Response(HTTPStatus.SERVICE_UNAVAILABLE)


class FakeTransmission:
    def __init__(self, *, accept: bool = True) -> None:
        self.accept = accept
        self.download_dirs: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.download_dirs.append(json.loads(request.content)["arguments"]["download-dir"])
        return httpx.Response(HTTPStatus.OK, json={"result": "success" if self.accept else REFUSED})


async def test_one_broken_tracker_does_not_stop_the_search() -> None:
    prowlarr = FakeProwlarr()
    hits = [result async for result in search_all_indexers(prowlarr, "nosferatu")]  # type: ignore[arg-type]
    assert [result.indexer for result in hits] == ["Alpha Index"]
    assert sorted(prowlarr.searched) == [(ALPHA.id, "nosferatu"), (BRAVO.id, "nosferatu")]


def test_stream_sends_each_grabbable_result_then_done(client: TestClient, upstream: Upstream) -> None:
    upstream("prowlarr", prowlarr_api)
    body = client.get("/stream", params={"q": "nosferatu", "media_type": "movie"}).text
    events = body.split("\n\n")
    assert events[0].startswith("event: result\ndata: <li")
    assert "Nosferatu 1922 1080p" in events[0]
    assert "Nothing To Grab" not in body
    assert events[-2] == "event: done\ndata: ok"


def test_results_fragment_streams_the_query(client: TestClient) -> None:
    html = client.get("/search/results", params={"q": "nosferatu", "media_type": "tv"}).text
    assert 'sse-connect="/stream?q=nosferatu&media_type=tv"' in html


@pytest.mark.parametrize(("media_type", "folder"), [("movie", settings.movies_dir), ("tv", settings.tv_dir)])
def test_grab_sends_the_torrent_to_the_folder_for_its_kind(
    client: TestClient, upstream: Upstream, media_type: str, folder: str
) -> None:
    transmission = FakeTransmission()
    upstream("transmission", transmission)
    form = {"download_url": MAGNET, "media_type": media_type, "display_title": "Nosferatu"}
    response = client.post("/grab", data=form)
    assert response.status_code == HTTPStatus.OK
    assert transmission.download_dirs == [folder]
    assert folder in response.text


def test_grab_reports_transmission_refusing_the_torrent(client: TestClient, upstream: Upstream) -> None:
    upstream("transmission", FakeTransmission(accept=False))
    form = {"download_url": MAGNET, "media_type": "movie", "display_title": "Nosferatu"}
    response = client.post("/grab", data=form)
    assert response.status_code == HTTPStatus.BAD_GATEWAY
    assert REFUSED in response.json()["detail"]


@pytest.mark.parametrize(
    ("result", "grab_url"),
    [
        (hit(magnet=MAGNET, download=TORRENT_FILE), MAGNET),
        (hit(magnet=REDIRECT, download=TORRENT_FILE), TORRENT_FILE),
        (hit(MAGNET, download=TORRENT_FILE), MAGNET),
        (hit(magnet=REDIRECT), REDIRECT),
        (hit(), None),
    ],
)
def test_a_magnet_link_is_preferred_over_a_torrent_file(result: SearchResult, grab_url: str | None) -> None:
    assert result.grab_url == grab_url
