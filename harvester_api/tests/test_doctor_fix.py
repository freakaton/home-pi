import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import audit
import fix
import pytest

from harvester_api.domain.languages import BY_CODE
from harvester_api.features.library.models import BASIC_FIXES, WARNING_CODES, Report

JAPANESE_FIRST = [
    audit.Stream("video", "h264", "", "", default=True, pix_fmt="yuv420p"),
    audit.Stream("audio", "aac", "jpn", "", default=True, pix_fmt=""),
    audit.Stream("audio", "ac3", "rus", "Дубляж", default=False, pix_fmt=""),
]
RUSSIAN_FIRST = [
    audit.Stream("video", "h264", "", "", default=True, pix_fmt="yuv420p"),
    audit.Stream("audio", "ac3", "rus", "Дубляж", default=True, pix_fmt=""),
]


@pytest.fixture(autouse=True)
def russian_dub_first(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(audit, "AUDIO_LANGUAGES", ["rus", "eng"])
    monkeypatch.setattr(audit, "SUBTITLE_LANGUAGES", ["rus"])
    monkeypatch.setattr(audit, "DUB_FIRST", True)


@pytest.fixture
def library(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(audit, "MOVIES", tmp_path / "Movies")
    monkeypatch.setattr(audit, "SHOWS", tmp_path / "TV_Shows")
    (tmp_path / "Movies").mkdir()
    (tmp_path / "TV_Shows").mkdir()
    return tmp_path


@pytest.fixture
def streams(monkeypatch: pytest.MonkeyPatch) -> dict[str, list[audit.Stream]]:
    by_name: dict[str, list[audit.Stream]] = {}

    def probe(video: Path) -> list[audit.Stream]:
        return by_name.get(video.name, RUSSIAN_FIRST)

    monkeypatch.setattr(audit, "probe", probe)
    return by_name


def touch(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch()
    return path


def test_the_audit_reads_the_same_language_codes_as_the_app() -> None:
    assert {code: language.code for code, language in BY_CODE.items()} == audit.LANGUAGE_CODES


def test_the_page_and_the_scripts_agree_on_what_needs_no_ai() -> None:
    assert fix.BASIC_FIXES == BASIC_FIXES
    assert fix.WARNING_CODES == WARNING_CODES


def test_an_unusual_codec_is_a_warning_and_not_work_for_the_ai_doctor(
    library: Path, streams: dict[str, list[audit.Stream]]
) -> None:
    film = touch(library / "Movies" / "Charade (1963).mkv")
    streams[film.name] = [audit.Stream("video", "av1", "", "", default=True, pix_fmt="yuv420p"), *RUSSIAN_FIRST[1:]]
    report = fix.repair(film, audit.Context())
    assert report.warnings == ["unusual video codec av1 — may not play on every device."]
    assert (report.outcome, report.left_alone, report.summary) == ("unchanged", [], "Nothing to fix.")


def test_the_preferred_track_becomes_the_only_default() -> None:
    command = fix.default_audio_command(Path("film.mkv"), JAPANESE_FIRST)
    assert command == [
        "mkvpropedit", "film.mkv",
        "--edit", "track:a1", "--set", "flag-default=0",
        "--edit", "track:a2", "--set", "flag-default=1",
    ]  # fmt: skip


@pytest.mark.parametrize("streams", [RUSSIAN_FIRST, JAPANESE_FIRST[:2], []])
def test_nothing_to_change_without_a_preferred_track_to_switch_to(streams: list[audit.Stream]) -> None:
    assert fix.default_audio_command(Path("film.mkv"), streams) is None


def test_the_most_preferred_language_the_file_has_wins() -> None:
    english_and_russian = [
        audit.Stream("audio", "aac", "eng", "", default=True, pix_fmt=""),
        audit.Stream("audio", "ac3", "rus", "", default=False, pix_fmt=""),
    ]
    assert audit.preferred_audio(english_and_russian) == english_and_russian[1]
    assert audit.preferred_audio(JAPANESE_FIRST[1:2]) is None


def test_playback_on_a_less_preferred_language_is_flagged_in_dub_mode() -> None:
    findings = audit.audio_findings(Path("film.mkv"), JAPANESE_FIRST)
    assert [(finding.code, finding.detail) for finding in findings] == [
        ("default-audio", "'rus' audio exists but playback starts on 'jpn'")
    ]


def test_the_original_audio_is_left_alone_in_original_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(audit, "DUB_FIRST", False)
    assert audit.audio_findings(Path("film.mkv"), JAPANESE_FIRST) == []


def test_both_iso_639_2_codes_of_a_language_match(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(audit, "AUDIO_LANGUAGES", audit.languages("deu, eng"))
    german = audit.Stream("audio", "ac3", audit.language_code("GER"), "", default=False, pix_fmt="")
    english = audit.Stream("audio", "aac", "eng", "", default=True, pix_fmt="")
    assert audit.preferred_audio([english, german]) == german


@pytest.mark.parametrize(
    ("tracks", "flagged"),
    [
        ([("audio", "jpn"), ("subtitle", "eng")], True),
        ([("audio", "eng"), ("subtitle", "jpn")], False),
        ([("audio", "jpn"), ("subtitle", "rus")], False),
        ([("audio", "rus"), ("subtitle", "")], False),
    ],
)
def test_an_item_with_nothing_in_the_preferred_languages_is_noted(
    tracks: list[tuple[str, str]], *, flagged: bool
) -> None:
    streams = [audit.Stream(kind, "", language, "", default=False, pix_fmt="") for kind, language in tracks]
    findings = audit.language_findings(Path("film.mkv"), streams, has_sidecars=False)
    assert ("no-preferred-language" in [finding.code for finding in findings]) is flagged


@pytest.mark.usefixtures("streams")
def test_a_series_in_movies_moves_to_tv_shows(library: Path) -> None:
    item = library / "Movies" / "Show.S01.1080p"
    for episode in range(1, 5):
        touch(item / f"Show.S01E0{episode}.mkv")
    report = fix.repair(item, audit.Context())
    assert not item.exists()
    assert (library / "TV_Shows" / "Show.S01.1080p" / "Show.S01E01.mkv").exists()
    assert (report.outcome, report.title, report.path) == ("fixed", "Show.S01.1080p", "TV_Shows/Show.S01.1080p")
    assert report.did == ["Moved the series from Movies to TV_Shows."]


@pytest.mark.usefixtures("streams")
def test_a_series_stays_put_when_tv_shows_has_that_folder_already(library: Path) -> None:
    item = library / "Movies" / "Show.S01.1080p"
    for episode in range(1, 5):
        touch(item / f"Show.S01E0{episode}.mkv")
    (library / "TV_Shows" / "Show.S01.1080p").mkdir()
    report = fix.repair(item, audit.Context())
    assert item.exists()
    assert report.outcome == "unchanged"
    assert report.left_alone == ["TV_Shows already has Show.S01.1080p, so the series stays in Movies."]


@pytest.mark.usefixtures("streams")
def test_a_film_collection_in_movies_is_left_for_the_ai_doctor(library: Path) -> None:
    item = library / "Movies" / "Silent Classics"
    for title in ("Nosferatu", "Metropolis", "Faust", "Sunrise"):
        touch(item / f"{title}.mkv")
    report = fix.repair(item, audit.Context())
    assert item.exists()
    assert report.outcome == "unchanged"
    assert "needs the AI doctor" in report.left_alone[0]


@pytest.mark.usefixtures("streams")
def test_a_lone_episode_file_is_not_dropped_into_tv_shows_without_a_show_folder(library: Path) -> None:
    episode = touch(library / "Movies" / "Show.S01E01.mkv")
    report = fix.repair(episode, audit.Context())
    assert episode.exists()
    assert report.outcome == "unchanged"


@pytest.mark.usefixtures("streams")
def test_an_error_on_the_disk_ends_up_in_the_report(library: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    show = library / "TV_Shows" / "Show (2001)"
    touch(show / "Season 01" / "Show S01E01.mkv")
    touch(show / "Bonus" / "Making of.mkv")

    def read_only(self: Path, _target: Path) -> Path:
        raise PermissionError(13, "Permission denied", str(self))

    monkeypatch.setattr(Path, "rename", read_only)
    report = fix.repair(show, audit.Context())
    assert report.outcome == "unchanged"
    assert report.error == f"Stopped while renaming the extras folder: [Errno 13] Permission denied: '{show / 'Bonus'}'"


@pytest.mark.usefixtures("streams")
def test_a_loose_extras_folder_is_renamed_so_it_stops_scanning_as_episodes(library: Path) -> None:
    show = library / "TV_Shows" / "Show (2001)"
    touch(show / "Season 01" / "Show S01E01.mkv")
    touch(show / "Bonus" / "Making of.mkv")
    report = fix.repair(show, audit.Context())
    assert (show / "extras" / "Making of.mkv").exists()
    assert report.outcome == "fixed"


@pytest.mark.usefixtures("streams")
def test_an_extras_folder_is_not_renamed_over_an_existing_one(library: Path) -> None:
    show = library / "TV_Shows" / "Show (2001)"
    touch(show / "Season 01" / "Show S01E01.mkv")
    touch(show / "Bonus" / "Making of.mkv")
    (show / "extras").mkdir()
    report = fix.repair(show, audit.Context())
    assert (show / "Bonus" / "Making of.mkv").exists()
    assert report.outcome == "unchanged"


def test_the_default_audio_is_switched_in_place(
    library: Path, streams: dict[str, list[audit.Stream]], monkeypatch: pytest.MonkeyPatch
) -> None:
    film = touch(library / "Movies" / "Charade (1963).mkv")
    streams[film.name] = JAPANESE_FIRST
    edits: list[list[str]] = []

    def mkvpropedit(command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        edits.append(command)
        streams[film.name] = RUSSIAN_FIRST
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(fix.subprocess, "run", mkvpropedit)
    report = fix.repair(film, audit.Context())
    assert [command[:2] for command in edits] == [["mkvpropedit", str(film)]]
    assert report.outcome == "fixed"
    assert report.did == ["Charade (1963).mkv now starts with the 'rus' audio track."]


def test_a_failed_track_edit_is_reported_not_hidden(
    library: Path, streams: dict[str, list[audit.Stream]], monkeypatch: pytest.MonkeyPatch
) -> None:
    film = touch(library / "Movies" / "Charade (1963).mkv")
    streams[film.name] = JAPANESE_FIRST

    def failing(command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        said = "The file is being analyzed.\nError: The file could not be opened for writing.\n"
        return subprocess.CompletedProcess(command, 2, stdout=said, stderr="")

    monkeypatch.setattr(fix.subprocess, "run", failing)
    report = fix.repair(film, audit.Context())
    assert report.outcome == "unchanged"
    assert report.error == f"mkvpropedit failed on {film}: Error: The file could not be opened for writing."


def test_a_silent_failure_still_names_the_exit_code(
    library: Path, streams: dict[str, list[audit.Stream]], monkeypatch: pytest.MonkeyPatch
) -> None:
    films = [touch(library / "Movies" / "Film" / f"part{n}.mkv") for n in (1, 2)]
    for film in films:
        streams[film.name] = JAPANESE_FIRST

    def failing(command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(command, 2, stdout="", stderr="")

    monkeypatch.setattr(fix.subprocess, "run", failing)
    report = fix.repair(library / "Movies" / "Film", audit.Context())
    assert report.error == "\n".join(f"mkvpropedit failed on {film}: exit 2" for film in films)


@pytest.mark.parametrize(
    ("codec", "pix_fmt", "severity"),
    [
        ("h264", "yuv420p", None),
        ("mpeg4", "yuv420p", "info"),
        ("av1", "yuv420p10le", "review"),
        ("h264", "yuv420p10le", "review"),
    ],
)
def test_only_codecs_that_may_not_play_are_shown_as_a_warning(codec: str, pix_fmt: str, severity: str | None) -> None:
    streams = [audit.Stream("video", codec, "", "", default=True, pix_fmt=pix_fmt)]
    found = audit.video_findings(Path("film.mkv"), streams)
    assert [finding.severity for finding in found] == ([severity] if severity else [])


def test_only_mkv_files_get_their_tracks_edited(library: Path, streams: dict[str, list[audit.Stream]]) -> None:
    film = touch(library / "Movies" / "Charade (1963).mp4")
    streams[film.name] = JAPANESE_FIRST
    report = fix.repair(film, audit.Context())
    assert report.outcome == "unchanged"
    assert "is not an MKV file" in report.left_alone[0]


@pytest.mark.usefixtures("streams")
def test_what_needs_judgment_is_left_for_the_ai_doctor(library: Path) -> None:
    film = library / "Movies" / "His Girl Friday (1940)"
    touch(film / "film.mkv")
    touch(film / "film.rus.srt")
    junk = touch(film / ".DS_Store")
    report = fix.repair(film, audit.Context())
    assert not junk.exists()
    assert (film / "film.rus.srt").exists()
    assert report.outcome == "partly_fixed"
    assert report.left_alone == ["1 loose subtitle file(s) not muxed in: film.rus.srt: needs the AI doctor."]
    assert report.summary == "Fixed what the basic doctor can; the rest needs the AI doctor."


@pytest.mark.usefixtures("streams")
def test_nothing_basic_to_do_says_so(library: Path) -> None:
    film = library / "Movies" / "His Girl Friday (1940)"
    touch(film / "film.mkv")
    touch(film / "film.rus.srt")
    report = fix.repair(film, audit.Context())
    assert (report.outcome, report.did) == ("unchanged", [])
    assert report.summary == "Nothing changed; what is left is listed below."


@pytest.mark.usefixtures("streams")
def test_a_clean_item_needs_nothing(library: Path) -> None:
    report = fix.repair(touch(library / "Movies" / "Nosferatu (1922).mkv"), audit.Context())
    assert (report.outcome, report.summary) == ("unchanged", "Nothing to fix.")


@pytest.mark.usefixtures("streams")
def test_a_download_still_in_progress_is_not_touched(library: Path) -> None:
    item = library / "Movies" / "Show.S01.1080p"
    for episode in range(1, 5):
        touch(item / f"Show.S01E0{episode}.mkv")
    touch(item / "Show.S01E05.mkv.part")
    report = fix.repair(item, audit.Context())
    assert item.exists()
    assert report.left_alone == ["It is still downloading or no longer there."]


def archive_like_item(library: Path) -> Path:
    item = library / "Movies" / "The Great Train Robbery (1903)"
    touch(item / "The Great Train Robbery (1903).mkv")
    touch(item / "film_meta.xml.part")
    touch(item / "__ia_thumb.jpg.part")
    return item


@pytest.mark.usefixtures("streams")
def test_part_files_a_finished_torrent_skipped_are_leftovers_and_not_a_download(library: Path) -> None:
    item = archive_like_item(library)
    context = audit.Context(torrents=[audit.Torrent(id=1, path=item, done=True)], transmission=True)

    findings = audit.audit_item(item, context).findings

    assert [(finding.code, finding.severity) for finding in findings] == [("part-leftovers", "info")]


@pytest.mark.usefixtures("streams")
def test_the_doctor_deletes_part_files_left_by_a_removed_torrent(library: Path) -> None:
    item = archive_like_item(library)

    report = fix.repair(item, audit.Context(transmission=True))

    assert sorted(file.name for file in item.iterdir()) == ["The Great Train Robbery (1903).mkv"]
    assert report.did == ["Deleted 2 .part file(s) of parts the torrent skipped."]
    assert report.left_alone == []


@pytest.mark.usefixtures("streams")
def test_an_unfinished_torrent_keeps_its_item_downloading(library: Path) -> None:
    item = archive_like_item(library)
    context = audit.Context(torrents=[audit.Torrent(id=1, path=item, done=False)], transmission=True)

    report = fix.repair(item, context)

    assert (item / "film_meta.xml.part").exists()
    assert report.left_alone == ["It is still downloading or no longer there."]


@pytest.mark.usefixtures("streams")
def test_part_files_with_no_complete_video_are_a_partial_download(library: Path) -> None:
    item = library / "Movies" / "Metropolis (1927)"
    touch(item / "Metropolis (1927).mkv.part")

    findings = audit.audit_item(item, audit.Context(transmission=True)).findings

    assert [(finding.code, finding.severity) for finding in findings] == [("incomplete", "review")]


def test_only_a_context_read_from_transmission_lets_leftovers_go(monkeypatch: pytest.MonkeyPatch) -> None:
    def unreachable() -> list[audit.Torrent]:
        raise OSError("connection refused")

    monkeypatch.setattr(audit, "fetch_jellyfin", list)
    monkeypatch.setattr(audit, "fetch_torrents", list)
    assert audit.load_context().transmission
    monkeypatch.setattr(audit, "fetch_torrents", unreachable)
    assert not audit.load_context().transmission


def test_finished_torrents_of_the_item_are_removed_and_their_data_kept(
    library: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    film = library / "Movies" / "Nosferatu (1922)"
    torrents = [
        audit.Torrent(id=1, path=film, done=True),
        audit.Torrent(id=2, path=library / "Movies" / "Metropolis (1927)", done=True),
        audit.Torrent(id=3, path=film / "extras", done=False),
    ]
    calls: list[tuple[str, dict[str, Any]]] = []

    def rpc(method: str, arguments: dict[str, Any]) -> dict[str, Any]:
        calls.append((method, arguments))
        return {"result": "success"}

    monkeypatch.setattr(audit, "fetch_torrents", lambda: torrents)
    monkeypatch.setattr(audit, "transmission_rpc", rpc)
    assert fix.drop_torrents(film) == ["Nosferatu (1922)"]
    assert calls == [("torrent-remove", {"ids": [1], "delete-local-data": False})]


def test_a_refused_removal_is_an_error(library: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    film = library / "Movies" / "Nosferatu (1922)"
    monkeypatch.setattr(audit, "fetch_torrents", lambda: [audit.Torrent(id=1, path=film, done=True)])

    def refusing(_method: str, _arguments: dict[str, Any]) -> dict[str, Any]:
        return {"result": "no such torrent"}

    monkeypatch.setattr(audit, "transmission_rpc", refusing)
    with pytest.raises(RuntimeError, match="no such torrent"):
        fix.drop_torrents(film)


@pytest.fixture
def dropped(tmp_path: Path) -> Path:
    names = tmp_path / "run.dropped"
    names.write_text("Nosferatu (1922)\n")
    return names


def test_dropped_torrents_are_added_to_the_report(tmp_path: Path, dropped: Path) -> None:
    output = tmp_path / "run.out"
    output.write_text(json.dumps({"result": "ok", "structured_output": {"torrents_dropped": ["Old"]}}))
    fix.note_dropped(output, dropped)
    assert json.loads(output.read_text())["structured_output"]["torrents_dropped"] == ["Old", "Nosferatu (1922)"]


@pytest.mark.parametrize("text", ["Killed", json.dumps({"result": "no report"})])
def test_output_without_a_report_is_left_as_it_is(tmp_path: Path, dropped: Path, text: str) -> None:
    output = tmp_path / "run.out"
    output.write_text(text)
    fix.note_dropped(output, dropped)
    assert output.read_text() == text


def test_the_worker_gets_a_report_the_health_page_can_read(tmp_path: Path) -> None:
    item = touch(tmp_path / "Movies" / "Empty Folder" / ".DS_Store").parent
    job = tmp_path / "job.json"
    job.write_text(json.dumps({"path": str(item)}))
    run = subprocess.run(  # noqa: S603
        [sys.executable, fix.__file__, "run", str(job)],
        capture_output=True, text=True, check=True, cwd=tmp_path, env={"MEDIA_ROOT": str(tmp_path)},
    )  # fmt: skip
    report = Report.model_validate(json.loads(run.stdout)["structured_output"])
    assert (report.outcome, report.title) == ("partly_fixed", "Empty Folder")
    assert report.did == ["Deleted 1 leftover macOS or Samba file(s)."]


def test_a_manual_audit_finds_the_jellyfin_key_the_app_stored(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    key_file = tmp_path / "jellyfin-api-key"
    key_file.write_text("stored-key\n")
    monkeypatch.delenv("JELLYFIN_API_KEY", raising=False)
    monkeypatch.setattr(audit, "ENV_FILE", tmp_path / ".env")
    monkeypatch.setattr(audit, "JELLYFIN_KEY_FILE", key_file)
    assert audit.jellyfin_key() == "stored-key"
