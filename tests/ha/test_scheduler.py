"""Tests of the scheduler."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from custom_components.shuttercontrol.scheduler import CronTime

BERLIN = ZoneInfo("Europe/Berlin")


def run(cron: str, after: datetime) -> str:
    """Next execution as text."""
    time = CronTime.parse(cron)
    assert time is not None
    return time.next_after(after).strftime("%m-%d %H:%M:%S %z")


@pytest.mark.parametrize(
    ("cron", "after", "expected"),
    [
        ("30 7 * * *", (2026, 7, 1, 7, 29, 59), "07-01 07:30:00 +0200"),
        ("30 7 * * *", (2026, 7, 1, 7, 30, 0), "07-02 07:30:00 +0200"),
        ("5 0 0 * * *", (2026, 7, 1, 0, 0, 4), "07-01 00:00:05 +0200"),
        ("5 0 0 * * *", (2026, 12, 31, 12, 0, 0), "01-01 00:00:05 +0100"),
        ("*/5 * * * *", (2026, 7, 1, 7, 29, 59), "07-01 07:30:00 +0200"),
        ("*/5 * * * *", (2026, 7, 1, 7, 30, 0), "07-01 07:35:00 +0200"),
        ("*/5 * * * *", (2026, 7, 1, 23, 58, 0), "07-02 00:00:00 +0200"),
        ("07 05 * * *", (2026, 7, 1, 4, 0, 0), "07-01 05:07:00 +0200"),
        # 02:30 does not exist on 29.03.2026: one hour later, the next day at the normal time
        ("30 2 * * *", (2026, 3, 29, 0, 0, 0), "03-29 03:30:00 +0200"),
        ("30 2 * * *", (2026, 3, 29, 3, 30, 0), "03-30 02:30:00 +0200"),
        # 02:30 exists twice on 25.10.2026: only the first one counts
        ("30 2 * * *", (2026, 10, 25, 0, 0, 0), "10-25 02:30:00 +0200"),
        ("*/5 * * * *", (2026, 3, 29, 1, 58, 0), "03-29 03:00:00 +0200"),
    ],
)
def test_next_after(cron: str, after: tuple[int, ...], expected: str) -> None:
    """Next execution in local time."""
    assert run(cron, datetime(*after, tzinfo=BERLIN)) == expected


def test_repeated_hour() -> None:
    """A daily job runs once, a job of every hour in both hours."""
    first = datetime(2026, 10, 25, 2, 30, tzinfo=BERLIN)
    assert run("30 2 * * *", first) == "10-26 02:30:00 +0100"
    assert run("30 2 * * *", first.replace(minute=10, fold=1)) == "10-26 02:30:00 +0100"
    assert run("*/5 * * * *", first.replace(minute=58)) == "10-25 02:00:00 +0100"


@pytest.mark.parametrize(
    "cron",
    ["", "undefined undefined * * *", "NaN 5 * * *", "60 5 * * *", "5 24 * * *", "5 5 * *", "5 5 1 * *", "-1 5 * * *"],
)
def test_invalid(cron: str) -> None:
    """Invalid expressions are no jobs."""
    assert CronTime.parse(cron) is None
