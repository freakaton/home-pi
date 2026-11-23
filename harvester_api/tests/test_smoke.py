from http import HTTPStatus

import pytest
from fastapi.testclient import TestClient

PAGE_ROUTES = [
    "/healthz",
    "/",
    "/media",
    "/library/health",
    "/library/health/panel",
]


@pytest.mark.parametrize("path", PAGE_ROUTES)
def test_page_renders(client: TestClient, path: str) -> None:
    response = client.get(path)
    assert response.status_code == HTTPStatus.OK, response.text


@pytest.mark.parametrize("path", ["/search", "/media/search"])
def test_old_search_urls_redirect_to_media(client: TestClient, path: str) -> None:
    response = client.get(f"{path}?q=metropolis", follow_redirects=False)
    assert response.status_code == HTTPStatus.TEMPORARY_REDIRECT
    assert response.headers["location"] == "/media?q=metropolis"


def test_chips_parses_torrent_titles(client: TestClient) -> None:
    response = client.post(
        "/chips",
        json={"items": [{"guid": "g1", "title": "Metropolis 1927 2160p BluRay x265 RUS ENG"}]},
    )
    assert response.status_code == HTTPStatus.OK
    assert response.json()["g1"]["resolution"] == "2160p"
