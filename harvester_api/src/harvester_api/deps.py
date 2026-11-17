from typing import Annotated

from fastapi import Depends, Request

from .integrations.jellyfin import JellyfinClient
from .integrations.prowlarr import ProwlarrClient
from .integrations.transmission import TransmissionClient


def get_prowlarr(request: Request) -> ProwlarrClient:
    return request.app.state.prowlarr


def get_transmission(request: Request) -> TransmissionClient:
    return request.app.state.transmission


def get_jellyfin(request: Request) -> JellyfinClient:
    return request.app.state.jellyfin


Prowlarr = Annotated[ProwlarrClient, Depends(get_prowlarr)]
Transmission = Annotated[TransmissionClient, Depends(get_transmission)]
Jellyfin = Annotated[JellyfinClient, Depends(get_jellyfin)]
