#!/usr/bin/env python3
import argparse
import json
import sqlite3
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import astuple, dataclass
from datetime import UTC, datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCHEMA = REPO / "harvester_api/src/harvester_api/features/library/schema.sql"
BUSY_SECONDS = 30
INTERRUPTED = "interrupted: the worker was stopped mid-run"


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


def now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


@contextmanager
def open_db(root: Path) -> Iterator[sqlite3.Connection]:
    db = sqlite3.connect(root / "doctor.db", timeout=BUSY_SECONDS, isolation_level=None)
    try:
        db.row_factory = sqlite3.Row
        db.executescript(SCHEMA.read_text())
        db.execute("BEGIN IMMEDIATE")
        yield db
        db.execute("COMMIT")
    finally:
        db.close()


def claim(root: Path) -> None:
    with open_db(root) as db:
        job = db.execute(
            "SELECT id, kind, source, path, note FROM jobs WHERE status = 'queued' ORDER BY rowid LIMIT 1"
        ).fetchone()
        if job is None:
            return
        db.execute("UPDATE jobs SET status = 'running', started_at = ? WHERE id = ?", (now(), job["id"]))
    print(json.dumps(dict(job), ensure_ascii=False))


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
    models: dict[str, dict[str, float]] = raw.get("modelUsage") or {}
    result = raw.get("result")
    structured = raw.get("structured_output")
    return Run(
        report=result.strip() if isinstance(result, str) else text,
        report_json=json.dumps(structured, ensure_ascii=False) if structured else "",
        model=max(models, key=lambda name: models[name].get("costUSD", 0), default=""),
        input_tokens=sum(int(used.get("inputTokens", 0)) for used in models.values()),
        output_tokens=sum(int(used.get("outputTokens", 0)) for used in models.values()),
        cache_read_tokens=sum(int(used.get("cacheReadInputTokens", 0)) for used in models.values()),
        cache_write_tokens=sum(int(used.get("cacheCreationInputTokens", 0)) for used in models.values()),
        cost_usd=raw.get("total_cost_usd"),
    )


def finish(root: Path, job_id: str, outcome: Outcome, run: Run) -> None:
    with open_db(root) as db:
        db.execute(
            "UPDATE jobs SET status = ?, finished_at = ?, exit_code = ?, error = ?,"
            " report = ?, report_json = ?, model = ?, input_tokens = ?, output_tokens = ?,"
            " cache_read_tokens = ?, cache_write_tokens = ?, cost_usd = ? WHERE id = ?",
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
