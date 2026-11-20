from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from harvester_api.web.nav import enabled_tools
from harvester_api.web.templating import base_context, templates

router = APIRouter()


@router.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/", response_class=HTMLResponse)
def home_page(request: Request) -> HTMLResponse:
    ctx = base_context()
    return templates.TemplateResponse(request, "home.html", ctx.merge(tools=enabled_tools()))
