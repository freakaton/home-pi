import os
import tempfile
from collections.abc import Callable, Iterator
from typing import Literal

os.environ.setdefault("PROWLARR_API_KEY", "test-prowlarr")
os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="harvester-test-data-"))

import httpx
import pytest
from fastapi.testclient import TestClient

from harvester_api.app import app
from harvester_api.integrations.jellyfin import JellyfinClient
from harvester_api.integrations.prowlarr import ProwlarrClient
from harvester_api.integrations.transmission import TransmissionClient

Handler = Callable[[httpx.Request], httpx.Response]
Service = Literal["prowlarr", "transmission", "jellyfin"]
Upstream = Callable[[Service, Handler], None]

CLIENTS: dict[Service, type[ProwlarrClient | TransmissionClient | JellyfinClient]] = {
    "prowlarr": ProwlarrClient,
    "transmission": TransmissionClient,
    "jellyfin": JellyfinClient,
}


@pytest.fixture(scope="session")
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def upstream(client: TestClient) -> Iterator[Upstream]:  # noqa: ARG001 - the app builds its clients on startup
    originals = {service: getattr(app.state, service) for service in CLIENTS}

    def serve(service: Service, handler: Handler) -> None:
        http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        setattr(app.state, service, CLIENTS[service](http))

    yield serve
    for service, original in originals.items():
        setattr(app.state, service, original)
