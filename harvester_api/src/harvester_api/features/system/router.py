from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse

from harvester_api import deps
from harvester_api.web.templating import base_context, templates

from .models import Service, ServiceStatus
from .service import check_services, doctor_heartbeat

router = APIRouter(prefix="/system")


async def service_statuses(
    request: Request,
    prowlarr: deps.Prowlarr,
    flaresolverr: deps.FlareSolverr,
    transmission: deps.Transmission,
    jellyfin: deps.Jellyfin,
) -> list[ServiceStatus]:
    built_in = (
        Service("prowlarr", prowlarr.ping),
        Service("flaresolverr", flaresolverr.ping),
        Service("transmission", transmission.ping),
        Service("jellyfin", jellyfin.ping),
        Service("media-doctor", doctor_heartbeat),
    )
    return await check_services([*built_in, *request.app.state.services], request.app.state.http)


Statuses = Annotated[list[ServiceStatus], Depends(service_statuses)]


def _render(request: Request, template: str, statuses: list[ServiceStatus]) -> HTMLResponse:
    ctx = base_context(request, section_key="section.system")
    return templates.TemplateResponse(request, template, ctx.merge(statuses=statuses))


@router.get("", response_class=HTMLResponse)
def system_page(request: Request, statuses: Statuses) -> HTMLResponse:
    return _render(request, "system.html", statuses)


@router.get("/panel", response_class=HTMLResponse)
def system_panel(request: Request, statuses: Statuses) -> HTMLResponse:
    return _render(request, "_system_panel.html", statuses)
