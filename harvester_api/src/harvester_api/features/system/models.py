from collections.abc import Awaitable, Callable
from dataclasses import dataclass

Probe = Callable[[], Awaitable[None]]


@dataclass(frozen=True)
class Service:
    slug: str
    check: str | Probe
    name: str | None = None
    does: str | None = None
    down: str | None = None


@dataclass(frozen=True)
class ServiceStatus:
    service: Service
    up: bool
