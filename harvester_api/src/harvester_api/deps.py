from typing import Annotated

from fastapi import Depends, Request

from .integrations.flaresolverr import FlareSolverrClient
from .integrations.jellyfin import JellyfinClient
from .integrations.prowlarr import ProwlarrClient
from .integrations.transmission import TransmissionClient


def get_prowlarr(request: Request) -> ProwlarrClient:
    return request.app.state.prowlarr


def get_flaresolverr(request: Request) -> FlareSolverrClient:
    return request.app.state.flaresolverr


def get_transmission(request: Request) -> TransmissionClient:
    return request.app.state.transmission


def get_jellyfin(request: Request) -> JellyfinClient:
    return request.app.state.jellyfin


Prowlarr = Annotated[ProwlarrClient, Depends(get_prowlarr)]
FlareSolverr = Annotated[FlareSolverrClient, Depends(get_flaresolverr)]
Transmission = Annotated[TransmissionClient, Depends(get_transmission)]
Jellyfin = Annotated[JellyfinClient, Depends(get_jellyfin)]
