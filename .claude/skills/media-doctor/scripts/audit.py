#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from http import HTTPStatus
from pathlib import Path
from typing import Any

ENV_FILE = Path(".env")


def stack_value(key: str) -> str:
    if os.environ.get(key):
        return os.environ[key]
    if not ENV_FILE.exists():
        return ""
    for line in ENV_FILE.read_text().splitlines():
        if line.startswith(f"{key}="):
            return line.split("=", 1)[1].strip().strip("\"'")
    return ""


LANGUAGES_FILE = Path("harvester_api/src/harvester_api/domain/languages.json")


def language_codes() -> dict[str, str]:
    if not LANGUAGES_FILE.exists():
        return {}
    catalog = json.loads(LANGUAGES_FILE.read_text())
    return {code: language["iso639_2"][0] for language in catalog for code in language["iso639_2"]}


LANGUAGE_CODES = language_codes()


def language_code(code: str) -> str:
    code = code.strip().lower()
    return LANGUAGE_CODES.get(code, code)


def languages(value: str) -> list[str]:
    return [language_code(code) for code in value.split(",") if code.strip()]


LIBRARY_ROOT = Path(stack_value("MEDIA_ROOT") or "media").resolve()
AUDIO_LANGUAGES = languages(stack_value("AUDIO_LANGUAGES") or "eng")
SUBTITLE_LANGUAGES = languages(stack_value("SUBTITLE_LANGUAGES") or "eng")
DUB_FIRST = (stack_value("LANGUAGE_MODE") or "original") == "dub"
MOVIES = LIBRARY_ROOT / "Movies"
SHOWS = LIBRARY_ROOT / "TV_Shows"
CONTAINER_MEDIA_ROOT = Path("/media")
JELLYFIN_URL = stack_value("JELLYFIN_URL") or "http://jellyfin:8096/jellyfin"
JELLYFIN_KEY_FILE = Path(stack_value("DATA_DIR") or "/data") / "keys" / "jellyfin-api-key"
TRANSMISSION_RPC = stack_value("TRANSMISSION_URL") or "http://transmission:9091/transmission/rpc"
SESSION_HEADER = "X-Transmission-Session-Id"
LOOSE_NAMES_SHOWN = 3

MODERN_CONTAINERS = {".mkv", ".mp4", ".m4v", ".webm"}
LEGACY_CONTAINERS = {
    ".avi", ".wmv", ".asf", ".mpg", ".mpeg", ".vob", ".ts", ".m2ts", ".mts",
    ".flv", ".divx", ".ogm", ".rm", ".rmvb", ".mov", ".3gp",
}  # fmt: skip
VIDEO_EXTS = MODERN_CONTAINERS | LEGACY_CONTAINERS
DISC_IMAGE_EXTS = {".iso", ".img", ".mdf", ".nrg"}
SUBTITLE_EXTS = {".srt", ".ass", ".ssa", ".sub", ".idx", ".sup", ".vtt", ".smi"}
AUDIO_EXTS = {".mka", ".ac3", ".eac3", ".dts", ".flac", ".aac", ".mp3", ".wav", ".thd"}
JUNK_NAMES = {".DS_Store", "Thumbs.db"}
EASY_VIDEO_CODECS = {"h264", "hevc"}
OLD_VIDEO_CODECS = {"mpeg4", "msmpeg4v3", "mpeg2video", "mpeg1video", "vc1", "wmv3"}
JELLYFIN_EXTRAS_DIRS = {
    "extras", "specials", "shorts", "scenes", "featurettes", "interviews",
    "trailers", "behind the scenes", "deleted scenes",
}  # fmt: skip
LOOSE_EXTRAS_DIRS = {"extra", "bonus", "bonuses", "sp", "special", "nc", "ncop", "nced"}
UNTAGGED = {"", "und"}
SERIES_SIZED = 4

