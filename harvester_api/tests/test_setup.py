import json
import logging
from collections.abc import Iterator
from http import HTTPStatus

import httpx
import pytest

from harvester_api import keys
from harvester_api.features.setup.service import run_setup, set_up_jellyfin
from harvester_api.integrations.jellyfin_setup import APP_NAME, JellyfinSetupClient
from harvester_api.integrations.transmission import SESSION_HEADER, TransmissionClient
from harvester_api.settings import settings

from .conftest import Handler

PASSWORD = "change-me"
SESSION_TOKEN = "session-token"
FRESH_KEY = "fresh-key"
MOVIES = {"Name": "Movies", "Locations": ["/media/Movies"]}
SHOWS = {"Name": "TV Shows", "Locations": ["/media/TV_Shows"]}


class FakeJellyfin:
    def __init__(self, *, wizard_done: bool = False, api_keys: list[str] | None = None) -> None:
        self.wizard_done = wizard_done
        self.user: dict[str, str] = {"Name": "abc", "Password": ""}
        self.api_keys = api_keys or []
        self.folders: list[dict[str, str | list[str]]] = []
        self.list_created_keys = True
        self.requests: list[httpx.Request] = []

    def writes(self) -> list[str]:
        return [f"{r.method} {r.url.path}" for r in self.requests if r.method == "POST"]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        route = f"{request.method} {request.url.path.removeprefix('/jellyfin')}"
        if route == "GET /System/Info/Public":
            return httpx.Response(HTTPStatus.OK, json={"StartupWizardCompleted": self.wizard_done})
        if route.startswith(("GET /Startup", "POST /Startup")):
            return self._startup(route, request)
        if route == "POST /Users/AuthenticateByName":
            sent = json.loads(request.content)
            if (sent["Username"], sent["Pw"]) != (self.user["Name"], self.user["Password"]):
                return httpx.Response(HTTPStatus.UNAUTHORIZED)
            return httpx.Response(HTTPStatus.OK, json={"AccessToken": SESSION_TOKEN})
        if f'Token="{SESSION_TOKEN}"' not in request.headers["Authorization"] and not any(
            f'Token="{key}"' in request.headers["Authorization"] for key in self.api_keys
        ):
            return httpx.Response(HTTPStatus.UNAUTHORIZED)
        return self._admin(route, request)

    def _startup(self, route: str, request: httpx.Request) -> httpx.Response:
        if self.wizard_done:
            return httpx.Response(HTTPStatus.UNAUTHORIZED)
        if route == "GET /Startup/User":
            return httpx.Response(HTTPStatus.OK, json={"Name": self.user["Name"]})
        if route == "POST /Startup/User":
            self.user = json.loads(request.content)
        if route == "POST /Startup/Complete":
            self.wizard_done = True
        return httpx.Response(HTTPStatus.NO_CONTENT)

    def _admin(self, route: str, request: httpx.Request) -> httpx.Response:
        if route == "GET /System/Info":
            return httpx.Response(HTTPStatus.OK, json={})
        if route == "GET /Auth/Keys":
            items = [{"AppName": APP_NAME, "AccessToken": key} for key in self.api_keys]
            return httpx.Response(HTTPStatus.OK, json={"Items": items})
        if route == "POST /Auth/Keys":
            if self.list_created_keys:
                self.api_keys.append(FRESH_KEY)
            return httpx.Response(HTTPStatus.NO_CONTENT)
        if route == "GET /Library/VirtualFolders":
            return httpx.Response(HTTPStatus.OK, json=self.folders)
        params = request.url.params
        self.folders.append({"Name": params["name"], "Locations": [params["paths"]]})
        return httpx.Response(HTTPStatus.NO_CONTENT)


@pytest.fixture(autouse=True)
def no_stored_key() -> Iterator[None]:
    keys.write_key(keys.JELLYFIN, "")
    yield
    keys.write_key(keys.JELLYFIN, "")


def setup_client(handler: Handler) -> JellyfinSetupClient:
    return JellyfinSetupClient(httpx.AsyncClient(transport=httpx.MockTransport(handler)))


async def test_fresh_jellyfin_gets_its_admin_libraries_and_a_stored_key() -> None:
    jellyfin = FakeJellyfin()
    await set_up_jellyfin(setup_client(jellyfin))
    assert jellyfin.user == {"Name": settings.jellyfin_admin_user, "Password": PASSWORD}
    assert jellyfin.wizard_done
    assert keys.read_key(keys.JELLYFIN) == FRESH_KEY
    assert [(f["Name"], f["Locations"]) for f in jellyfin.folders] == [
        ("Movies", ["/media/Movies"]),
        ("TV Shows", ["/media/TV_Shows"]),
    ]


