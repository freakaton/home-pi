#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path

import audit

ACTIONABLE = ("fix", "review")
UNTOUCHABLE = {"incomplete", "missing"}
WARNING_CODES = {"video-codec"}
DEFAULT_AUDIO = ("default-audio", "review")
EXTRAS_FOLDER = ("extras-folder", "review")
SERIES_IN_MOVIES = ("misplaced", "fix")
BASIC_FIXES = {DEFAULT_AUDIO, EXTRAS_FOLDER, SERIES_IN_MOVIES}
EXTRAS = "extras"
MKVPROPEDIT_OK = (0, 1)


@dataclass
class Report:
    outcome: str = "unchanged"
    title: str = ""
    path: str = ""
    confidence: str = ""
    summary: str = ""
    was: list[str] = field(default_factory=list[str])
    did: list[str] = field(default_factory=list[str])
    checked: list[str] = field(default_factory=list[str])
    left_alone: list[str] = field(default_factory=list[str])
    warnings: list[str] = field(default_factory=list[str])
    error: str = ""
    torrents_dropped: list[str] = field(default_factory=list[str])


def add_error(report: Report, error: str) -> None:
    report.error = f"{report.error}\n{error}" if report.error else error


def problems(item: audit.Item) -> list[audit.Finding]:
    return [
        finding for finding in item.findings if finding.severity in ACTIONABLE and finding.code not in WARNING_CODES
    ]


def is_basic(finding: audit.Finding) -> bool:
    return (finding.code, finding.severity) in BASIC_FIXES


def videos(path: Path) -> list[Path]:
    return [file for file in audit.item_files(path) if audit.is_video(file) and not audit.is_junk(file)]


def remove_junk(path: Path, report: Report) -> None:
    junk = [file for file in audit.item_files(path) if audit.is_junk(file)]
    for file in junk:
        file.unlink()
    if junk:
        report.did.append(f"Deleted {len(junk)} leftover macOS or Samba file(s).")


def remove_stubs(path: Path, report: Report) -> None:
    stubs = [file for file in audit.item_files(path) if audit.is_stub(file)]
    for file in stubs:
        file.unlink()
    if stubs:
        report.did.append(f"Deleted {len(stubs)} .part file(s) of parts the torrent skipped.")


def default_audio_command(video: Path, streams: list[audit.Stream]) -> list[str] | None:
    audio = [stream for stream in streams if stream.kind == "audio"]
    preferred = audit.preferred_audio(audio)
    current = audit.effective_default(audio)
    if preferred is None or current is None or current.language == preferred.language:
        return None
    edits = [
        argument
        for n, stream in enumerate(audio, 1)
        for argument in ("--edit", f"track:a{n}", "--set", f"flag-default={int(stream is preferred)}")
    ]
    return ["mkvpropedit", str(video), *edits]


def fix_default_audio(path: Path, report: Report) -> None:
    for video in videos(path):
        streams = audit.probe(video)
        command = default_audio_command(video, streams)
        preferred = audit.preferred_audio([stream for stream in streams if stream.kind == "audio"])
        if command is None or preferred is None:
            continue
        if video.suffix.lower() != ".mkv":
            report.left_alone.append(f"{video.name} is not an MKV file, so its default track needs the AI doctor.")
            continue
        result = subprocess.run(command, capture_output=True, text=True, check=False)  # noqa: S603
        if result.returncode in MKVPROPEDIT_OK:
            report.did.append(f"{video.name} now starts with the '{preferred.language}' audio track.")
        else:
            said = (result.stdout + result.stderr).strip().splitlines()
            add_error(report, f"mkvpropedit failed on {video}: {said[-1] if said else f'exit {result.returncode}'}")


def rename_extras(path: Path, report: Report) -> None:
    folders = [entry for entry in path.rglob("*") if entry.is_dir() and entry.name.lower() in audit.LOOSE_EXTRAS_DIRS]
    for folder in sorted(folders, key=lambda entry: len(entry.parts), reverse=True):
        target = folder.with_name(EXTRAS)
        if target.exists():
            report.left_alone.append(f"{folder.name} sits next to an extras folder already, so it was not renamed.")
            continue
        folder.rename(target)
        report.did.append(f"Renamed the folder {folder.name} to {EXTRAS}, so Jellyfin stops listing it as episodes.")