EPISODE_PATTERN = re.compile(r"[Ss]\d{1,2}[ ._-]?[Ee]\d{1,3}|(?<!\d)\d{1,2}x\d{2,3}(?!\d)")
SEASON_IN_NAME = re.compile(r"(?i)(?<![a-z0-9])s\d{1,2}(?![a-z0-9])|season[ ._]?\d+")
SAMPLE_PATTERN = re.compile(r"(?i)(?<![a-z])sample(?![a-z])")


@dataclass
class Finding:
    code: str
    severity: str
    detail: str
    path: str = ""
    count: int = 1


@dataclass
class Stream:
    kind: str
    codec: str
    language: str
    title: str
    default: bool
    pix_fmt: str


@dataclass
class Torrent:
    id: int
    path: Path
    done: bool


@dataclass
class JellyfinEntry:
    kind: str
    name: str
    year: int | None
    tmdb: str
    path: Path
    child_count: int | None

    @property
    def label(self) -> str:
        year = f" ({self.year})" if self.year else ""
        return f"{self.name}{year} tmdb:{self.tmdb or 'none'}"


@dataclass
class Context:
    torrents: list[Torrent] = field(default_factory=list)
    transmission: bool = False
    jellyfin: list[JellyfinEntry] | None = None
    notes: list[str] = field(default_factory=list)


@dataclass
class Item:
    path: str
    kind: str
    videos: int = 0
    torrent: str = ""
    jellyfin: str = ""
    findings: list[Finding] = field(default_factory=list)


def is_junk(path: Path) -> bool:
    return path.name.startswith("._") or path.name in JUNK_NAMES or ".smbdelete" in path.name


def is_stub(path: Path) -> bool:
    return path.suffix == ".part"


def is_hidden(path: Path) -> bool:
    return path.name.startswith(".") or path.name == "lost+found"


def is_video(path: Path) -> bool:
    return path.suffix.lower() in VIDEO_EXTS and not SAMPLE_PATTERN.search(path.stem)


def top_level_item(path: Path) -> Path:
    for root in (MOVIES, SHOWS):
        if path != root and path.is_relative_to(root):
            return root / path.relative_to(root).parts[0]
    return path


def library_items(targets: list[Path]) -> list[Path]:
    roots = [target for target in targets if target in (MOVIES, SHOWS)] or ([] if targets else [MOVIES, SHOWS])
    listed = [entry for root in roots for entry in root.iterdir() if not is_hidden(entry)]
    named = [top_level_item(target) for target in targets if target not in (MOVIES, SHOWS)]
    return sorted(set(listed + named))


def item_files(path: Path) -> list[Path]:
    if path.is_file():
        return [path]
    return sorted(entry for entry in path.rglob("*") if entry.is_file())


def probe(video: Path) -> list[Stream]:
    command = [
        "ffprobe", "-v", "error", "-of", "json", "-show_entries",
        (
            "stream=codec_type,codec_name,pix_fmt:stream_tags=language,title"
            ":stream_disposition=default,attached_pic"
        ),
        str(video),
    ]  # fmt: skip
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=120, check=False)  # noqa: S603
        raw_streams = json.loads(result.stdout or "{}").get("streams", [])
    except (subprocess.TimeoutExpired, json.JSONDecodeError):
        return []
    return [
        Stream(
            kind=raw.get("codec_type", ""),
            codec=raw.get("codec_name", ""),
            language=language_code(raw.get("tags", {}).get("language", "")),
            title=raw.get("tags", {}).get("title", ""),
            default=bool(raw.get("disposition", {}).get("default")),
            pix_fmt=raw.get("pix_fmt", ""),
        )
        for raw in raw_streams
        if not raw.get("disposition", {}).get("attached_pic")
    ]


def effective_default(streams: list[Stream]) -> Stream | None:
    flagged = [stream for stream in streams if stream.default]
    return next(iter(flagged or streams), None)


def preferred_audio(audio: list[Stream]) -> Stream | None:
    ranked = [stream for stream in audio if stream.language in AUDIO_LANGUAGES]
    return min(ranked, key=lambda stream: AUDIO_LANGUAGES.index(stream.language), default=None)


