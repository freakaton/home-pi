import pytest

from harvester_api.features.search.torrent_title import parse_torrent_title


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Metropolis 1927 2160p UHD BluRay", "2160p"),
        ("The.General.1926.1080p.WEB-DL", "1080p"),
        ("Some.Show.S01E01.720p", "720p"),
        ("Old.Movie.576i.PAL", "480p"),
        ("Classic.1968.DVDRip.XviD", "SD"),
        ("No Resolution Here", ""),
    ],
)
def test_resolution(title: str, expected: str) -> None:
    assert parse_torrent_title(title).resolution == expected


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Movie 2020 TrueHD Atmos 7.1", ["TrueHD", "Atmos", "7.1"]),
        ("Movie 2020 DTS-HD MA 5.1", ["DTS-HD", "5.1"]),
        ("Movie 2020 DDP5.1", ["EAC3", "5.1"]),
        ("Movie 2020 AC3 2.0", ["AC3", "2.0"]),
        ("Movie 2020 x264", []),
    ],
)
def test_audio_tracks(title: str, expected: list[str]) -> None:
    assert parse_torrent_title(title).audio_tracks == expected


def test_audio_tracks_are_ordered_by_quality() -> None:
    meta = parse_torrent_title("Movie AAC FLAC TrueHD DTS")
    assert meta.audio_tracks == ["TrueHD", "DTS", "FLAC", "AAC"]


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Movie 2020 VOSTFR", ["FR"]),
        ("Movie 2020 [RUS ENG subs]", ["RU", "EN"]),
        ("Movie 2020 1080p", []),
    ],
)
def test_subtitle_tracks(title: str, expected: list[str]) -> None:
    assert parse_torrent_title(title).subtitle_tracks == expected
