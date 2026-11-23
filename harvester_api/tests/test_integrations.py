import json
from datetime import UTC, datetime
from http import HTTPStatus

import httpx
import pytest

from harvester_api import keys
from harvester_api.integrations.jellyfin import JellyfinClient
from harvester_api.integrations.prowlarr import ProwlarrClient
from harvester_api.integrations.transmission import SESSION_HEADER, TransmissionClient
from harvester_api.settings import settings

from .conftest import Handler

BLOCKED_ID = 4


def http_client(handler: Handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


class FakeTransmission:
    def __init__(self, session_id: str | None = "s1", *, result: str = "success") -> None:
        self.session_id = session_id
        self.result = result
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.session_id is None or request.headers.get(SESSION_HEADER) != self.session_id:
            headers = {SESSION_HEADER: self.session_id} if self.session_id else {}
            return httpx.Response(HTTPStatus.CONFLICT, headers=headers)
        return httpx.Response(HTTPStatus.OK, json={"result": self.result})


async def test_transmission_gets_a_session_id_then_adds_the_torrent() -> None:
    fake = FakeTransmission()
    async with http_client(fake) as http:
        await TransmissionClient(http).add_torrent("magnet:?xt=urn:btih:abc", "/movies")
    assert [r.headers.get(SESSION_HEADER) for r in fake.requests] == [None, "s1"]
    assert json.loads(fake.requests[1].content) == {
        "method": "torrent-add",
        "arguments": {"filename": "magnet:?xt=urn:btih:abc", "download-dir": "/movies"},
    }


async def test_transmission_reuses_its_session_for_the_next_torrent() -> None:
    fake = FakeTransmission()
    async with http_client(fake) as http:
        transmission = TransmissionClient(http)
        await transmission.add_torrent("magnet:?one", "/movies")
        await transmission.add_torrent("magnet:?two", "/movies")
    assert [r.headers.get(SESSION_HEADER) for r in fake.requests] == [None, "s1", "s1"]


async def test_transmission_that_never_names_a_session_is_an_error() -> None:
    async with http_client(FakeTransmission(session_id=None)) as http:
        with pytest.raises(RuntimeError, match="without session id"):
            await TransmissionClient(http).add_torrent("magnet:?x", "/movies")


async def test_transmission_that_keeps_refusing_the_session_is_an_error() -> None:
    def always_conflict(_: httpx.Request) -> httpx.Response:
        return httpx.Response(HTTPStatus.CONFLICT, headers={SESSION_HEADER: "new"})

    async with http_client(always_conflict) as http:
        with pytest.raises(RuntimeError, match="handshake failed"):
            await TransmissionClient(http).add_torrent("magnet:?x", "/movies")


async def test_transmission_refusing_the_torrent_is_an_error() -> None:
    async with http_client(FakeTransmission(result="duplicate torrent")) as http:
        with pytest.raises(RuntimeError, match="rejected torrent-add"):
            await TransmissionClient(http).add_torrent("magnet:?x", "/movies")


async def test_jellyfin_reports_a_scan_while_the_library_refresh_runs() -> None:
    tasks = [{"Key": "RefreshLibrary", "State": "Running"}]
    async with http_client(lambda _: httpx.Response(HTTPStatus.OK, json=tasks)) as http:
        assert await JellyfinClient(http).scan_running()


@pytest.mark.parametrize(
    "tasks",
    [
        [{"Key": "RefreshLibrary", "State": "Idle"}],
        [{"Key": "CleanCache", "State": "Running"}, {"Key": "RefreshLibrary", "State": "Idle"}],
    ],
)
async def test_jellyfin_reports_no_scan_while_the_library_refresh_is_idle(tasks: list[dict[str, str]]) -> None:
    async with http_client(lambda _: httpx.Response(HTTPStatus.OK, json=tasks)) as http:
        assert not await JellyfinClient(http).scan_running()


async def test_jellyfin_gets_the_metadata_language_only_where_it_differs(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "metadata_language", "ru")
    monkeypatch.setattr(settings, "metadata_country", "RU")
    server = {"PreferredMetadataLanguage": "en", "MetadataCountryCode": "US", "ServerName": "pi"}
    libraries = [
        {"ItemId": "movies", "Name": "Movies", "LibraryOptions": {"PreferredMetadataLanguage": "en", "Enabled": True}},
        {"ItemId": "shows", "LibraryOptions": {"PreferredMetadataLanguage": "ru", "MetadataCountryCode": "RU"}},
    ]
    posted: list[tuple[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            posted.append((request.url.path, json.loads(request.content)))
            return httpx.Response(HTTPStatus.NO_CONTENT)
        return httpx.Response(HTTPStatus.OK, json=server if request.url.path.endswith("/Configuration") else libraries)

    async with http_client(handler) as http:
        await JellyfinClient(http).apply_metadata_language()
    assert posted == [
        (
            "/jellyfin/System/Configuration",
            {"PreferredMetadataLanguage": "ru", "MetadataCountryCode": "RU", "ServerName": "pi"},
        ),
        (
            "/jellyfin/Library/VirtualFolders/LibraryOptions",
            {
                "Id": "movies",
                "LibraryOptions": {"PreferredMetadataLanguage": "ru", "MetadataCountryCode": "RU", "Enabled": True},
            },
        ),
    ]


async def test_prowlarr_reads_when_a_tracker_failed_and_until_when_it_is_blocked() -> None:
    rows = [{"indexerId": BLOCKED_ID, "disabledTill": "2026-10-01T12:00:00Z", "initialFailure": "2026-10-01T11:00:00Z"}]
    async with http_client(lambda _: httpx.Response(HTTPStatus.OK, json=rows)) as http:
        [status] = await ProwlarrClient(http).list_indexer_statuses()
    assert (status.indexer_id, status.disabled_till) == (BLOCKED_ID, datetime(2026, 10, 1, 12, tzinfo=UTC))


async def test_prowlarr_searches_one_indexer_for_the_query() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            HTTPStatus.OK,
            json=[{"guid": "g1", "title": "Nosferatu 1922", "indexer": "Alpha Index", "size": 700, "seeders": 3}],
        )

    async with http_client(handler) as http:
        [hit] = await ProwlarrClient(http).search(7, "nosferatu")
    assert seen[0].url.params["query"] == "nosferatu"
    assert seen[0].url.params["indexerIds"] == "7"
    assert (hit.title, hit.size_bytes, hit.seeders) == ("Nosferatu 1922", 700, 3)


async def test_prowlarr_sends_the_key_stored_after_the_client_was_made() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(HTTPStatus.OK, json=[])

    async with http_client(handler) as http:
        prowlarr = ProwlarrClient(http)
        keys.write_key(keys.PROWLARR, "generated-on-first-start")
        await prowlarr.list_indexers()
    assert seen[0].headers["X-Api-Key"] == "generated-on-first-start"
