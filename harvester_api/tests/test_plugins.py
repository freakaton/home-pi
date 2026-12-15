from http import HTTPStatus

from fastapi.testclient import TestClient

from harvester_api.app import create_app

from . import sample_plugin


def test_plugin_routes_and_tiles_are_local_to_each_app() -> None:
    default = TestClient(create_app())
    extended = TestClient(create_app(plugins=[sample_plugin]))

    for client in (default, extended):
        assert client.get("/media").status_code == HTTPStatus.OK
        home = client.get("/").text
        for href in ("/media", "/library/health", "/transmission/", "/jellyfin/"):
            assert f'href="{href}"' in home
        assert "Media Harvester" in home

    assert extended.get("/notes").json() == {"note": "Hello"}
    dashboard = extended.get("/").text
    assert 'href="/notes"' in dashboard
    assert "Notes" in dashboard
    assert "Read your notes" in dashboard

    for client in (default, TestClient(create_app())):
        assert client.get("/notes").status_code == HTTPStatus.NOT_FOUND
        assert 'href="/notes"' not in client.get("/").text
