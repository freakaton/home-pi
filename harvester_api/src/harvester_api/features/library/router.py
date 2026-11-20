from typing import Annotated, Literal

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse

from harvester_api import deps
from harvester_api.web.templating import base_context, templates

from . import doctor
from .models import LOSSLESS_REVIEW_CODES, Job

router = APIRouter(prefix="/library")
NOTE_LENGTH = 500


@router.post("/rescan", response_class=JSONResponse)
async def library_rescan(jellyfin: deps.Jellyfin) -> JSONResponse:
    if not jellyfin.configured:
        raise HTTPException(status_code=503, detail="no JELLYFIN_API_KEY configured")
    try:
        await jellyfin.refresh_library()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"jellyfin: {exc}") from exc
    return JSONResponse({"ok": True})


@router.get("/scan-status", response_class=JSONResponse)
async def library_scan_status(jellyfin: deps.Jellyfin) -> JSONResponse:
    if not jellyfin.configured:
        return JSONResponse({"running": False})
    try:
        running = await jellyfin.scan_running()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"jellyfin: {exc}") from exc
    return JSONResponse({"running": running})


HistoryRange = Literal["recent", "all"]


def _health_response(request: Request, template: str, history: HistoryRange) -> HTMLResponse:
    ctx = base_context(section_key="section.health")
    page = ctx.merge(
        health=doctor.health(whole_history=history == "all"),
        lossless_review_codes=LOSSLESS_REVIEW_CODES,
    )
    return templates.TemplateResponse(request, template, page)


@router.get("/health", response_class=HTMLResponse)
def library_health(request: Request, history: HistoryRange = "recent") -> HTMLResponse:
    return _health_response(request, "health.html", history)


@router.get("/health/panel", response_class=HTMLResponse)
def library_health_panel(request: Request, history: HistoryRange = "recent") -> HTMLResponse:
    return _health_response(request, "_health_panel.html", history)


@router.post("/doctor")
def library_doctor(
    path: Annotated[str, Form()],
    source: Annotated[Literal["button", "download"], Form()] = "button",
    note: Annotated[str, Form(max_length=NOTE_LENGTH)] = "",
) -> Job:
    try:
        return doctor.enqueue_fix(path, source, " ".join(note.split()))
    except doctor.NotALibraryItemError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/audit")
def library_audit(source: Annotated[Literal["button", "timer"], Form()] = "button") -> Job:
    return doctor.enqueue("audit", source)


@router.post("/autofix")
def library_autofix() -> list[Job]:
    return doctor.enqueue_automatic_fixes()
