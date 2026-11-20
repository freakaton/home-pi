from datetime import timedelta

import pytest

from harvester_api.web.templating import compact_number, short_duration


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (timedelta(seconds=42), "42s"),
        (timedelta(minutes=3, seconds=5), "3m 05s"),
        (timedelta(hours=2, minutes=7, seconds=59), "2h 07m"),
    ],
)
def test_short_duration_shows_the_two_largest_units(value: timedelta, text: str) -> None:
    assert short_duration(value) == text


@pytest.mark.parametrize(("value", "text"), [(999, "999"), (1_500, "1.5k"), (2_340_000, "2.3M")])
def test_compact_number(value: int, text: str) -> None:
    assert compact_number(value) == text