def move_to_shows(path: Path, report: Report) -> Path:
    if path.is_file() or not any(audit.EPISODE_PATTERN.search(video.name) for video in videos(path)):
        report.left_alone.append("Several films or a series without episode numbers: needs the AI doctor.")
        return path
    target = audit.SHOWS / path.name
    if target.exists():
        report.left_alone.append(f"TV_Shows already has {path.name}, so the series stays in Movies.")
        return path
    path.rename(target)
    report.did.append("Moved the series from Movies to TV_Shows.")
    return target


def summary(report: Report) -> str:
    if report.outcome == "fixed":
        return "Fixed without AI."
    if report.outcome == "partly_fixed":
        return "Fixed what the basic doctor can; the rest needs the AI doctor."
    if report.was:
        return "Nothing changed; what is left is listed below."
    return "Nothing to fix."


def finish(report: Report, path: Path, *, needs_ai: bool) -> Report:
    report.title = path.name
    report.path = f"{path.parent.name}/{path.name}"
    if report.did:
        left = problems(audit.audit_item(path, audit.Context()))
        report.checked.append("Checked the item again: " + ("nothing left." if not left else "some problems remain."))
        report.outcome = "partly_fixed" if left or needs_ai else "fixed"
    report.summary = summary(report)
    return report


def repair(path: Path, context: audit.Context) -> Report:
    item = audit.audit_item(path, context)
    found = problems(item)
    report = Report(was=[finding.detail for finding in found])
    report.warnings = [
        f"{finding.detail}."
        for finding in item.findings
        if finding.code in WARNING_CODES and finding.severity in ACTIONABLE
    ]
    if {finding.code for finding in item.findings} & UNTOUCHABLE:
        report.left_alone.append("It is still downloading or no longer there.")
        return finish(report, path, needs_ai=False)
    fixes = {(finding.code, finding.severity) for finding in found}
    step = "removing leftover files"
    try:
        remove_junk(path, report)
        if "part-leftovers" in {finding.code for finding in item.findings}:
            remove_stubs(path, report)
        if DEFAULT_AUDIO in fixes:
            step = "setting the default audio track"
            fix_default_audio(path, report)
        if EXTRAS_FOLDER in fixes:
            step = "renaming the extras folder"
            rename_extras(path, report)
        if SERIES_IN_MOVIES in fixes:
            step = "moving the series to TV_Shows"
            path = move_to_shows(path, report)
    except OSError as error:
        add_error(report, f"Stopped while {step}: {error}")
    needs_ai = [finding for finding in found if not is_basic(finding)]
    report.left_alone += [f"{finding.detail}: needs the AI doctor." for finding in needs_ai]
    return finish(report, path, needs_ai=bool(needs_ai))


def drop_torrents(path: Path) -> list[str]:
    finished = [torrent for torrent in audit.torrents_of(path, audit.fetch_torrents()) if torrent.done]
    if not finished:
        return []
    reply = audit.transmission_rpc(
        "torrent-remove", {"ids": [torrent.id for torrent in finished], "delete-local-data": False}
    )
    if reply.get("result") != "success":
        raise RuntimeError(f"transmission refused to remove the torrent: {reply.get('result')}")
    return [torrent.path.name for torrent in finished]


def note_dropped(output: Path, dropped: Path) -> None:
    try:
        names = dropped.read_text().split("\n")
        run = json.loads(output.read_text())
    except (OSError, json.JSONDecodeError):
        return
    if not isinstance(run, dict) or not isinstance(run.get("structured_output"), dict):
        return
    names = [name for name in names if name]
    run["structured_output"]["torrents_dropped"] = [*run["structured_output"].get("torrents_dropped", []), *names]
    output.write_text(json.dumps(run, ensure_ascii=False))


def main() -> None:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    running = commands.add_parser("run")
    running.add_argument("job", type=Path)
    dropping = commands.add_parser("drop-torrent")
    dropping.add_argument("path", type=Path)
    noting = commands.add_parser("note-dropped")
    noting.add_argument("output", type=Path)
    noting.add_argument("dropped", type=Path)
    args = parser.parse_args()

    if args.command == "run":
        path = Path(json.loads(args.job.read_text())["path"])
        report = repair(path, audit.load_context())
        print(json.dumps({"result": report.summary, "structured_output": asdict(report)}, ensure_ascii=False))
    elif args.command == "drop-torrent":
        print("\n".join(drop_torrents(args.path)))
    else:
        note_dropped(args.output, args.dropped)


if __name__ == "__main__":
    main()
