import secrets
from datetime import UTC, datetime
from pathlib import PurePosixPath

from harvester_api.settings import settings

from . import store
from .models import ACTIONABLE, SEVERITIES, AuditItem, Health, Job, JobKind, JobSource

RECENT_JOBS = 10
SPEND_DAYS = 30
FAILED_ATTEMPTS_BEFORE_GIVING_UP = 2


class NotALibraryItemError(ValueError):
    pass


def is_library_item(path: str) -> bool:
    candidate = PurePosixPath(path)
    return (
        str(candidate) == path
        and str(candidate.parent) in (settings.movies_dir, settings.tv_dir)
        and not candidate.name.startswith(".")
        and candidate.name.isprintable()
    )


def _audited_items() -> dict[str, AuditItem]:
    audit = store.latest_audit()
    return {item.path: item for item in audit.items} if audit else {}


def enqueue(kind: JobKind, source: JobSource, path: str = "", problems: str = "", note: str = "") -> Job:
    same = (job for job in store.pending_jobs() if (job.kind, job.path) == (kind, path))
    waiting = next((job for job in same if not note or job.note == note), None)
    if waiting:
        return waiting
    now = datetime.now(UTC)
    job = Job(
        id=f"{now:%Y%m%dT%H%M%SZ}-{secrets.token_hex(3)}",
        kind=kind,
        source=source,
        path=path,
        problems=problems,
        note=note,
        created_at=now,
    )
    store.add_job(job)
    store.wake_worker()
    return job


def enqueue_fix(path: str, source: JobSource, note: str = "") -> Job:
    if not is_library_item(path):
        raise NotALibraryItemError("not a top-level item of the movie or series library")
    item = _audited_items().get(path)
    corrected = bool(note) and bool(store.last_fixes([path]))
    if source != "download" and item is None and not corrected:
        raise NotALibraryItemError("not an item of the latest library check")
    return enqueue("fix", source, path, item.problems if item else "", note)


def _already_tried(item: AuditItem) -> bool:
    outcomes = store.attempts(item.path, item.problems)
    return "done" in outcomes or outcomes.count("failed") >= FAILED_ATTEMPTS_BEFORE_GIVING_UP


def enqueue_automatic_fixes() -> list[Job]:
    return [
        enqueue("fix", "auto", item.path, item.problems)
        for item in _audited_items().values()
        if item.fixed_unattended(ai=settings.doctor_ai) and not _already_tried(item)
    ]


def health(*, whole_history: bool = False) -> Health:
    audit = store.latest_audit()
    items = audit.items if audit else []
    flagged = sorted(
        (item for item in items if item.severity in ACTIONABLE),
        key=lambda item: SEVERITIES.index(item.severity or "info"),
    )
    history = store.history(None if whole_history else RECENT_JOBS)
    return Health(
        ai=settings.doctor_ai,
        billed=settings.doctor_auth == "api_key",
        audio_languages=settings.audio_languages,
        subtitle_languages=settings.subtitle_languages,
        dub_first=settings.language_mode == "dub",
        checked_at=audit.checked_at if audit else None,
        notes=audit.notes if audit else [],
        items=flagged,
        correctable=sorted((item for item in items if item.takes_note), key=lambda item: item.name.casefold()),
        clean=len(items) - len(flagged),
        pending=store.pending_jobs(),
        history=history,
        earlier=store.history_size() - len(history),
        last_fixes=store.last_fixes([item.path for item in flagged]),
        spend=store.spend(SPEND_DAYS),
    )
