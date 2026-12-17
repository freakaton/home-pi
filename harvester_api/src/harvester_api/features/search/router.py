import logging
from collections.abc import AsyncIterator
from typing import Annotated

import httpx
from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, StreamingResponse

from harvester_api import deps
from harvester_api.domain.media import MediaType
from harvester_api.domain.torrents import SearchResult
from harvester_api.settings import settings
from harvester_api.web.i18n import catalog_for_js
from harvester_api.web.sse import sse
from harvester_api.web.templating import base_context, templates

from .models import ChipsRequest, GrabRequest
from .service import search_all_indexers, tracker_health
from .torrent_title import parse_torrent_title

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/media", response_class=HTMLResponse)
def search_page(request: Request) -> HTMLResponse:
    ctx = base_context(request, section_key="section.media")
    return templates.TemplateResponse(request, "search.html", ctx.merge(js_strings=catalog_for_js(ctx.lang)))


@router.get("/search")
@router.get("/media/search")
def search_redirect(request: Request) -> RedirectResponse:
    query = f"?{request.url.query}" if request.url.query else ""
    return RedirectResponse(url=f"/media{query}", status_code=307)


@router.get("/search/results", response_class=HTMLResponse)
def search_fragment(request: Request, q: str, media_type: MediaType) -> HTMLResponse:
    ctx = base_context(request)
    return templates.TemplateResponse(
        request,
        "_stream.html",
        ctx.merge(js_strings=catalog_for_js(ctx.lang), query=q, media_type=media_type),
    )


def _render_result(request: Request, hit: SearchResult, media_type: MediaType) -> str:
    if not hit.grab_url:
        return ""
    ctx = base_context(request)
    return templates.get_template("_result.html").render(**ctx.merge(request=request, hit=hit, media_type=media_type))


@router.get("/stream")
async def stream(request: Request, prowlarr: deps.Prowlarr, q: str, media_type: MediaType) -> StreamingResponse:
    async def event_stream() -> AsyncIterator[bytes]:
        async for hit in search_all_indexers(prowlarr, q):
            yield sse("result", _render_result(request, hit, media_type))
        yield sse("done", "ok")

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.get("/media/trackers", response_class=HTMLResponse)
async def trackers_fragment(request: Request, prowlarr: deps.Prowlarr) -> HTMLResponse:
    ctx = base_context(request)
    try:
        trackers = await tracker_health(prowlarr)
    except httpx.HTTPError as exc:
        logger.warning("prowlarr did not report tracker health: %s", exc)
        return templates.TemplateResponse(request, "_trackers.html", ctx.merge(trackers=None))
    return templates.TemplateResponse(request, "_trackers.html", ctx.merge(trackers=trackers))


@router.post("/chips", response_class=JSONResponse)
async def chips(body: ChipsRequest) -> JSONResponse:
    return JSONResponse({item.guid: parse_torrent_title(item.title).model_dump() for item in body.items})


@router.post("/grab", response_class=HTMLResponse)
async def grab(
    request: Request,
    transmission: deps.Transmission,
    download_url: Annotated[str, Form()],
    media_type: Annotated[MediaType, Form()],
    display_title: Annotated[str, Form()],
) -> HTMLResponse:
    grab_req = GrabRequest(download_url=download_url, media_type=media_type, display_title=display_title)
    download_dir = settings.movies_dir if grab_req.media_type == "movie" else settings.tv_dir
    try:
        await transmission.add_torrent(grab_req.download_url, download_dir)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"transmission: {exc}") from exc
    ctx = base_context(request)
    return templates.TemplateResponse(
        request, "_grabbed.html", ctx.merge(title=grab_req.display_title, dir=download_dir)
    )
