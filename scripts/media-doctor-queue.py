#!/usr/bin/env python3
import argparse
import json
import re
import sqlite3
import sys
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import astuple, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Self, cast

REPO = Path(__file__).resolve().parent.parent
SCHEMA = REPO / "harvester_api/src/harvester_api/features/library/schema.sql"
BUSY_SECONDS = 30
INTERRUPTED = "interrupted: the worker was stopped mid-run"
CONTAINER_MEDIA = "/media"
LIBRARY_ITEM = re.compile(r"(Movies|TV_Shows)/[^/]+")


@dataclass
class Outcome:
    status: str
    exit_code: int
    error: str


@dataclass
class Run:
    report: str = ""
    report_json: str = ""
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    cost_usd: float | None = None
    path: str = ""


@dataclass
class ModelUsage:
    name: str
    cost_usd: float
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int

    @classmethod
    def from_json(cls, name: str, used: dict[str, Any]) -> Self:
        return cls(
            name=name,
            cost_usd=float(used.get("costUSD", 0)),
            input_tokens=int(used.get("inputTokens", 0)),
            output_tokens=int(used.get("outputTokens", 0)),
            cache_read_tokens=int(used.get("cacheReadInputTokens", 0)),
            cache_write_tokens=int(used.get("cacheCreationInputTokens", 0)),
        )


def now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


@contextmanager
def open_db(root: Path) -> Generator[sqlite3.Connection]:
    db = sqlite3.connect(root / "doctor.db", timeout=BUSY_SECONDS, isolation_level=None)
    try:
        db.row_factory = sqlite3.Row
        db.executescript(SCHEMA.read_text())
        db.execute("BEGIN IMMEDIATE")
        yield db
        db.execute("COMMIT")
    finally:
        db.close()


def previous_run(db: sqlite3.Connection, path: str) -> dict[str, Any] | None:
    last = db.execute(
        "SELECT finished_at, note, error, report, report_json FROM jobs"
        " WHERE kind = 'fix' AND status IN ('done', 'failed') AND path = ?"
        " ORDER BY finished_at DESC, rowid DESC LIMIT 1",
        (path,),
    ).fetchone()
    if last is None:
        return None
    return {
        "finished_at": last["finished_at"],
        "note": last["note"],
        "error": last["error"],
        "report": json.loads(last["report_json"]) if last["report_json"] else last["report"],
    }


def claim(root: Path) -> None:
    with open_db(root) as db:
        job = db.execute(
            "SELECT id, kind, source, path, note FROM jobs WHERE status = 'queued' ORDER BY rowid LIMIT 1"
        ).fetchone()
        if job is None:
            return
        db.execute("UPDATE jobs SET status = 'running', started_at = ? WHERE id = ?", (now(), job["id"]))
        previous = previous_run(db, job["path"]) if job["kind"] == "fix" else None
    print(json.dumps({**dict(job), "previous": previous}, ensure_ascii=False))


def library_path(structured: object) -> str:
    report = cast("dict[str, Any]", structured) if isinstance(structured, dict) else {}
    moved = report.get("path")
    if not isinstance(moved, str) or not LIBRARY_ITEM.fullmatch(moved) or moved.endswith(("/.", "/..")):
        return ""
    return f"{CONTAINER_MEDIA}/{moved}"


def read_run(output: Path | None) -> Run:
    if output is None or not output.exists():
        return Run()
    text = output.read_text(errors="replace").strip()
    try:
        raw = json.loads(text)
    except json.JSONDecodeError:
        return Run(report=text)
    if not isinstance(raw, dict):
        return Run(report=text)
    claude = cast("dict[str, Any]", raw)
    models: dict[str, dict[str, Any]] = claude.get("modelUsage") or {}
    usage = [ModelUsage.from_json(name, used) for name, used in models.items()]
    result = claude.get("result")
    structured = claude.get("structured_output")
    return Run(
        report=result.strip() if isinstance(result, str) else text,
        report_json=json.dumps(structured, ensure_ascii=False) if structured else "",
        model=max(usage, key=lambda used: used.cost_usd).name if usage else "",
        input_tokens=sum(used.input_tokens for used in usage),
        output_tokens=sum(used.output_tokens for used in usage),
        cache_read_tokens=sum(used.cache_read_tokens for used in usage),
        cache_write_tokens=sum(used.cache_write_tokens for used in usage),
        cost_usd=claude.get("total_cost_usd"),
        path=library_path(structured),
    )


def finish(root: Path, job_id: str, outcome: Outcome, run: Run) -> None:
    with open_db(root) as db:
        if run.path:
            db.execute(
                "UPDATE jobs SET path = ? WHERE kind = 'fix' AND status = 'queued'"
                " AND path = (SELECT path FROM jobs WHERE id = ?)",
                (run.path, job_id),
            )
        db.execute(
            "UPDATE jobs SET status = ?, finished_at = ?, exit_code = ?, error = ?,"
            " report = ?, report_json = ?, model = ?, input_tokens = ?, output_tokens = ?,"
            " cache_read_tokens = ?, cache_write_tokens = ?, cost_usd = ?, path = COALESCE(NULLIF(?, ''), path)"
            " WHERE id = ?",
            (outcome.status, now(), outcome.exit_code, outcome.error, *astuple(run), job_id),
        )


def fail_interrupted(root: Path) -> None:
    with open_db(root) as db:
        db.execute(
            "UPDATE jobs SET status = 'failed', finished_at = ?, exit_code = 1, error = ? WHERE status = 'running'",
            (now(), INTERRUPTED),
        )


def save_audit(root: Path, audit: Path) -> None:
    body = audit.read_text()
    if "items" not in json.loads(body):
        sys.exit("not an audit: no items")
    with open_db(root) as db:
        db.execute("INSERT INTO audits (checked_at, body) VALUES (?, ?)", (now(), body))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("claim")
    commands.add_parser("fail-interrupted")
    finishing = commands.add_parser("finish")
    finishing.add_argument("job_id")
    finishing.add_argument("status", choices=["done", "failed"])
    finishing.add_argument("exit_code", type=int)
    finishing.add_argument("error")
    finishing.add_argument("--claude-output", type=Path)
    saving = commands.add_parser("save-audit")
    saving.add_argument("audit", type=Path)
    args = parser.parse_args()

    if args.command == "claim":
        claim(args.root)
    elif args.command == "fail-interrupted":
        fail_interrupted(args.root)
    elif args.command == "finish":
        outcome = Outcome(status=args.status, exit_code=args.exit_code, error=args.error)
        finish(args.root, args.job_id, outcome, read_run(args.claude_output))
    else:
        save_audit(args.root, args.audit)


if __name__ == "__main__":
    main()
