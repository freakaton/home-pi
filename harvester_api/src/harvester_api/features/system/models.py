from dataclasses import dataclass
from typing import Literal

Service = Literal["prowlarr", "flaresolverr", "transmission", "jellyfin", "media-doctor"]


@dataclass(frozen=True)
class ServiceStatus:
    service: Service
    up: bool