def video_findings(video: Path, streams: list[Stream]) -> list[Finding]:
    pictures = [stream for stream in streams if stream.kind == "video"]
    if not pictures:
        return [Finding("unreadable", "fix", "ffprobe finds no video stream", str(video))]
    codec = pictures[0].codec
    findings: list[Finding] = []
    if video.suffix.lower() in LEGACY_CONTAINERS:
        detail = f"legacy container {video.suffix.lower()} ({codec})"
        findings.append(Finding("container", "info", detail, str(video)))
    if codec in OLD_VIDEO_CODECS:
        findings.append(Finding("video-codec", "info", f"video is {codec}", str(video)))
    elif codec not in EASY_VIDEO_CODECS:
        detail = f"unusual video codec {codec or 'unknown'} — may not play on every device"
        findings.append(Finding("video-codec", "review", detail, str(video)))
    elif codec == "h264" and "10" in pictures[0].pix_fmt:
        detail = "10-bit h264 (Hi10P) — no hardware decoder handles it"
        findings.append(Finding("video-codec", "review", detail, str(video)))
    return findings


def audio_findings(video: Path, streams: list[Stream]) -> list[Finding]:
    audio = [stream for stream in streams if stream.kind == "audio"]
    if not audio:
        return [Finding("no-audio", "fix", "no audio track", str(video))]
    findings: list[Finding] = []
    if len(audio) > 1 and any(stream.language in UNTAGGED for stream in audio):
        detail = "several audio tracks, some without a language tag"
        findings.append(Finding("untagged-audio", "review", detail, str(video)))
    default = effective_default(audio)
    preferred = preferred_audio(audio)
    if DUB_FIRST and preferred and default and default.language != preferred.language:
        detail = f"'{preferred.language}' audio exists but playback starts on '{default.language or 'und'}'"
        findings.append(Finding("default-audio", "review", detail, str(video)))
    return findings


def language_findings(video: Path, streams: list[Stream], *, has_sidecars: bool) -> list[Finding]:
    spoken = [stream for stream in streams if stream.kind in ("audio", "subtitle")]
    subtitles = [stream for stream in streams if stream.kind == "subtitle"]
    findings: list[Finding] = []
    if any(stream.language in UNTAGGED for stream in subtitles):
        detail = "subtitle track without a language tag"
        findings.append(Finding("untagged-subs", "review", detail, str(video)))
    wanted = {"audio": AUDIO_LANGUAGES, "subtitle": SUBTITLE_LANGUAGES}
    if has_sidecars or any(stream.language in wanted[stream.kind] for stream in spoken):
        return findings
    untagged = " (some tracks are untagged)" if any(s.language in UNTAGGED for s in spoken) else ""
    audio, subs = "/".join(AUDIO_LANGUAGES), "/".join(SUBTITLE_LANGUAGES)
    detail = f"no {audio} audio and no {subs} subtitles{untagged}"
    return [*findings, Finding("no-preferred-language", "info", detail, str(video))]


def structure_findings(files: list[Path]) -> list[Finding]:
    findings: list[Finding] = []
    folders = {parent.name.upper(): parent for file in files for parent in file.parents}
    if "VIDEO_TS" in folders:
        detail = "DVD folder structure (VIDEO_TS)"
        findings.append(Finding("dvd-structure", "fix", detail, str(folders["VIDEO_TS"])))
    if "BDMV" in folders:
        detail = "Blu-ray folder structure (BDMV)"
        findings.append(Finding("bluray-structure", "fix", detail, str(folders["BDMV"])))
    findings.extend(
        Finding("disc-image", "fix", "disc image, not a video file", str(file))
        for file in files
        if file.suffix.lower() in DISC_IMAGE_EXTS
    )
    return findings


