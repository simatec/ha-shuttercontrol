"""Opening and closing of one shutter by the schedule: areas, sunrise/sunset and golden hour.

The modules with the jobs only differ in the time, in the selected shutters and in the texts.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from typing import Any

from .after_alarm import decide, wanted_position
from .awning import is_awning
from .blind import is_blind, turns
from .due import START, forget_due, note_due
from .host import Host
from .is_summer_time import check_in_summer_not_down, get_xmas_level
from .js import device_name, is_enabled, is_finite, js_str, loose_eq, parse_float, to_number, truthy
from .level import shutter_level
from .permission import OFF, SCHEDULE as BY_SCHEDULE, more_open, why_blocked
from .reasons import SCHEDULE
from .set_shutter import set_shutter_info, set_shutter_state
from .shutter_alarm import check_frost_alarm, check_pending_alarm
from .types import ShutterSettings
from .waits import is_void_for_schedule, start_wait
from .window import Window, read_window, skip_opening, store_drive
from .window_level import drive_window_level


def drive_delay(adapter: Host, key: str) -> int | float:
    """Pause between two shutters in milliseconds."""
    value = adapter.config[key]
    return 20 if loose_eq(value, 0) else to_number(value) * 1000


def cron(time: list[str]) -> str:
    """Cron expression of a time. An incomplete one results in an invalid expression."""
    return f"{time[1] if len(time) > 1 else 'undefined'} {time[0]} * * *"


async def for_each(
    rows: list[ShutterSettings],
    selected: Iterable[ShutterSettings],
    func: Callable[[ShutterSettings], Awaitable[None]],
) -> None:
    """Call the function for the selected shutters one after the other. A row stands for all rows with its name."""
    for item in selected:
        for row in rows:
            if row["shutterName"] == item["shutterName"]:
                await func(row)


async def announce(
    adapter: Host, rows: list[ShutterSettings], key: str, types: Iterable[str], *, opening: bool
) -> None:
    """The drives of these shutters come due now. A restart before the turn of the last one must not lose them."""
    if not truthy(adapter.config["catchUp"]):
        return
    for row in rows:
        if row[key] not in types or not is_enabled(row):
            continue
        if opening:
            note_due(adapter, row, "up", parse_float(row["heightUp"]), START)
        elif not truthy(await check_in_summer_not_down(adapter, row)):
            note_due(adapter, row, "down", parse_float(row["heightDown"]), START)


async def _would_lock_out(adapter: Host, row: ShutterSettings, window: Window, level: float) -> bool:
    """The sun protection height of an "opening" is below the shutter, and the open window does not allow that."""
    if window.allows(opening=False) or is_awning(row) or level == parse_float(row["heightUp"]):
        return False
    state = await adapter.get_foreign_state(row["name"])
    return state is not None and more_open(row, shutter_level(adapter, row, state.val), level)


async def permitted(adapter: Host, row: ShutterSettings, level: float, action: str, *, opening: bool) -> bool:
    """Check whether the schedule may drive the shutter now and remember what it wants."""
    blocked = await why_blocked(adapter, row, BY_SCHEDULE, opening=opening)
    remember(adapter, row, level, action, blocked)
    return blocked is None


def remember(adapter: Host, row: ShutterSettings, level: float, action: str, blocked: str | None) -> None:
    """Remember what the schedule wants, see due.py."""
    if blocked == OFF:
        # a schedule that is switched off says nothing about the position, but it ends what the one before wanted
        forget_due(row)
    else:
        note_due(adapter, row, action, level, blocked)


# ---- opening --------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Opening:
    """Texts and settings of an opening schedule."""

    # value of lastAutoAction
    auto_action: str
    # message of the drive with and without a window contact
    text: str
    text_free: str
    # messages when the drive waits for the window: before the name and after the level
    stored: tuple[str, str]
    stored_there: tuple[str, str]
    # message during an alarm
    alarm: str
    delay: float
    # the shutter must not have been moved for this time (milliseconds), None: does not apply
    no_go_delay: float | None = None
    reason: str = SCHEDULE


def opening_target(row: ShutterSettings) -> tuple[int | float, str]:
    """Level and action of an opening: with an active sun protection to its height."""
    if row["currentAction"] in ("sunProtect", "OpenInSunProtect"):
        return parse_float(row["heightDownSun"]), "sunProtect"
    return parse_float(row["heightUp"]), "up"


async def open_row(
    adapter: Host,
    rows: list[ShutterSettings],
    row: ShutterSettings,
    plan: Opening,
    wait: int,
    target: tuple[int | float, str] | None = None,
) -> None:
    """Open one shutter. `wait`: number of the job, see waits.py. `target`: level and action when they are known."""
    log = adapter.log
    name = js_str(row["shutterName"])
    device = device_name(name)
    pending_alarm = await check_pending_alarm(adapter, row)
    level, action = target or opening_target(row)
    if not await permitted(adapter, row, level, action, opening=True):
        return
    if is_void_for_schedule(row, wait):
        log.debug(f"{name} was moved by a person in the meantime - nothing to do")
        await adapter.delay(plan.delay)
        return
    before, turned = row["currentAction"], turns(row, action)
    row["currentAction"] = action
    # position to return to after an alarm
    row["alarmTriggerLevel"] = level
    row["alarmTriggerAction"] = action
    if pending_alarm:
        decide(row, level, action)
        log.info(f"{plan.alarm} not moving now due to active alarm: {name} value: {js_str(level)}%")
        await adapter.delay(plan.delay)
        return

    window = await read_window(adapter, row)
    # without a contact only the setting autoDrive tells whether the trigger is reset
    released = window.released or row["autoDrive"] not in ("onlyDown", "off")
    if released and await _would_lock_out(adapter, row, window, level):
        released = False
    if released or not window.configured:
        state = await adapter.get_foreign_state(row["name"])
        if (
            state is not None
            and state.val is not None
            and (plan.no_go_delay is None or adapter.now_ms() >= state.lc + plan.no_go_delay)
        ):
            current = shutter_level(adapter, row, state.val)
            row["currentHeight"] = level
            if released:
                row["triggerHeight"] = level
                row["triggerAction"] = action
            if current != level:
                row["lastAutoAction"] = plan.auto_action
                text = plan.text if released else plan.text_free
                await set_shutter_state(adapter, rows, row, level, device, text, reason=plan.reason)
                log.debug(f"last automatic Action for {name}: {plan.auto_action}")
            else:
                if turned:
                    row["lastAutoAction"] = plan.auto_action
                await set_shutter_info(adapter, rows, row, device, reason=plan.reason)
                log.debug(f"{name} already up at: {js_str(level)}% - setting current action: {action}")
        elif window.configured:
            # moved a short time ago (noGoTime), maybe by the window
            skip_opening(row, level, action, before)
    elif loose_eq(row["driveAfterClose"], True):
        state = await adapter.get_foreign_state(row["name"])
        if state is not None and state.val is not None:
            current = shutter_level(adapter, row, state.val)
            store_drive(row, level, action)
            before, after = plan.stored if current != level else plan.stored_there
            log.info(f"{before}Will open ID: {name} value: {js_str(level)}% after {after}")
    else:
        skip_opening(row, level, action, before)
    await adapter.delay(plan.delay)


# ---- closing --------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Closing:
    """Texts and settings of a closing schedule."""

    auto_action: str
    text: str
    text_free: str
    # message when the drive waits for the window
    stored: str
    alarm: str
    delay: float
    # the trigger is also reset when the shutter is already at the position
    reset_there: bool = False
    # action that is stored while the window is open, None: the one of the drive
    stored_action: str | None = None
    # action of the drive, None: the one of the target
    final_action: str | None = None
    # the intermediate position applies until its end
    intermediate: bool = True
    reason: str = SCHEDULE
    # message when the window blocks the drive for good
    blocked: str | None = None


@dataclass(slots=True)
class ClosingTarget:
    """Where a closing leads now."""

    level: float
    action: str
    # position to return to after an alarm, without the frost level
    alarm_level: float
    alarm_action: str
    pending_alarm: bool
    not_in_summer: bool


async def closing_target(
    adapter: Host, row: ShutterSettings, *, intermediate: bool = True, never_raise: bool = True
) -> ClosingTarget:
    """Position of an automatic closing: intermediate position, closed, christmas or frost level."""
    not_in_summer = truthy(await check_in_summer_not_down(adapter, row))
    xmas_level = await get_xmas_level(adapter, row)
    pending_alarm = await check_pending_alarm(adapter, row)
    status_frost = await check_frost_alarm(adapter, row)

    level = parse_float(row["heightDown"])
    action = "down"
    between_time = adapter.config["betweenPositionTime"]
    if (
        intermediate
        and isinstance(between_time, str)
        and adapter.now().strftime("%H:%M") < between_time
        and loose_eq(row["betweenPosition"], True)
    ):
        level = parse_float(row["betweenPositionLevel"])
        action = "middle"
    if xmas_level > -1:
        level = xmas_level
        action = "Xmas"

    limit = await closed_already(adapter, row, pending_alarm) if never_raise else None
    if limit is not None and more_open(row, level, limit):
        level = limit
    alarm_level, alarm_action = level, action
    if loose_eq(status_frost, True) and loose_eq(row["enableAlarmFrost"], True):
        level = parse_float(adapter.config["alarmFrostLevel"])
        action = "frost"
    return ClosingTarget(level, action, alarm_level, alarm_action, pending_alarm, not_in_summer)


async def closed_already(adapter: Host, row: ShutterSettings, pending_alarm: bool) -> int | float | None:
    """Current level when a closing must not raise the shutter (neverRaiseOnClose), otherwise None.

    During an alarm the position before the alarm counts.
    """
    if not loose_eq(row["neverRaiseOnClose"], True) or is_awning(row):
        return None
    if pending_alarm:
        level = parse_float(wanted_position(row)[0])
    else:
        state = await adapter.get_foreign_state(row["name"])
        if state is None or state.val is None:
            return None
        level = shutter_level(adapter, row, state.val)
    return level if is_finite(level) else None


async def close_row(
    adapter: Host, rows: list[ShutterSettings], row: ShutterSettings, plan: Closing, wait: int
) -> None:
    """Close one shutter. `wait`: number of the job, see waits.py."""
    log = adapter.log
    name = js_str(row["shutterName"])
    device = device_name(name)
    target = await closing_target(adapter, row, intermediate=plan.intermediate)
    if target.not_in_summer:
        return
    level, action = target.level, target.action
    if not await permitted(adapter, row, target.alarm_level, target.alarm_action, opening=False):
        return
    if is_void_for_schedule(row, wait):
        log.debug(f"{name} was moved by a person in the meantime - nothing to do")
        await adapter.delay(plan.delay)
        return
    row["alarmTriggerLevel"] = target.alarm_level
    row["alarmTriggerAction"] = target.alarm_action
    if target.pending_alarm:
        decide(row, target.alarm_level, target.alarm_action)
        log.info(f"{plan.alarm} not moving now due to active alarm: {name} value: {js_str(level)}%")
        return

    window = await read_window(adapter, row)
    released = window.released or row["autoDrive"] not in ("onlyUp", "off")
    # the end of the frost alarm only moves a shutter that is there because of the frost
    final = "frost" if action == "frost" else plan.final_action or action
    if released or not window.configured:
        state = await adapter.get_foreign_state(row["name"])
        if state is not None and state.val is not None:
            current = shutter_level(adapter, row, state.val)
            turned = turns(row, final)
            row["currentHeight"] = level
            row["currentAction"] = final
            renew = is_blind(row) or loose_eq(row["neverRaiseOnClose"], True)
            if released and (current != level or plan.reset_there or renew):
                row["triggerHeight"] = level
                row["triggerAction"] = final
            if current != level:
                row["lastAutoAction"] = plan.auto_action
                text = plan.text if released else plan.text_free
                await set_shutter_state(adapter, rows, row, level, device, text, reason=plan.reason)
                log.debug(f"last automatic Action for {name}: {plan.auto_action}")
            else:
                if turned:
                    row["lastAutoAction"] = plan.auto_action
                await set_shutter_info(adapter, rows, row, device, reason=plan.reason)
                log.debug(f"{name} already down at: {js_str(level)}% - setting current action: {action}")
        if released:
            # the shutter is closed first and only then moved to the ventilation height
            adapter.create_task(
                drive_window_level(adapter, rows, row, level, action, device), "driveWindowLevel"
            )
    elif loose_eq(row["driveAfterClose"], True):
        state = await adapter.get_foreign_state(row["name"])
        if (
            state is not None
            and state.val is not None
            and (shutter_level(adapter, row, state.val) != level or turns(row, final))
        ):
            store_drive(row, level, "frost" if action == "frost" else plan.stored_action or action)
            log.info(f"{plan.stored} Will close ID: {name} value: {js_str(level)}% after the window has been closed")
    elif plan.blocked is not None:
        log.info(f"{plan.blocked}: {name} value: {js_str(level)}%")
        row["alarmTriggerLevel"] = level
        row["alarmTriggerAction"] = action
    await adapter.delay(plan.delay)


# ---- areas ----------------------------------------------------------------------------------------------


def _is_on(value: Any) -> bool:
    return loose_eq(value, True)


async def open_area(
    adapter: Host, rows: list[ShutterSettings] | None, area: str, auto: Any, plan: Opening
) -> list[ShutterSettings] | None:
    """Open the shutters of an area, then the ones that are only in it while it is occupied ("-auto")."""
    if rows is None:
        return None
    with_auto = auto is True or auto == "true"
    wait = start_wait()
    await announce(adapter, rows, "typeUp", (area, f"{area}-auto") if with_auto else (area,), opening=True)

    async def drive(row: ShutterSettings) -> None:
        await open_row(adapter, rows, row, plan, wait)

    selected = [row for row in rows if row["typeUp"] == area and is_enabled(row)]
    await for_each(rows, selected, drive)
    if with_auto:
        await adapter.delay(max(len(selected), 1) * plan.delay)
        await for_each(rows, [row for row in rows if row["typeUp"] == f"{area}-auto" and is_enabled(row)], drive)
    return rows


async def close_area(
    adapter: Host, rows: list[ShutterSettings] | None, area: str, auto: Any, plan: Closing
) -> list[ShutterSettings] | None:
    """Close the shutters of an area, then the ones that are only in it while it is occupied ("-auto")."""
    if rows is None:
        return None
    with_auto = _is_on(auto)
    wait = start_wait()
    await announce(adapter, rows, "typeDown", (area, f"{area}-auto") if with_auto else (area,), opening=False)

    async def drive(row: ShutterSettings) -> None:
        await close_row(adapter, rows, row, plan, wait)

    selected = [row for row in rows if row["typeDown"] == area and is_enabled(row)]
    await for_each(rows, selected, drive)
    if with_auto:
        await adapter.delay(len(selected) * plan.delay)
        await for_each(rows, [row for row in rows if row["typeDown"] == f"{area}-auto" and is_enabled(row)], drive)
    return rows
