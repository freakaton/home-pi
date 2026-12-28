from urllib.parse import urlsplit

import segno
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse
from markupsafe import Markup

from harvester_api.settings import settings
from harvester_api.web.templating import base_context, static_url, templates

from .models import Manifest, ManifestIcon

router = APIRouter()

TAILSCALE_DOMAIN = ".ts.net"


def app_url(request: Request) -> str:
    return (settings.app_url or str(request.base_url)).rstrip("/")


def is_tailscale(url: str) -> bool:
    return (urlsplit(url).hostname or "").endswith(TAILSCALE_DOMAIN)


def qr_svg(url: str) -> Markup:
    svg = segno.make(url, micro=False).svg_inline(scale=6, dark="#1B1A5E", light="#FFFFFF", omitsize=True)
    return Markup(svg)  # noqa: S704 - segno draws paths only, the address never appears in the markup


@router.get("/manifest.webmanifest", response_class=JSONResponse)
def manifest() -> JSONResponse:
    app = Manifest(
        name=settings.brand,
        short_name=settings.brand,
        icons=[
            ManifestIcon(src=static_url("icons/icon-192.png"), sizes="192x192"),
            ManifestIcon(src=static_url("icons/icon-512.png"), sizes="512x512"),
            ManifestIcon(src=static_url("icons/icon-maskable-512.png"), sizes="512x512", purpose="maskable"),
        ],
    )
    return JSONResponse(app.model_dump(), media_type="application/manifest+json")


@router.get("/install", response_class=HTMLResponse)
def install_page(request: Request) -> HTMLResponse:
    url = app_url(request)
    ctx = base_context(request, "section.install")
    return templates.TemplateResponse(
        request,
        "install.html",
        ctx.merge(url=url, qr=qr_svg(f"{url}/install"), tailscale=is_tailscale(url)),
    )
