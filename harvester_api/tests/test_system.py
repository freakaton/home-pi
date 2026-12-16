import os
import re
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from http import HTTPStatus

import httpx
import pytest
from fastapi.testclient import TestClient

from harvester_api.app import create_app
from harvester_api.features.library import store
from harvester_api.features.system.service import doctor_alive

from . import sample_plugin
from .conftest import CLIENTS, Handler, Upstream
from .test_integrations import FakeTransmission

NOW = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
LOGS_COMMAND = re.compile(r"docker compose logs ([\w-]+)")


def healthy(_: httpx.Request) -> httpx.Response:
    return httpx.Response(HTTPStatus.OK, text="Healthy")


def refused(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("connection refused", request=request)


def beat(moment: datetime) -> None:
    path = store.root() / "heartbeat"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch()
    os.utime(path, (moment.timestamp(), moment.timestamp()))


@pytest.fixture
def all_up(upstream: Upstream) -> Iterator[None]:
    for service in CLIENTS:
        upstream(service, FakeTransmission() if service == "transmission" else healthy)
    beat(datetime.now(UTC))
    yield
    (store.root() / "heartbeat").unlink(missing_ok=True)


def down_services(client: TestClient) -> list[str]:
    return LOGS_COMMAND.findall(client.get("/system/panel").text)


@pytest.mark.usefixtures("all_up")
def test_every_service_answering_reads_as_running(client: TestClient) -> None:
    response = client.get("/system")
    assert response.status_code == HTTPStatus.OK
    assert "Everything is running." in response.text
    assert response.text.count('class="service"') == len(CLIENTS) + 1
    assert not LOGS_COMMAND.search(response.text)
    assert "What to do" not in response.text


@pytest.mark.usefixtures("all_up")
def test_a_service_that_refuses_is_named_with_what_to_do(client: TestClient, upstream: Upstream) -> None:
    upstream("prowlarr", refused)
    page = client.get("/system/panel").text
    assert "1 of 5 are not answering." in page
    assert "Search finds nothing until it is back." in page
    assert LOGS_COMMAND.findall(page) == ["prowlarr"]
    assert "What to do" in page


@pytest.mark.usefixtures("all_up")
def test_a_service_still_starting_is_not_answering(client: TestClient, upstream: Upstream) -> None:
    upstream("jellyfin", lambda _: httpx.Response(HTTPStatus.SERVICE_UNAVAILABLE))
    assert down_services(client) == ["jellyfin"]


@pytest.mark.usefixtures("all_up")
def test_transmission_that_rejects_the_call_is_not_answering(client: TestClient, upstream: Upstream) -> None:
    upstream("transmission", FakeTransmission(result="error"))
    assert down_services(client) == ["transmission"]


@pytest.mark.usefixtures("all_up")
def test_a_doctor_without_a_heartbeat_is_down(client: TestClient) -> None:
    (store.root() / "heartbeat").unlink()
    assert down_services(client) == ["media-doctor"]


@pytest.mark.parametrize(
    ("age", "alive"),
    [(timedelta(seconds=5), True), (timedelta(minutes=2), False)],
)
def test_the_doctor_is_alive_while_its_heartbeat_is_fresh(age: timedelta, *, alive: bool) -> None:
    beat(NOW - age)
    try:
        assert doctor_alive(NOW) is alive
    finally:
        (store.root() / "heartbeat").unlink()


def test_the_home_page_links_to_the_system_page(client: TestClient) -> None:
    assert 'href="/system"' in client.get("/").text


def stack_with_notes(*, notes_up: bool) -> Handler:
    transmission = FakeTransmission()

    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.host == "transmission":
            return transmission(request)
        if request.url.host == "notes":
            return httpx.Response(HTTPStatus.OK if notes_up else HTTPStatus.BAD_GATEWAY)
        return healthy(request)

    return handle


@pytest.mark.parametrize("notes_up", [True, False])
@pytest.mark.usefixtures("client")
def test_a_plugin_service_is_checked_at_its_url(*, notes_up: bool) -> None:
    app = create_app(plugins=[sample_plugin])
    with TestClient(app) as dashboard:
        app.state.http = httpx.AsyncClient(transport=httpx.MockTransport(stack_with_notes(notes_up=notes_up)))
        for service, client_type in CLIENTS.items():
            setattr(app.state, service, client_type(app.state.http))
        beat(datetime.now(UTC))
        page = dashboard.get("/system/panel").text
    (store.root() / "heartbeat").unlink()

    assert page.count('<li class="service') == len(CLIENTS) + 2
    assert "Keeps your notes." in page
    assert LOGS_COMMAND.findall(page) == ([] if notes_up else ["notes"])
    assert ("Notes do not open." in page) is not notes_up
