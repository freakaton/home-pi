import pathlib
import re
from http import HTTPStatus

import pytest
from fastapi.testclient import TestClient

PACKAGE = pathlib.Path(__file__).resolve().parent.parent / "src" / "harvester_api"
TEMPLATES = PACKAGE / "templates"
STATIC = PACKAGE / "static"

ASSET_REF = re.compile(r"""(?:(?:href|src)="/static/|static_url\(')([^"']+)["']""")


def _referenced_assets() -> set[tuple[str, str]]:
    return {
        (template.name, match)
        for template in TEMPLATES.glob("*.html")
        for match in ASSET_REF.findall(template.read_text())
    }


def test_templates_reference_at_least_one_asset() -> None:
    assert _referenced_assets()


@pytest.mark.parametrize(("template", "asset"), sorted(_referenced_assets()))
def test_referenced_static_asset_exists(template: str, asset: str) -> None:
    assert (STATIC / asset).is_file(), f"{template} references missing /static/{asset}"


def test_extracted_assets_are_served(client: TestClient) -> None:
    for asset in ("css/stream.css", "css/health.css"):
        assert client.get(f"/static/{asset}").status_code == HTTPStatus.OK


def test_stylesheets_and_scripts_carry_a_content_version(client: TestClient) -> None:
    page = client.get("/media").text
    for asset in ("base.css", "css/stream.css"):
        assert re.search(rf'"/static/{re.escape(asset)}\?v=[0-9a-f]{{10}}"', page), asset


@pytest.mark.parametrize("clipart", sorted(path.name for path in (STATIC / "clipart").glob("*.svg")))
def test_clipart_carries_no_author_file_paths(clipart: str) -> None:
    text = (STATIC / "clipart" / clipart).read_text()
    assert not re.search(r"sodipodi:docbase|inkscape:export-filename", text)
