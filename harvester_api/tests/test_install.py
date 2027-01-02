from http import HTTPStatus

import pytest
from fastapi.testclient import TestClient

from harvester_api.features.install import router as install
from harvester_api.settings import settings

TAILSCALE_URL = "https://home-pi.example.ts.net"


@pytest.fixture
def encoded(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    urls: list[str] = []
    draw = install.qr_svg

    def record(url: str) -> str:
        urls.append(url)
        return draw(url)

    monkeypatch.setattr(install, "qr_svg", record)
    return urls


def test_the_manifest_opens_the_home_page_full_screen(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "brand", "Our Home")
    response = client.get("/manifest.webmanifest")
    manifest = response.json()
    assert response.headers["content-type"] == "application/manifest+json"
    assert (manifest["name"], manifest["start_url"], manifest["display"]) == ("Our Home", "/", "standalone")


def test_every_manifest_icon_is_served(client: TestClient) -> None:
    icons = client.get("/manifest.webmanifest").json()["icons"]
    assert icons
    for icon in icons:
        response = client.get(icon["src"])
        assert response.status_code == HTTPStatus.OK
        assert response.headers["content-type"] == icon["type"]


def test_the_code_opens_the_address_the_page_was_opened_at(client: TestClient, encoded: list[str]) -> None:
    page = client.get("/install", headers={"host": "home-pi.local:8080"}).text
    assert encoded == ["http://home-pi.local:8080/install"]
    assert "<svg" in page
    assert "VPN On Demand" not in page


def test_the_code_prefers_the_configured_address(
    client: TestClient, encoded: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "app_url", f"{TAILSCALE_URL}/")
    page = client.get("/install").text
    assert encoded == [f"{TAILSCALE_URL}/install"]
    assert f'href="{TAILSCALE_URL}"' in page
    assert "VPN On Demand" in page


def test_the_home_page_does_not_link_to_the_install_page(client: TestClient) -> None:
    assert "/install" not in client.get("/").text