def sidecar_findings(files: list[Path]) -> list[Finding]:
    findings: list[Finding] = []
    groups = (("sidecar-subs", SUBTITLE_EXTS, "subtitle"), ("sidecar-audio", AUDIO_EXTS, "audio"))
    for code, extensions, noun in groups:
        loose = [file for file in files if file.suffix.lower() in extensions and not is_junk(file)]
        if loose:
            shown = loose[:LOOSE_NAMES_SHOWN]
            names = ", ".join(file.name for file in shown) + (" …" if len(loose) > len(shown) else "")
            detail = f"{len(loose)} loose {noun} file(s) not muxed in: {names}"
            findings.append(Finding(code, "fix", detail, str(loose[0].parent)))
    return findings


def stub_findings(files: list[Path]) -> list[Finding]:
    stubs = [file for file in files if is_stub(file)]
    if not stubs:
        return []
    detail = f"{len(stubs)} .part file(s) the finished torrent skipped"
    return [Finding("part-leftovers", "info", detail, str(stubs[0]))]


def junk_findings(files: list[Path]) -> list[Finding]:
    junk = [file for file in files if is_junk(file)]
    if not junk:
        return []
    return [Finding("junk", "info", f"{len(junk)} macOS/Samba leftover file(s)", str(junk[0]))]


def in_extras_folder(video: Path, item: Path) -> bool:
    if video == item:
        return False
    folders = {part.lower() for part in video.relative_to(item).parts[:-1]}
    return bool(folders & (LOOSE_EXTRAS_DIRS | JELLYFIN_EXTRAS_DIRS))


def misplaced_findings(path: Path, kind: str, videos: list[Path]) -> list[Finding]:
    main = [video for video in videos if not in_extras_folder(video, path)]
    numbered = [video for video in main if EPISODE_PATTERN.search(video.name)]
    season_named = bool(SEASON_IN_NAME.search(path.name))
    if kind == "movie" and (numbered or len(main) >= SERIES_SIZED):
        detail = f"a series in Movies — {len(main)} episode-like video files in one folder"
        return [Finding("misplaced", "fix", detail, str(path))]
    if kind == "movie" and season_named:
        detail = "named like a season but sits in Movies"
        return [Finding("misplaced", "review", detail, str(path))]
    if kind == "show" and len(videos) == 1 and not numbered and not season_named:
        detail = "a single unnumbered video in TV_Shows — looks like a film"
        return [Finding("misplaced", "review", detail, str(path))]
    return []


def naming_findings(path: Path, kind: str, videos: list[Path]) -> list[Finding]:
    misplaced = misplaced_findings(path, kind, videos)
    if misplaced or kind == "movie":
        return misplaced
    findings: list[Finding] = []
    if SEASON_IN_NAME.search(path.name):
        detail = "top-level folder is named after one season, not the show"
        findings.append(Finding("season-as-series", "info", detail, str(path)))
    for video in videos:
        folders = {part.lower() for part in video.relative_to(path).parts[:-1]}
        if folders & LOOSE_EXTRAS_DIRS:
            detail = "extras folder Jellyfin does not recognise — its files scan as episodes"
            findings.append(Finding("extras-folder", "review", detail, str(video.parent)))
        elif not folders & JELLYFIN_EXTRAS_DIRS and not EPISODE_PATTERN.search(video.name):
            detail = "episode file with no SxxEyy number"
            findings.append(Finding("episode-unparsed", "fix", detail, str(video)))
    return findings


def jellyfin_findings(path: Path, known: list[JellyfinEntry]) -> tuple[str, list[Finding]]:
    mine = [entry for entry in known if entry.path == path or path in entry.path.parents]
    if not mine:
        detail = "not in the Jellyfin index — not scanned yet, or Jellyfin cannot read it"
        return "not indexed", [Finding("jellyfin-missing", "review", detail, str(path))]
    findings: list[Finding] = []
    for entry in mine:
        twins = [
            other.path.name
            for other in known
            if entry.kind == "Series" and other.kind == "Series"
            if other.tmdb and other.tmdb == entry.tmdb and other.path != entry.path
        ]
        if not entry.tmdb:
            detail = f"Jellyfin calls it '{entry.name}' and found no TMDB match"
            findings.append(Finding("jellyfin-unmatched", "fix", detail, str(entry.path)))
        if twins:
            detail = f"same show (tmdb:{entry.tmdb}) is split across folders: {', '.join(twins)}"
            findings.append(Finding("series-split", "fix", detail, str(entry.path)))
        if entry.kind == "Series" and entry.child_count == 0:
            detail = "Jellyfin series record has no seasons"
            findings.append(Finding("series-empty", "fix", detail, str(entry.path)))
    return " | ".join(entry.label for entry in mine[:3]), findings


