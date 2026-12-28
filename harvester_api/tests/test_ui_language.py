from collections.abc import Iterator
from http import HTTPStatus

import pytest
from fastapi.testclient import TestClient

from harvester_api.settings import settings
from harvester_api.web.templating import LANG_COOKIE


@pytest.fixture
def visitor(client: TestClient) -> Iterator[TestClient]:
    yield client
    client.cookies.clear()


def test_choosing_a_language_remembers_it_and_returns_to_the_page(visitor: TestClient) -> None:
    response = visitor.get("/lang/ru", params={"next": "/media?q=metropolis"}, follow_redirects=False)
    assert response.status_code == HTTPStatus.SEE_OTHER
    assert response.headers["location"] == "/media?q=metropolis"
    assert visitor.cookies[LANG_COOKIE] == "ru"


@pytest.mark.parametrize("target", ["https://example.com/", "//example.com/", "/\\example.com/", "media"])
def test_choosing_a_language_never_leaves_the_site(visitor: TestClient, target: str) -> None:
    response = visitor.get("/lang/en", params={"next": target}, follow_redirects=False)
    assert response.headers["location"] == "/"


def test_an_unknown_language_is_refused(visitor: TestClient) -> None:
    response = visitor.get("/lang/xx", follow_redirects=False)
    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert LANG_COOKIE not in visitor.cookies


def test_pages_follow_the_chosen_language_and_offer_the_other(visitor: TestClient) -> None:
    visitor.get("/lang/ru", params={"next": "/"})
    page = visitor.get("/media").text
    assert '<html lang="ru">' in page
    assert 'href="/lang/en?next=%2Fmedia"' in page
    assert ">English</a>" in page
    assert ">Русский</a>" not in page


def test_without_a_choice_pages_follow_ui_language(visitor: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "ui_language", "ru")
    visitor.cookies.set(LANG_COOKIE, "xx")
    home = visitor.get("/").text
    assert '<html lang="ru">' in home
    assert "Library Doctor" in home
