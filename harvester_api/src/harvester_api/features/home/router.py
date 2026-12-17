from typing import Annotated

from fastapi import APIRouter, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from harvester_api.web.i18n import Lang
from harvester_api.web.templating import LANG_COOKIE, base_context, templates

router = APIRouter()

LANG_COOKIE_MAX_AGE = 365 * 24 * 60 * 60


def local_path(target: str) -> str:
    if target.startswith("/") and not target.startswith(("//", "/\\")):
        return target
    return "/"


@router.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/", response_class=HTMLResponse)
def home_page(request: Request) -> HTMLResponse:
    ctx = base_context(request)
    return templates.TemplateResponse(request, "home.html", ctx.merge(tools=request.app.state.tools))


@router.get("/lang/{lang}")
def choose_language(lang: Lang, back_to: Annotated[str, Query(alias="next")] = "/") -> RedirectResponse:
    response = RedirectResponse(url=local_path(back_to), status_code=303)
    response.set_cookie(LANG_COOKIE, lang, max_age=LANG_COOKIE_MAX_AGE, samesite="lax")
    return response
