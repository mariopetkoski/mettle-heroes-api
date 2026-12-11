from datetime import datetime

import pytest

from heroes_api.bookings import overlaps


def at(hhmm):
    return datetime.fromisoformat(f"2026-09-14T{hhmm}")


@pytest.mark.parametrize(
    "other_start, other_end, expected",
    [
        ("10:00", "11:00", True),  # inside
        ("08:00", "13:00", True),  # surrounds
        ("11:00", "14:00", True),  # overlaps the end
        ("08:00", "10:00", True),  # overlaps the start
        ("09:00", "12:00", True),  # identical
        ("12:00", "15:00", False),  # touches the end
        ("06:00", "09:00", False),  # touches the start
        ("13:00", "14:00", False),  # after
        ("07:00", "08:00", False),  # before
    ],
)
def test_overlaps_against_a_nine_to_twelve_booking(other_start, other_end, expected):
    assert overlaps(at("09:00"), at("12:00"), at(other_start), at(other_end)) is expected
    assert overlaps(at(other_start), at(other_end), at("09:00"), at("12:00")) is expected
