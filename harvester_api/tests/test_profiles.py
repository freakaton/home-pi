import pytest
from fastapi.testclient import TestClient

from harvester_api.settings import settings

JELLYFIN_TILE = 'href="/jellyfin/"'
DOCTOR_TILE = 'href="/library/health"'
RESCAN_BUTTON = 'id="jf-rescan"'


def with_profiles(monkeypatch: pytest.MonkeyPatch, profiles: str) -> None:
    monkeypatch.setattr(settings, "compose_profiles", profiles)


def test_only_core_tools_show_without_profiles(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    with_profiles(monkeypatch, "")
    page = client.get("/").text
    assert 'href="/media"' in page
    assert 'href="/transmission/"' in page
    assert JELLYFIN_TILE not in page
    assert DOCTOR_TILE not in page


def test_enabled_profiles_bring_their_tools_back(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    with_profiles(monkeypatch, "flaresolverr, jellyfin,doctor")
    page = client.get("/").text
    assert JELLYFIN_TILE in page
    assert DOCTOR_TILE in page


@pytest.mark.parametrize("path", ["/", "/media", "/library/health"])
def test_rescan_button_follows_the_jellyfin_profile(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    with_profiles(monkeypatch, "doctor")
    assert RESCAN_BUTTON not in client.get(path).text
    with_profiles(monkeypatch, "jellyfin")
    assert RESCAN_BUTTON in client.get(path).text