def merged(findings: list[Finding]) -> list[Finding]:
    groups: dict[tuple[str, str, str], Finding] = {}
    for finding in findings:
        key = (finding.code, finding.severity, finding.detail)
        if key in groups:
            groups[key].count += 1
        else:
            groups[key] = finding
    return list(groups.values())


def torrents_of(path: Path, torrents: list[Torrent]) -> list[Torrent]:
    path = path.with_suffix("") if path.suffix == ".part" else path
    return [
        torrent
        for torrent in torrents
        if torrent.path == path or path in torrent.path.parents or torrent.path in path.parents
    ]


def torrent_label(path: Path, torrents: list[Torrent]) -> str:
    return ", ".join(f"#{torrent.id}" for torrent in torrents_of(path, torrents))


def partial_download(torrent: str) -> Finding:
    if torrent:
        return Finding("incomplete", "info", "still downloading — leave it alone")
    return Finding("incomplete", "review", "partial download that no torrent owns any more")


def download_state(path: Path, files: list[Path], context: Context) -> Finding | None:
    owners = torrents_of(path, context.torrents)
    if any(not torrent.done for torrent in owners):
        return partial_download(torrent_label(path, owners))
    if not any(is_stub(file) for file in files):
        return None
    if not context.transmission:
        return partial_download(torrent_label(path, owners))
    if not any(is_video(file) and not is_junk(file) for file in files):
        return Finding("incomplete", "review", "partial download that no torrent is finishing")
    return None


def audit_item(path: Path, context: Context) -> Item:
    kind = "show" if path.is_relative_to(SHOWS) else "movie"
    item = Item(path=str(path), kind=kind, torrent=torrent_label(path, context.torrents))
    if not path.exists():
        item.findings = [Finding("missing", "review", "no such path in the library")]
        return item
    files = item_files(path)
    unfinished = download_state(path, files, context)
    if unfinished is not None:
        item.findings = [unfinished]
        return item
    videos = [file for file in files if is_video(file) and not is_junk(file)]
    item.videos = len(videos)
    findings = structure_findings(files) + sidecar_findings(files) + junk_findings(files) + stub_findings(files)
    has_sidecars = any(finding.code.startswith("sidecar") for finding in findings)
    with ThreadPoolExecutor(max_workers=4) as pool:
        for video, streams in zip(videos, pool.map(probe, videos), strict=True):
            findings += video_findings(video, streams) + audio_findings(video, streams)
            findings += language_findings(video, streams, has_sidecars=has_sidecars)
    if not videos and not findings:
        findings.append(Finding("no-video", "review", "no video file found", str(path)))
    findings += naming_findings(path, kind, videos)
    if context.jellyfin is not None:
        item.jellyfin, identity = jellyfin_findings(path, context.jellyfin)
        findings += identity
    item.findings = merged(findings)
    return item


def on_host(container_path: Path) -> Path:
    return LIBRARY_ROOT / container_path.relative_to(CONTAINER_MEDIA_ROOT)


def jellyfin_key() -> str:
    if key := stack_value("JELLYFIN_API_KEY"):
        return key
    return JELLYFIN_KEY_FILE.read_text().strip() if JELLYFIN_KEY_FILE.exists() else ""