async def test_a_second_start_changes_nothing() -> None:
    jellyfin = FakeJellyfin()
    await set_up_jellyfin(setup_client(jellyfin))
    jellyfin.requests.clear()
    await set_up_jellyfin(setup_client(jellyfin))
    assert jellyfin.writes() == []
    assert jellyfin.api_keys == [FRESH_KEY]


async def test_only_a_missing_library_is_added() -> None:
    jellyfin = FakeJellyfin(wizard_done=True, api_keys=["old-key"])
    jellyfin.user = {"Name": settings.jellyfin_admin_user, "Password": PASSWORD}
    jellyfin.folders = [MOVIES]
    keys.write_key(keys.JELLYFIN, "old-key")
    await set_up_jellyfin(setup_client(jellyfin))
    assert jellyfin.writes() == ["POST /jellyfin/Library/VirtualFolders"]
    assert jellyfin.folders == [MOVIES, SHOWS]


async def test_a_lost_key_is_found_again_instead_of_creating_another() -> None:
    jellyfin = FakeJellyfin(wizard_done=True, api_keys=["listed-key"])
    jellyfin.user = {"Name": settings.jellyfin_admin_user, "Password": PASSWORD}
    jellyfin.folders = [MOVIES, SHOWS]
    keys.write_key(keys.JELLYFIN, "revoked-key")
    await set_up_jellyfin(setup_client(jellyfin))
    assert keys.read_key(keys.JELLYFIN) == "listed-key"
    assert jellyfin.writes() == ["POST /jellyfin/Users/AuthenticateByName"]


async def test_a_wrong_admin_password_is_named() -> None:
    jellyfin = FakeJellyfin(wizard_done=True)
    jellyfin.user = {"Name": "someone-else", "Password": "secret"}
    with pytest.raises(RuntimeError, match="JELLYFIN_ADMIN_PASSWORD"):
        await set_up_jellyfin(setup_client(jellyfin))


async def test_a_key_jellyfin_does_not_list_after_creating_it_is_an_error() -> None:
    jellyfin = FakeJellyfin()
    jellyfin.list_created_keys = False
    with pytest.raises(RuntimeError, match="did not list"):
        await set_up_jellyfin(setup_client(jellyfin))


async def test_a_key_check_failing_for_another_reason_is_an_error() -> None:
    keys.write_key(keys.JELLYFIN, "some-key")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/System/Info/Public"):
            return httpx.Response(HTTPStatus.OK, json={"StartupWizardCompleted": True})
        return httpx.Response(HTTPStatus.FORBIDDEN)

    with pytest.raises(httpx.HTTPStatusError):
        await set_up_jellyfin(setup_client(handler))


class FakeTransmission:
    def __init__(self) -> None:
        self.sessions: list[dict[str, object]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if not request.headers.get(SESSION_HEADER):
            return httpx.Response(HTTPStatus.CONFLICT, headers={SESSION_HEADER: "s1"})
        body = json.loads(request.content)
        if body["method"] == "session-set":
            self.sessions.append(body["arguments"])
        return httpx.Response(HTTPStatus.OK, json={"result": "success"})


class StartsLate:
    def __init__(self, service: Handler, failures: list[httpx.Response | Exception]) -> None:
        self.service = service
        self.failures = failures

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if self.failures:
            failure = self.failures.pop(0)
            if isinstance(failure, Exception):
                raise failure
            return failure
        return self.service(request)


async def test_setup_waits_for_services_that_are_still_starting() -> None:
    transmission, jellyfin = FakeTransmission(), FakeJellyfin()
    refused = httpx.ConnectError("connection refused")
    starting = httpx.Response(HTTPStatus.SERVICE_UNAVAILABLE)
    await run_setup(
        TransmissionClient(httpx.AsyncClient(transport=httpx.MockTransport(StartsLate(transmission, [refused])))),
        setup_client(StartsLate(jellyfin, [refused, starting])),
        retry_seconds=0,
    )
    assert transmission.sessions == [
        {
            "script-torrent-done-filename": "/scripts/torrent-done.sh",
            "script-torrent-done-enabled": True,
            "incomplete-dir-enabled": False,
        }
    ]
    assert keys.read_key(keys.JELLYFIN) == FRESH_KEY


async def test_setup_gives_up_on_an_error_that_waiting_will_not_fix(caplog: pytest.LogCaptureFixture) -> None:
    jellyfin = FakeJellyfin(wizard_done=True)
    with caplog.at_level(logging.ERROR):
        await run_setup(
            TransmissionClient(httpx.AsyncClient(transport=httpx.MockTransport(FakeTransmission()))),
            setup_client(jellyfin),
            retry_seconds=0,
        )
    assert [record.getMessage() for record in caplog.records] == ["could not set up jellyfin"]
