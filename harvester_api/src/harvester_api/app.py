import asyncio
import logging
from collections.abc import AsyncGenerator, Iterable, Sequence
from contextlib import asynccontextmanager, suppress
from typing import Protocol

import httpx
from fastapi import APIRouter, FastAPI
from fastapi.staticfiles import StaticFiles

from .features.home.router import router as home_router
from .features.install.router import router as install_router
from .features.library.router import router as library_router
from .features.search.router import router as search_router
from .features.setup.service import run_setup
from .features.system.models import Service
from .features.system.router import router as system_router
from .integrations.flaresolverr import FlareSolverrClient
from .integrations.jellyfin import JellyfinClient
from .integrations.jellyfin_setup import JellyfinSetupClient
from .integrations.prowlarr import ProwlarrClient
from .integrations.transmission import TransmissionClient
from .web.nav import TOOLS, Tool
from .web.templating import STATIC_DIR

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

ROUTERS = (
    home_router,
    install_router,
    search_router,
    library_router,
    system_router,
)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    async with httpx.AsyncClient() as client:
        app.state.http = client
        app.state.prowlarr = ProwlarrClient(client)
        app.state.flaresolverr = FlareSolverrClient(client)
        app.state.transmission = TransmissionClient(client)
        app.state.jellyfin = JellyfinClient(client)
        setup = asyncio.create_task(run_setup(app.state.transmission, JellyfinSetupClient(client)))
        yield
        setup.cancel()
        with suppress(asyncio.CancelledError):
            await setup


class Plugin(Protocol):
    @property
    def router(self) -> APIRouter: ...

    @property
    def tools(self) -> Sequence[Tool]: ...

    @property
    def services(self) -> Sequence[Service]: ...


def create_app(*, plugins: Iterable[Plugin] = ()) -> FastAPI:
    app = FastAPI(title="harvester-api", lifespan=lifespan)
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    tools = list(TOOLS)
    services: list[Service] = []
    for plugin in plugins:
        app.include_router(plugin.router)
        tools.extend(plugin.tools)
        services.extend(plugin.services)
    for router in ROUTERS:
        app.include_router(router)
    app.state.tools = tuple(tools)
    app.state.services = tuple(services)
    return app


app = create_app()
