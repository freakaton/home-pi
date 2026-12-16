import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

from harvester_api.settings import settings

from .models import Audit, Job, JobStatus, Spend

SCHEMA = (Path(__file__).parent / "schema.sql").read_text()
BUSY_SECONDS = 30
FINISHED = "status IN ('done', 'failed')"
IN_HISTORY = f"{FINISHED} AND (kind = 'fix' OR status = 'failed')"
NOT_CONFIGURED = 78
TOKENS = "input_tokens + output_tokens + cache_read_tokens + cache_write_tokens"

_ready: set[Path] = set()


def root() -> Path:
    return Path(settings.data_dir) / "media-doctor"


def stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _prepare(db: sqlite3.Connection, path: Path) -> None:
    db.executescript(SCHEMA)
    _ready.add(path)


@contextmanager
def _open() -> Generator[sqlite3.Connection]:
    path = root() / "doctor.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=BUSY_SECONDS)
    try:
        db.row_factory = sqlite3.Row
        if path not in _ready:
            _prepare(db, path)
        with db:
            yield db
    finally:
        db.close()


def _jobs(query: str, values: tuple[str | int, ...] = ()) -> list[Job]:
    with _open() as db:
        return [Job.model_validate(dict(row)) for row in db.execute(query, values)]


def add_job(job: Job) -> None:
    with _open() as db:
        db.execute(
            "INSERT INTO jobs (id, kind, source, path, problems, note, status, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                job.id,
                job.kind,
                job.source,
                job.path,
                job.problems,
                job.note,
                job.status,
                stamp(job.created_at),
            ),
        )


def pending_jobs() -> list[Job]:
    return _jobs("SELECT * FROM jobs WHERE status IN ('running', 'queued') ORDER BY status = 'running' DESC, rowid")


def history(limit: int | None) -> list[Job]:
    return _jobs(
        f"SELECT * FROM jobs WHERE {IN_HISTORY} ORDER BY finished_at DESC, rowid DESC LIMIT ?",
        (-1 if limit is None else limit,),
    )


def history_size() -> int:
    with _open() as db:
        return int(db.execute(f"SELECT COUNT(*) FROM jobs WHERE {IN_HISTORY}").fetchone()[0])


def last_fixes(paths: list[str]) -> dict[str, Job]:
    if not paths:
        return {}
    marks = ", ".join("?" * len(paths))
    latest = _jobs(
        f"SELECT *, MAX(finished_at) FROM jobs WHERE kind = 'fix' AND {FINISHED} AND path IN ({marks}) GROUP BY path",
        tuple(paths),
    )
    return {job.path: job for job in latest}


def attempts(path: str, problems: str) -> list[JobStatus]:
    with _open() as db:
        rows = db.execute(
            f"SELECT status FROM jobs WHERE kind = 'fix' AND {FINISHED} AND path = ? AND problems = ?"
            " AND exit_code IS NOT ?",
            (path, problems, NOT_CONFIGURED),
        )
        return [row["status"] for row in rows]


def spend(days: int) -> Spend:
    since = stamp(datetime.now(UTC) - timedelta(days=days))
    with _open() as db:
        runs, tokens, cost = db.execute(
            f"SELECT COUNT(*), COALESCE(SUM({TOKENS}), 0), COALESCE(SUM(cost_usd), 0)"
            " FROM jobs WHERE cost_usd IS NOT NULL AND finished_at >= ?",
            (since,),
        ).fetchone()
    return Spend(days=days, runs=runs, tokens=tokens, cost_usd=cost)


def latest_audit() -> Audit | None:
    with _open() as db:
        row = db.execute("SELECT checked_at, body FROM audits ORDER BY id DESC LIMIT 1").fetchone()
    if row is None:
        return None
    audit = Audit.model_validate_json(row["body"])
    return audit.model_copy(update={"checked_at": datetime.fromisoformat(row["checked_at"])})


def last_heartbeat() -> datetime | None:
    try:
        return datetime.fromtimestamp((root() / "heartbeat").stat().st_mtime, UTC)
    except FileNotFoundError:
        return None


def wake_worker() -> None:
    (root() / "wake").touch()
