from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from harvester_api import deps
from harvester_api.domain.torrents import Indexer, IndexerStatus
from harvester_api.features.search.service import Tracker, TrackerOutage, tracker_health
from harvester_api.integrations.prowlarr import ProwlarrClient

ALPHA = Indexer(id=1, name="Alpha Index", enabled=True, url="https://alpha.example/")
BRAVO = Indexer(id=4, name="Bravo Tracker", enabled=True, url="https://bravo.example/")
CHARLIE = Indexer(id=5, name="Charlie Bay", enabled=False, url="https://charlie.example/")
INDEXERS = [BRAVO, ALPHA, CHARLIE]

FAILING_SINCE = datetime(2026, 9, 30, 12, 5, tzinfo=UTC)


def blocked(indexer_id: int, minutes: float) -> IndexerStatus:
    return IndexerStatus(
        indexerId=indexer_id,
        disabledTill=datetime.now(UTC) + timedelta(minutes=minutes),
        initialFailure=FAILING_SINCE,
    )


class FakeProwlarr:
    def __init__(
        self, statuses: list[IndexerStatus], *, broken: bool = False, indexers: list[Indexer] = INDEXERS
    ) -> None:
        self.statuses = statuses
        self.broken = broken
        self.indexers = indexers

    async def list_indexers(self) -> list[Indexer]:
        if self.broken:
            raise httpx.ConnectError("prowlarr is down")
        return self.indexers

    async def list_indexer_statuses(self) -> list[IndexerStatus]:
        return self.statuses


@pytest.fixture
def with_prowlarr(client: TestClient) -> Iterator[None]:
    yield
    client.app.dependency_overrides.clear()  # type: ignore[attr-defined]


def use_prowlarr(client: TestClient, prowlarr: FakeProwlarr) -> None:
    client.app.dependency_overrides[deps.get_prowlarr] = lambda: prowlarr  # type: ignore[attr-defined]


async def test_a_blocked_tracker_carries_when_it_began_failing_and_when_it_is_retried() -> None:
    trackers = await tracker_health(FakeProwlarr([blocked(4, 25)]))  # type: ignore[arg-type]
    assert trackers == [
        Tracker(indexer=ALPHA, outage=None),
        Tracker(indexer=BRAVO, outage=TrackerOutage(since=FAILING_SINCE, retry_minutes=25)),
    ]


async def test_a_backoff_that_already_ended_is_not_an_outage() -> None:
    prowlarr = FakeProwlarr(
        [
            blocked(4, -5),
            IndexerStatus(indexerId=1, disabledTill=None, initialFailure=FAILING_SINCE),
        ]
    )
    trackers = await tracker_health(prowlarr)  # type: ignore[arg-type]
    assert [tracker.outage for tracker in trackers] == [None, None]


async def test_a_tracker_switched_off_in_prowlarr_is_left_out() -> None:
    trackers = await tracker_health(FakeProwlarr([blocked(5, 25)]))  # type: ignore[arg-type]
    assert [tracker.indexer for tracker in trackers] == [ALPHA, BRAVO]


async def test_a_tracker_links_to_the_mirror_prowlarr_is_configured_with() -> None:
    rows = [
        {
            "id": 1,
            "name": "Alpha Index",
            "enable": True,
            "indexerUrls": ["https://alpha.example/", "https://alpha-mirror.example/"],
            "fields": [{"name": "baseUrl", "value": "https://alpha-mirror.example/"}],
        },
        {"id": 2, "name": "Delta", "enable": True, "indexerUrls": ["https://delta.example/"]},
        {"id": 3, "name": "Homemade", "enable": True},
    ]
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json=rows))
    async with httpx.AsyncClient(transport=transport) as http:
        indexers = await ProwlarrClient(http).list_indexers()
    assert [i.url for i in indexers] == [
        "https://alpha-mirror.example/",
        "https://delta.example/",
        None,
    ]


@pytest.mark.usefixtures("with_prowlarr")
def test_notice_names_the_skipped_tracker_and_when_it_is_retried(client: TestClient) -> None:
    use_prowlarr(client, FakeProwlarr([blocked(4, 25), blocked(1, 180)]))
    notice = client.get("/media/trackers").text.split("<details")[0]
    assert "Bravo Tracker" in notice
    assert "retry in 25 min" in notice
    assert "retry in 3 h" in notice


@pytest.mark.usefixtures("with_prowlarr")
def test_list_shows_every_tracker_with_its_site_and_status(client: TestClient) -> None:
    use_prowlarr(client, FakeProwlarr([blocked(4, 25)]))
    listing = client.get("/media/trackers").text.split("<details")[1]
    since = FAILING_SINCE.astimezone().strftime("%Y-%m-%d %H:%M")
    assert "Trackers · 1 of 2 connected" in listing
    assert 'href="https://alpha.example/"' in listing
    assert 'href="https://bravo.example/"' in listing
    assert f"unavailable &middot; since {since}" in listing
    assert "Charlie Bay" not in listing


@pytest.mark.usefixtures("with_prowlarr")
def test_no_notice_while_every_tracker_is_healthy(client: TestClient) -> None:
    use_prowlarr(client, FakeProwlarr([]))
    html = client.get("/media/trackers").text
    assert "Trackers · 2 of 2 connected" in html
    assert 'role="status"' not in html
    assert "unavailable" not in html


@pytest.mark.usefixtures("with_prowlarr")
def test_notice_says_so_when_prowlarr_does_not_answer(client: TestClient) -> None:
    use_prowlarr(client, FakeProwlarr([], broken=True))
    html = client.get("/media/trackers").text
    assert "search is down" in html


@pytest.mark.usefixtures("with_prowlarr")
@pytest.mark.parametrize("indexers", [[], [CHARLIE]])
def test_notice_sends_the_user_to_prowlarr_when_no_indexer_is_on(client: TestClient, indexers: list[Indexer]) -> None:
    use_prowlarr(client, FakeProwlarr([], indexers=indexers))
    html = client.get("/media/trackers").text
    assert "Prowlarr has no indexers switched on" in html
    assert 'href="/prowlarr/"' in html
    assert "<details" not in html
