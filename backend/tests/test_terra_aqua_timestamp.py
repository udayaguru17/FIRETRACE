from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest

from scripts.terra_aqua_timestamp_utils import (
    absolute_time_difference_ns,
    nanoseconds_to_minutes,
    timestamps_to_nanoseconds,
)


def elapsed_minutes(start: datetime, end: datetime, unit: str = "ns") -> float:
    timestamps = pd.Series(pd.to_datetime([start, end], utc=True)).dt.as_unit(unit)
    timestamps_ns = timestamps_to_nanoseconds(timestamps)
    difference_ns = absolute_time_difference_ns(timestamps_ns[0], timestamps_ns[1])
    return float(nanoseconds_to_minutes(difference_ns))


def test_sixty_minute_difference():
    start = datetime(2019, 1, 1, tzinfo=timezone.utc)
    end = start + timedelta(minutes=60)

    assert elapsed_minutes(start, end) == 60


def test_16082_minute_difference():
    start = datetime(2018, 12, 31, 13, 53, tzinfo=timezone.utc)
    end = start + timedelta(minutes=16_082)

    assert elapsed_minutes(start, end) == 16_082


def test_microsecond_and_nanosecond_resolutions_are_equivalent():
    start = datetime(2019, 1, 1, tzinfo=timezone.utc)
    end = start + timedelta(minutes=60)

    microsecond_timestamps = pd.Series(
        pd.to_datetime([start, end], utc=True)
    ).dt.as_unit("us")
    nanosecond_timestamps = pd.Series(
        pd.to_datetime([start, end], utc=True)
    ).dt.as_unit("ns")

    microsecond_ns = timestamps_to_nanoseconds(microsecond_timestamps)
    nanosecond_ns = timestamps_to_nanoseconds(nanosecond_timestamps)

    assert microsecond_ns.tolist() == nanosecond_ns.tolist()
    assert float(
        nanoseconds_to_minutes(
            absolute_time_difference_ns(microsecond_ns[0], microsecond_ns[1])
        )
    ) == float(
        nanoseconds_to_minutes(
            absolute_time_difference_ns(nanosecond_ns[0], nanosecond_ns[1])
        )
    ) == 60


def test_negative_time_difference_uses_absolute_elapsed_minutes():
    start = datetime(2019, 1, 1, tzinfo=timezone.utc)
    end = start + timedelta(minutes=60)

    assert elapsed_minutes(start, end) == elapsed_minutes(end, start) == 60


@pytest.mark.parametrize(
    ("start", "end"),
    [
        (
            datetime(2019, 6, 30, 23, 30, tzinfo=timezone.utc),
            datetime(2019, 7, 1, 0, 30, tzinfo=timezone.utc),
        ),
        (
            datetime(2019, 12, 31, 23, 30, tzinfo=timezone.utc),
            datetime(2020, 1, 1, 0, 30, tzinfo=timezone.utc),
        ),
    ],
)
def test_midnight_and_year_boundary_differences(start, end):
    assert elapsed_minutes(start, end) == 60
