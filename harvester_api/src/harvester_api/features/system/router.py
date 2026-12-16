from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse

from harvester_api import deps
from harvester_api.web.templating import base_context, templates

from .models import ServiceStatus
from .service import check_services

router = APIRouter(prefix="/system")


async def service_statuses(
    prowlarr: deps.Prowlarr,
    flaresolverr: deps.FlareSolverr,
    transmission: deps.Transmission,
    jellyfin: deps.Jellyfin,
) -> list[ServiceStatus]:
    return await check_services(
        {
            "prowlarr": prowlarr.ping,
            "flaresolverr": flaresolverr.ping,
            "transmission": transmission.ping,
            "jellyfin": jellyfin.ping,
        }
    )


Statuses = Annotated[list[ServiceStatus], Depends(service_statuses)]


def _render(request: Request, template: str, statuses: list[ServiceStatus]) -> HTMLResponse:
    ctx = base_context(section_key="section.system")
    return templates.TemplateResponse(request, template, ctx.merge(statuses=statuses))


@router.get("", response_class=HTMLResponse)
def system_page(request: Request, statuses: Statuses) -> HTMLResponse:
    return _render(request, "system.html", statuses)


@router.get("/panel", response_class=HTMLResponse)
def system_panel(request: Request, statuses: Statuses) -> HTMLResponse:
    return _render(request, "_system_panel.html", statuses)