def fetch_jellyfin() -> list[JellyfinEntry]:
    query = urllib.parse.urlencode(
        {
            "recursive": "true",
            "includeItemTypes": "Movie,Series",
            "fields": "Path,ProviderIds,ChildCount,ProductionYear",
        }
    )
    request = urllib.request.Request(  # noqa: S310
        f"{JELLYFIN_URL}/Items?{query}",
        headers={"Authorization": f'MediaBrowser Token="{jellyfin_key()}"'},
    )
    with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
        raw_items = json.load(response).get("Items", [])
    return [
        JellyfinEntry(
            kind=raw.get("Type", ""),
            name=raw.get("Name", ""),
            year=raw.get("ProductionYear"),
            tmdb=raw.get("ProviderIds", {}).get("Tmdb", ""),
            path=on_host(Path(raw["Path"])),
            child_count=raw.get("ChildCount"),
        )
        for raw in raw_items
        if Path(raw.get("Path", "")).is_relative_to(CONTAINER_MEDIA_ROOT)
    ]


def transmission_rpc(method: str, arguments: dict[str, Any]) -> dict[str, Any]:
    payload = json.dumps({"method": method, "arguments": arguments}).encode()
    session_id = ""
    for _ in range(2):
        request = urllib.request.Request(  # noqa: S310
            TRANSMISSION_RPC, data=payload, headers={SESSION_HEADER: session_id}
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code != HTTPStatus.CONFLICT:
                raise
            session_id = error.headers.get(SESSION_HEADER, "")
    raise RuntimeError("transmission session handshake failed")


def fetch_torrents() -> list[Torrent]:
    reply = transmission_rpc("torrent-get", {"fields": ["id", "name", "downloadDir", "percentDone"]})
    return [
        Torrent(
            id=raw["id"],
            path=on_host(Path(raw["downloadDir"]) / raw["name"]),
            done=raw["percentDone"] >= 1,
        )
        for raw in reply["arguments"]["torrents"]
        if Path(raw["downloadDir"]).is_relative_to(CONTAINER_MEDIA_ROOT)
    ]


def load_context() -> Context:
    context = Context()
    try:
        context.torrents = fetch_torrents()
        context.transmission = True
    except (OSError, RuntimeError, KeyError) as error:
        context.notes.append(f"transmission unavailable ({error}) — seeding status unknown")
    try:
        context.jellyfin = fetch_jellyfin()
    except (OSError, ValueError) as error:
        context.notes.append(f"jellyfin unavailable ({error}) — identity checks skipped")
    return context


def example(finding_path: str, item_path: str) -> str:
    if finding_path in ("", item_path):
        return ""
    return f"\n           e.g. {finding_path.removeprefix(item_path + '/')}"


def render(items: list[Item], notes: list[str], *, show_clean: bool) -> str:
    lines = [f"note: {note}" for note in notes]
    for item in items:
        if not item.findings and not show_clean:
            continue
        facts = [item.kind, f"{item.videos} video(s)"]
        facts += [f"torrent {item.torrent}"] if item.torrent else ["not seeded"]
        facts += [f"jellyfin: {item.jellyfin}"] if item.jellyfin else []
        lines.append(f"\n{item.path}\n  [{' · '.join(facts)}]")
        for finding in item.findings:
            times = f" ×{finding.count}" if finding.count > 1 else ""  # noqa: RUF001
            where = example(finding.path, item.path)
            lines.append(f"  {finding.severity:<6} {finding.code}{times}: {finding.detail}{where}")
    flagged = sum(1 for item in items if item.findings)
    lines.append(f"\n{len(items)} item(s) checked, {flagged} with findings")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("paths", nargs="*", type=Path)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--all", action="store_true")
    args = parser.parse_args()
    context = load_context()
    targets = [path.resolve() for path in args.paths]
    items = [audit_item(path, context) for path in library_items(targets)]
    if args.json:
        print(
            json.dumps(
                {"notes": context.notes, "items": [asdict(item) for item in items]},
                ensure_ascii=False,
            )
        )
    else:
        print(render(items, context.notes, show_clean=args.all))


if __name__ == "__main__":
    main()
