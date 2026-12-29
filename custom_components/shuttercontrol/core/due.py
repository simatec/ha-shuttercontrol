"""What the schedule wants at the moment: the last opening or closing that came due for a shutter.

It is remembered in the row (dueAction, dueLevel, dueTime), but only while a function that needs it is switched on.
`dueMissed` tells why it was not carried out:

- "start": its turn has not come yet, or it came due while the integration was not running
- "manual", "sleep", "locked", "pause": blocked by the manual mode, a sleeping person, closeLockEntity or a pause
- "moved": a person moved the shutter during the pause, it stays there after the pause
"""

from __future__ import annotations

from typing import Any, Final

from .after_alarm import wanted_position
from .host import Host
from .js import loose_eq, parse_float, truthy
from .permission import MANUAL, PAUSE
from .types import ShutterSettings

DUE_FIELDS: Final = ("dueAction", "dueLevel", "dueTime", "dueMissed")
START: Final = "start"
MOVED: Final = "moved"

OPENING_ACTIONS: Final = ("up", "sunProtect")


def manual_minutes(row: ShutterSettings) -> int | float:
    """Minutes after which the manual mode ends, 0 = never."""
    value = parse_float(row["manualEnd"])
    return value if value > 0 else 0


def note_protection(row: ShutterSettings) -> None:
    """A person is about to take over the shutter: remember that the sun protection was running."""
    if row["dueMissed"] is not None and not is_opening_due(row):
        # a closing that was held back is newer than the sun protection
        return
    if manual_minutes(row) and (row.sun_return is not None or wanted_position(row)[1] == "sunProtect"):
        row.sun_return = "manual"


def needs_due(adapter: Host, row: ShutterSettings) -> bool:
    """A function that is switched on for the shutter has to know what the schedule wants."""
    config = adapter.config
    return (
        truthy(config["catchUp"])
        or truthy(config["pauseCatchUp"])
        or truthy(row["sleepEntity"])
        or truthy(row["closeLockEntity"])
        or loose_eq(row["manualHoldsUp"], True)
        or loose_eq(row["manualHoldsDown"], True)
        or manual_minutes(row) > 0
    )


def is_opening_due(row: ShutterSettings) -> bool | None:
    """True: the last one was an opening, False: a closing, None: not known."""
    return None if row["dueAction"] is None else row["dueAction"] in OPENING_ACTIONS


def note_due(
    adapter: Host, row: ShutterSettings, action: str, level: Any, missed: str | None, time: int | None = None
) -> None:
    """An opening or closing came due."""
    if not needs_due(adapter, row):
        return
    moved = row["dueMissed"] == MOVED and (missed == PAUSE or (missed == START and row.paused))
    row["dueAction"] = action
    row["dueLevel"] = level
    row["dueTime"] = adapter.now_ms() if time is None else time
    row["dueMissed"] = MOVED if moved else missed


def forget_due(row: ShutterSettings) -> None:
    """The schedule has no say in the position of the shutter any more."""
    for key in DUE_FIELDS:
        if row[key] is not None:
            row[key] = None


def settle_due(row: ShutterSettings) -> None:
    """The last drive of the schedule is done or no longer wanted."""
    if row["dueMissed"] is not None:
        row["dueMissed"] = None


def person_moved(row: ShutterSettings) -> None:
    """A person decided about the shutter (button or by hand)."""
    row.person_decided = True
    if row["dueMissed"] == PAUSE or row.paused:
        row["dueMissed"] = MOVED
    elif row["dueMissed"] != MANUAL:
        # nothing is made up for against the wish of the person. The end of the manual mode still needs the drive
        settle_due(row)


def note_missed(row: ShutterSettings, blocked: str, *, opening: bool) -> None:
    """The window released the shutter, but the drive that the schedule wants is not allowed now."""
    if is_opening_due(row) is opening and row["dueMissed"] != MOVED:
        row["dueMissed"] = blocked
