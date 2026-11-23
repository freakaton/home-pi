import asyncio
import logging
from collections.abc import Awaitable, Callable
from http import HTTPStatus

import httpx

from harvester_api import keys
from harvester_api.integrations.jellyfin_setup import JellyfinSetupClient, NewLibrary
from harvester_api.integrations.transmission import SessionSettings, TransmissionClient
from harvester_api.settings import settings

log = logging.getLogger(__name__)

RETRY_SECONDS = 10.0
DONE_SCRIPT = "/scripts/torrent-done.sh"
LIBRARIES = (
    NewLibrary(name="Movies", collection_type="movies", path=settings.movies_dir),
    NewLibrary(name="TV Shows", collection_type="tvshows", path=settings.tv_dir),
)


async def run_setup(
    transmission: TransmissionClient,
    jellyfin: JellyfinSetupClient,
    retry_seconds: float = RETRY_SECONDS,
) -> None:
    await asyncio.gather(
        _until_done("transmission", lambda: set_up_transmission(transmission), retry_seconds),
        _until_done("jellyfin", lambda: set_up_jellyfin(jellyfin), retry_seconds),
    )


async def set_up_transmission(transmission: TransmissionClient) -> None:
    await transmission.set_session(SessionSettings(done_script=DONE_SCRIPT))


async def set_up_jellyfin(jellyfin: JellyfinSetupClient) -> None:
    if not await jellyfin.wizard_completed():
        await jellyfin.complete_wizard(settings.jellyfin_admin_user, settings.jellyfin_admin_password)
    key = keys.read_key(keys.JELLYFIN)
    if not key or not await jellyfin.key_works(key):
        token = await jellyfin.sign_in(settings.jellyfin_admin_user, settings.jellyfin_admin_password)
        key = await jellyfin.find_or_create_api_key(token)
        keys.write_key(keys.JELLYFIN, key)
    present = await jellyfin.library_paths(key)
    for library in LIBRARIES:
        if library.path not in present:
            await jellyfin.add_library(key, library)


def _not_ready(exc: Exception) -> bool:
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code >= HTTPStatus.INTERNAL_SERVER_ERROR
    return isinstance(exc, httpx.TransportError)


async def _until_done(service: str, step: Callable[[], Awaitable[None]], retry_seconds: float) -> None:
    while True:
        try:
            await step()
        except Exception as exc:
            if not _not_ready(exc):
                log.exception("could not set up %s", service)
                return
            log.info("%s is not ready yet (%s), retrying in %.0fs", service, exc, retry_seconds)
            await asyncio.sleep(retry_seconds)
        else:
            log.info("%s is set up", service)
            return
