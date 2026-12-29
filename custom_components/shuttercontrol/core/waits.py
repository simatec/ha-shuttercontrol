"""Drives that were decided earlier and still wait must not override what has happened in the meantime.

Every command and every event that decides about a shutter leaves a mark with a growing number in its row. A wait
(pause between the shutters, delay after a window was opened, ventilation height, sun protection) remembers the number
at its start and asks afterwards whether the shutter has got a newer mark. The marks only live in memory.
"""

from __future__ import annotations

from itertools import count
from typing import Final

from . import reasons
from .host import Host
from .types import ShutterSettings

ALARM: Final = "alarm"
PERSON: Final = "person"
BUTTON: Final = "button"
WINDOW: Final = "window"
SCHEDULE: Final = "schedule"
SUN: Final = "sun"
PAUSE: Final = "pause"
KINDS: Final = frozenset((ALARM, PERSON, BUTTON, WINDOW, SCHEDULE, SUN, PAUSE))

_KINDS: Final = {
    reasons.LATE_CLOSING: SCHEDULE,
    reasons.SUN_START: SUN,
    reasons.SUN_END: SUN,
    reasons.HEAT: SUN,
    reasons.WINDOW_OPEN: WINDOW,
    reasons.WINDOW_CLOSED: WINDOW,
    reasons.VENTILATION: WINDOW,
    reasons.ALARM_WIND: ALARM,
    reasons.ALARM_RAIN: ALARM,
    reasons.ALARM_FROST: ALARM,
    reasons.ALARM_FIRE: ALARM,
    reasons.ALARM_END: ALARM,
    reasons.BUTTON: BUTTON,
}

_numbers = count(1)


def start_wait() -> int:
    """Number of a wait that starts now, for is_void()."""
    return next(_numbers)


def mark(row: ShutterSettings, kind: str) -> None:
    """Something has been decided about the shutter: older waits have to notice it."""
    row.marks = {**row.marks, kind: next(_numbers)}


def mark_drive(row: ShutterSettings, reason: str) -> None:
    """Mark a drive of the automatic. All reasons without an own kind are drives by the schedule."""
    mark(row, _KINDS.get(reason, SCHEDULE))


def is_void(row: ShutterSettings, wait: int, *kinds: str) -> bool:
    """Check whether something newer than the wait has happened. Without `kinds` everything counts."""
    return any(number > wait for kind, number in row.marks.items() if not kinds or kind in kinds)


def is_void_for_schedule(row: ShutterSettings, wait: int) -> bool:
    """A person decided about the shutter while the drive waited for the other shutters.

    Alarm, window and pause are read again directly before the drive. The sun protection has a lower priority.
    """
    return is_void(row, wait, PERSON, BUTTON)


def cancel_sun_start(adapter: Host, row: ShutterSettings) -> None:
    """The delay before the start of the sun protection (sunProtectStartDely) begins again."""
    timer, row.sun_start_delay, row.sun_start_stage = row.sun_start_delay, None, None
    if timer is not None and timer != "0":
        adapter.clear_timeout(timer)
