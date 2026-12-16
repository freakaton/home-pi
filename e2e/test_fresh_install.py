import re
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
from conftest import REPO, Stack
from playwright.sync_api import Page, expect
from pydantic import BaseModel, Field

IMAGES = REPO / "docs" / "images"
FILM = "Night of the Living Dead"
INDEXER = "Demo Indexer"
SESSION_HEADER = "X-Transmission-Session-Id"


class Torrent(BaseModel):
    name: str
    percent_done: float = Field(alias="percentDone")
    download_dir: str = Field(alias="downloadDir")


def wait_until[T](check: Callable[[], T | None], what: str, seconds: float = 300) -> T:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        found = check()
        if found:
            return found
        time.sleep(3)
    raise AssertionError(f"timed out waiting for {what}")


def shoot(page: Page, name: str) -> Path:
    IMAGES.mkdir(parents=True, exist_ok=True)
    path = IMAGES / name
    page.screenshot(path=path, animations="disabled", caret="hide")
    return path


def add_demo_indexer(stack: Stack) -> None:
    prowlarr = httpx.Client(
        base_url=f"{stack.base_url}/prowlarr/api/v1",
        headers={"X-Api-Key": stack.key("prowlarr-api-key")},
        timeout=60,
    )
    with prowlarr:
        schema: list[dict[str, Any]] = prowlarr.get("/indexer/schema").raise_for_status().json()
        indexer = next(row for row in schema if row["implementation"] == "Torznab" and row["name"] == "Generic Torznab")
        for field in indexer["fields"]:
            if field["name"] == "baseUrl":
                field["value"] = "http://demo-indexer:8000"
        indexer |= {"name": INDEXER, "enable": True, "appProfileId": 1}
        prowlarr.post("/indexer", json=indexer).raise_for_status()


def downloaded_torrents(stack: Stack) -> list[Torrent]:
    url = f"{stack.base_url}/transmission/rpc"
    body = {"method": "torrent-get", "arguments": {"fields": ["name", "percentDone", "downloadDir"]}}
    session = httpx.post(url, json=body).headers.get(SESSION_HEADER, "")
    response = httpx.post(url, json=body, headers={SESSION_HEADER: session}).raise_for_status()
    torrents = [Torrent.model_validate(row) for row in response.json()["arguments"]["torrents"]]
    return [torrent for torrent in torrents if torrent.percent_done == 1]


def jellyfin_movies(stack: Stack) -> list[str]:
    response = httpx.get(
        f"{stack.base_url}/jellyfin/Items",
        params={"Recursive": "true", "IncludeItemTypes": "Movie"},
        headers={"Authorization": f'MediaBrowser Token="{stack.key("jellyfin-api-key")}"'},
    ).raise_for_status()
    return [item["Name"] for item in response.json()["Items"]]


def search_and_grab(page: Page) -> None:
    page.goto("/media")
    page.fill("#search-input", FILM)
    page.click("#search-form button[type=submit]")
    rows = page.locator("#results-list li.row")
    expect(rows).to_have_count(3)
    expect(rows.first.locator("[data-chips] *").first).to_be_visible()
    shoot(page, "search.png")
    rows.first.locator("button[type=submit]").click()
    expect(page.locator(".grabbed")).to_be_visible()
    shoot(page, "grabbed.png")


def doctor_is_done(page: Page) -> bool:
    page.goto("/library/health")
    return page.get_by_text("In the works").count() == 0 and page.get_by_text(FILM).count() > 0


def sign_in_to_jellyfin(page: Page, stack: Stack) -> None:
    page.goto("/jellyfin/web/")
    page.wait_for_load_state("networkidle")
    user, password = page.get_by_label("User"), page.get_by_label("Password")
    user.fill(stack.answers.user)
    password.fill(stack.answers.password)
    expect(user).to_have_value(stack.answers.user)
    page.get_by_role("button", name="Sign In").click()
    page.wait_for_url("**/home**")
    expect(page.get_by_text(FILM).first).to_be_visible(timeout=60_000)
    poster = page.locator(".card", has_text=FILM).locator(".cardImageContainer").first
    expect(poster).to_have_css("background-image", re.compile(r"^url\("))
    page.wait_for_timeout(1000)


def test_a_fresh_install_finds_downloads_and_shows_a_film(page: Page, stack: Stack) -> None:
    page.goto("/")
    shoot(page, "home.png")

    add_demo_indexer(stack)
    page.goto("/prowlarr/")
    expect(page.get_by_text(INDEXER)).to_be_visible(timeout=60_000)
    shoot(page, "prowlarr-indexers.png")

    search_and_grab(page)

    done = wait_until(lambda: downloaded_torrents(stack), "Transmission to finish the download")
    assert [torrent.download_dir for torrent in done] == ["/media/Movies"]
    titles = wait_until(lambda: jellyfin_movies(stack), "Jellyfin to list the film")
    assert any(FILM in title for title in titles), titles

    wait_until(lambda: doctor_is_done(page), "the media doctor to check the download")
    shoot(page, "library-health.png")

    page.goto("/system")
    expect(page.get_by_text("Everything is running.")).to_be_visible(timeout=60_000)
    shoot(page, "system.png")

    sign_in_to_jellyfin(page, stack)
    shoot(page, "jellyfin.jpg")
