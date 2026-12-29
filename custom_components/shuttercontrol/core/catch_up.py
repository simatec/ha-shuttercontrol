"""Make up for what happened while the integration was not running (setting catchUp).

The last drive of the schedule that came due, and the end of an alarm. The drive of the schedule is the newer decision,
so it comes first: a shutter that it has moved does not return to the position before the alarm.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import timedelta
import re
from typing import Any, Final, NamedTuple

from .after_alarm import SCHEDULE as SCHEDULE_DECIDED, forget_decision, is_held
from .applies import drive_to_applicable
from .awning import ALARM_ACTIONS
from .due import START, is_opening_due, manual_minutes, note_due, note_protection, person_moved, settle_due
from .is_summer_time import check_in_summer_not_down
from .js import device_name, is_enabled, is_finite, js_str, loose_eq, parse_float, truthy
from .level import is_same_after_start, shutter_level
from .permission import LOCKED, OFF, PAUSE, SCHEDULE, SLEEP, why_blocked
from .reasons import CATCH_UP
from .schedule import drive_delay
from .shutter_alarm import alarm_entities, missed_alarm_end, waits_for_alarm_end
from .shutter_brightness_sensor import is_closed_for_the_night
from .shutter_down_late import late_row
from .types import ShutterSettings
from .waits import PERSON, is_void, mark, start_wait

# wait this long for the values of cover, window and alarms (milliseconds)
MAX_WAIT: Final = 300000
_STEP: Final = 5000
# values of dueMissed that are made up for
_OPEN: Final = (START, PAUSE, SLEEP, LOCKED)
_TIME = re.compile(r"([01]?\d|2[0-3]):([0-5]\d)")


class Times(NamedTuple):
    """Drive times of today: by typeUp and typeDown of the shutters."""

    up: dict[str, Any]
    down: dict[str, Any]


class _Event(NamedTuple):
    time: int
    action: str
    late: bool = False


def _last(adapter: Any, time: Any) -> int | None:
    """Last occurrence of a time of the day. The time of yesterday is taken as the one of today."""
    match = _TIME.fullmatch(time) if isinstance(time, str) else None
    if match is None:
        return None
    now = adapter.now()
    moment = now.replace(hour=int(match[1]), minute=int(match[2]), second=0, microsecond=0)
    if moment > now:
        moment -= timedelta(days=1)
    return int(moment.timestamp() * 1000)


def _is_intermediate(row: ShutterSettings) -> bool:
    """The shutter is at the intermediate position or will still be sent there.

    One that was moved since then has nothing to do with the end of the intermediate position.
    """
    return (
        "middle" in (row["currentAction"], row["triggerAction"])
        or (row["alarmTriggerAction"] == "middle" and waits_for_alarm_end(row))
        or (row["dueAction"] == "middle" and row["dueMissed"] is not None)
    )


def _has_no_go_time(row: ShutterSettings) -> bool:
    return row["typeUp"] not in ("sunrise", "goldenhour End", "lightsensor")


def _soon_after_a_drive(adapter: Any, row: ShutterSettings, event: _Event) -> bool:
    """An opening this short after the last drive of the schedule (noGoTime) would not have been carried out."""
    no_go = parse_float(adapter.config["noGoTime"])
    return (
        event.action == "up"
        and _has_no_go_time(row)
        and is_finite(no_go)
        and row["dueTime"] is not None
        and row["dueMissed"] is None
        and event.time < row["dueTime"] + no_go * 60000
    )


async def _events(adapter: Any, row: ShutterSettings, times: Times) -> list[_Event]:
    """Last drives of the schedule. Drives that would not have been carried out do not count."""
    config = adapter.config
    result: list[_Event] = []

    def add(time: Any, action: str, *, late: bool = False) -> None:
        moment = _last(adapter, time)
        if moment is not None:
            result.append(_Event(moment, action, late))

    device = device_name(row["shutterName"])
    if (switch := await adapter.get_state(f"shutters.autoUp.{device}")) is not None and switch.val is True:
        if row["typeUp"] != "lightsensor":
            add(times.up.get(row["typeUp"]), "up")
        elif is_closed_for_the_night(row):
            add(config["lightsensorUpMax"], "up")
    if (
        (switch := await adapter.get_state(f"shutters.autoDown.{device}")) is not None
        and switch.val is True
        and not truthy(await check_in_summer_not_down(adapter, row))
    ):
        down = times.down.get(row["typeDown"])
        add(down, "middle" if loose_eq(row["betweenPosition"], True) else "down")
        if _is_intermediate(row):
            add(config["betweenPositionTime"], "down")
    if truthy(config["LateAllDown"]) and row["LateDown"] is True:
        add(config["LateAllDownTime"], "down", late=True)
    return result


def _entities(adapter: Any, row: ShutterSettings) -> Iterable[str]:
    """Everything that decides about a drive."""
    yield row["name"]
    yield from alarm_entities(adapter, row)
    conditions = (row["pauseEntity"], row["sleepEntity"], row["closeLockEntity"])
    for entity_id in (row["triggerID"], adapter.config["pauseEntity"], *conditions):
        if entity_id:
            yield entity_id


async def catch_up(adapter: Any, rows: list[ShutterSettings], times: Times) -> None:
    """Drives and ends of alarms that were missed, and drives that were blocked before.

    By a pause, a sleeping person or closeLockEntity.
    """
    late: set[int] = set()
    last_alive = adapter.last_alive_ms()
    enabled = [row for row in rows if is_enabled(row)]
    if adapter.config["catchUp"] is True and last_alive is not None:
        for row in enabled:
            events = [
                event
                for event in await _events(adapter, row, times)
                if last_alive < event.time and not (row["dueTime"] is not None and row["dueTime"] >= event.time)
            ]
            if events:
                event = max(events, key=lambda item: item.time)
                level = row["heightUp"] if event.action == "up" else row["heightDown"]
                missed = None if _soon_after_a_drive(adapter, row, event) else START
                note_due(adapter, row, event.action, parse_float(level), missed, event.time)
                row.sun_return = None
                if row.person_decided:
                    # the movement was already noticed after the start
                    person_moved(row)
                if event.late:
                    late.add(id(row))

    def is_open(row: ShutterSettings) -> bool:
        """There is still something to make up for."""
        return row["dueMissed"] in _OPEN or (row.catching_up and waits_for_alarm_end(row))

    waiting = [row for row in enabled if is_open(row)]
    for row in rows:
        row.catching_up = row.catching_up and any(row is other for other in waiting)
    started = adapter.now_ms()
    wait = start_wait()
    while waiting:
        missing = []
        for row in waiting:
            if not is_open(row):
                # a newer drive came due or a person has moved it in the meantime
                row.catching_up = False
                continue
            if all(map(adapter.is_available, _entities(adapter, row))):
                if not await _is_moved_by_person(adapter, row):
                    before = start_wait()
                    back = (row["alarmTriggerLevel"], row["alarmTriggerAction"])
                    if row["dueMissed"] in _OPEN:
                        await _make_up(adapter, rows, row, wait, late=id(row) in late, started=started)
                    if row.catching_up and waits_for_alarm_end(row):
                        if back != (row["alarmTriggerLevel"], row["alarmTriggerAction"]) and is_held(row):
                            # the window blocks the drive of the schedule
                            row.after_alarm = SCHEDULE_DECIDED
                        await _end_alarm(adapter, rows, row, before)
                row.catching_up = False
            else:
                missing.append(row)
        waiting = missing
        if not waiting:
            return
        if adapter.now_ms() - started >= MAX_WAIT:
            break
        await adapter.delay(_STEP)
    for row in waiting:
        if row["dueMissed"] in _OPEN:
            adapter.log.info(
                f"{js_str(row['shutterName'])}: a missed drive is not made up for, cover, window or alarm have no value"
            )
            settle_due(row)
        if row.catching_up and all(map(adapter.is_available, alarm_entities(adapter, row))):
            await missed_alarm_end(adapter, rows, row)
        row.catching_up = False


async def _end_alarm(adapter: Any, rows: list[ShutterSettings], row: ShutterSettings, before: int) -> None:
    """The alarm has ended while the integration was not running. `before`: number before the schedule had its turn."""
    if row["currentAction"] not in ALARM_ACTIONS and (
        is_void(row, before) or parse_float(row["currentHeight"]) == parse_float(row["alarmTriggerLevel"])
    ):
        # the schedule has moved it to where it has to be, also after closing the window
        if row["triggerAction"] in ALARM_ACTIONS:
            row["triggerHeight"], row["triggerAction"] = row["alarmTriggerLevel"], row["alarmTriggerAction"]
        forget_decision(row)
    elif await missed_alarm_end(adapter, rows, row):
        await adapter.delay(drive_delay(adapter, "driveDelayUpAstro"))


def _was_moved(adapter: Any, row: ShutterSettings, value: Any, level: float) -> bool:
    """Somebody else has moved the shutter since the end of the last run."""
    known = parse_float(row["currentHeight"])
    if is_finite(known):
        return not is_same_after_start(row, level, known) and level != parse_float(row["oldHeight"])
    # the integration has never moved it
    last = adapter.last_level(row["name"])
    return last is not None and not is_same_after_start(row, parse_float(value), last)


async def _is_moved_by_person(adapter: Any, row: ShutterSettings) -> bool:
    """Nothing is made up for when somebody else has moved the shutter in the meantime."""
    state = await adapter.get_foreign_state(row["name"])
    if state is None or state.val is None:
        return False
    level = shutter_level(adapter, row, state.val)
    if not _was_moved(adapter, row, state.val, level):
        return False
    adapter.log.info(f"{js_str(row['shutterName'])} was moved meanwhile - a missed drive is not made up for")
    mark(row, PERSON)
    note_protection(row)
    row["currentAction"] = row["triggerAction"] = "Manu_Mode"
    row["currentHeight"] = row["triggerHeight"] = level
    if manual_minutes(row):
        row["manualSince"] = adapter.now_ms()
    row.stored_drive = None
    forget_decision(row)
    settle_due(row)
    return True


async def _make_up(
    adapter: Any, rows: list[ShutterSettings], row: ShutterSettings, wait: int, *, late: bool, started: int
) -> None:
    """Everything has a value now: carry out the drive of the schedule."""
    state = await adapter.get_foreign_state(row["name"])
    if state is None or state.val is None:
        return
    opening = is_opening_due(row) is True
    if row["dueMissed"] != START:
        blocked = await why_blocked(adapter, row, SCHEDULE, opening=opening)
        if blocked is not None and blocked != OFF:
            # the end of the pause, the sleep or the lock makes up for it
            return
        if row["dueMissed"] == PAUSE and adapter.config["pauseCatchUp"] is not True:
            settle_due(row)
            return
    if opening and state.lc < started:
        # a new start resets the time of the last movement, then it was before the end of the last run
        no_go = parse_float(adapter.config["noGoTime"])
        if _has_no_go_time(row) and is_finite(no_go) and (
            adapter.now_ms() < state.lc + no_go * 60000
        ):
            settle_due(row)
            return
    if late:
        await late_row(adapter, rows, row, drive_delay(adapter, "driveDelayUpLiving"), wait, CATCH_UP)
    else:
        await drive_to_applicable(adapter, rows, row, CATCH_UP, wait)
