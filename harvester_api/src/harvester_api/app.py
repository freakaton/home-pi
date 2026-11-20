import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .features.home.router import router as home_router
from .features.library.router import router as library_router
from .features.search.router import router as search_router
from .integrations.jellyfin import JellyfinClient
from .integrations.prowlarr import ProwlarrClient
from .integrations.transmission import TransmissionClient
from .web.templating import STATIC_DIR

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

ROUTERS = (
    home_router,
    search_router,
    library_router,
)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    async with httpx.AsyncClient() as client:
        app.state.http = client
        app.state.prowlarr = ProwlarrClient(client)
        app.state.transmission = TransmissionClient(client)
        app.state.jellyfin = JellyfinClient(client)
        yield


def create_app() -> FastAPI:
    app = FastAPI(title="harvester-api", lifespan=lifespan)
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    for router in ROUTERS:
        app.include_router(router)
    return app


app = create_app()
