"""Drive to the position that applies now, after something has held the shutter back.

The end of a pause, of the sleep, of the lock of the closing and of the manual mode, and drives that were missed while
the integration was not running. What the schedule wants is in the row (due.py), everything else is checked like for a
drive of the schedule.
"""

from __future__ import annotations

from typing import Any, Final

from .areas import has_times
from .awning import publish_state
from .due import MOVED, forget_due, is_opening_due, manual_minutes, settle_due
from .js import is_enabled, js_str, parse_float
from .permission import LOCKED, PAUSE, SLEEP
from .reasons import LOCK_END, MANUAL_END, PAUSE_END, SLEEP_END
from .schedule import Closing, Opening, close_row, drive_delay, open_row
from .sun_protect import protection_applies
from .types import ShutterSettings
from .waits import start_wait

# lastAutoAction of these drives
OPENED: Final = "up_MakeUp"
CLOSED: Final = "Down_MakeUp"

_TEXTS: Final = {
    PAUSE_END: "End of the pause",
    SLEEP_END: "End of the sleep",
    LOCK_END: "End of the lock of the closing",
    MANUAL_END: "End of the manual mode",
}


async def drive_to_applicable(
    adapter: Any, rows: list[ShutterSettings], row: ShutterSettings, reason: str, wait: int
) -> None:
    """Drive to the position the schedule wants now. Without a known one the shutter stays where it is."""
    opening = is_opening_due(row)
    if opening is None:
        return
    text = _TEXTS.get(reason, "Make up for a missed drive")
    delay = drive_delay(adapter, "driveDelayUpAstro")
    if opening:
        sun = await protection_applies(adapter, rows, row)
        target = (parse_float(row["heightDownSun"]), "sunProtect") if sun else (parse_float(row["heightUp"]), "up")
        opened = Opening(
            auto_action=OPENED,
            text=text,
            text_free=text,
            stored=(f"{text} ", "the window has been closed"),
            stored_there=(f"{text} ", "is the value for up"),
            alarm=text,
            delay=delay,
            reason=reason,
        )
        await open_row(adapter, rows, row, opened, wait, target)
    else:
        closed = Closing(
            auto_action=CLOSED,
            text=text,
            text_free=text,
            stored=text,
            alarm=text,
            delay=delay,
            intermediate=row["dueAction"] == "middle",
            reason=reason,
        )
        await close_row(adapter, rows, row, closed, wait)


async def pause_ended(adapter: Any, rows: list[ShutterSettings], ended: list[ShutterSettings]) -> None:
    """The automatic of these shutters runs again."""
    wait = start_wait()
    for row in ended:
        if row["dueMissed"] == PAUSE and adapter.config["pauseCatchUp"] is True:
            await drive_to_applicable(adapter, rows, row, PAUSE_END, wait)
        elif row["dueMissed"] in (PAUSE, MOVED):
            settle_due(row)


async def sleep_ended(adapter: Any, rows: list[ShutterSettings], ended: list[ShutterSettings]) -> None:
    """Nobody sleeps any more: open the shutters whose opening came due in the meantime."""
    wait = start_wait()
    for row in ended:
        if row["dueMissed"] == SLEEP and is_opening_due(row):
            await drive_to_applicable(adapter, rows, row, SLEEP_END, wait)


async def lock_ended(adapter: Any, rows: list[ShutterSettings], ended: list[ShutterSettings]) -> None:
    """Nothing prevents the closing any more: close the shutters whose closing came due in the meantime."""
    wait = start_wait()
    for row in ended:
        if row["dueMissed"] == LOCKED and is_opening_due(row) is False:
            await drive_to_applicable(adapter, rows, row, LOCK_END, wait)


async def manual_ended(adapter: Any, rows: list[ShutterSettings], row: ShutterSettings) -> None:
    """The time of the manual mode (manualEnd) is over: the automatic takes over the shutter."""
    since, row["manualSince"] = row["manualSince"], None
    if since is None or not is_enabled(row):
        # something else has moved the shutter in the meantime
        return
    adapter.log.info(f"{js_str(row['shutterName'])}: manual mode ends after {js_str(manual_minutes(row))} minutes")
    for key in ("currentAction", "triggerAction", "alarmTriggerAction"):
        if row[key] == "Manu_Mode":
            row[key] = "none"
    await publish_state(adapter, row)
    decided = row["dueTime"] is not None and row["dueTime"] >= since
    if row.sun_return is not None and not decided:
        # the sun protection was the last decision of the automatic, its next check brings the shutter back
        row.sun_return = "due"
        return
    row.sun_return = None
    one_way = any(
        row[key] in ("off", "manual-only") or not has_times(adapter.config, row[key]) for key in ("typeUp", "typeDown")
    )
    if one_way and not decided:
        # The other drives are up to the person: nobody knows which of the two positions applies now, unless the
        # schedule wanted something during the manual mode
        return
    await drive_to_applicable(adapter, rows, row, MANUAL_END, start_wait())


def forget_unused(row: ShutterSettings, needed: bool) -> None:
    """Stored values of a function that was switched off."""
    if not needed:
        forget_due(row)
    if row["manualSince"] is not None and not manual_minutes(row):
        row["manualSince"] = None
    if not manual_minutes(row):
        row.sun_return = None
