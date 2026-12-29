"""Port of src/lib/shutterBrightnessSensor.ts: drives by the light sensor."""

from __future__ import annotations

from typing import Any

from .after_alarm import decide
from .areas import is_own_down_action
from .awning import ALARM_ACTIONS
from .blind import is_blind, turns
from .due import is_opening_due, note_due
from .js import device_name, is_enabled, is_nan, js_str, loose_eq, parse_float, to_number
from .level import shutter_level
from .reasons import LIGHT_SENSOR
from .schedule import (
    Opening,
    closing_target,
    cron,
    drive_delay,
    for_each,
    open_row,
    opening_target,
    permitted,
)
from .set_shutter import set_shutter_info, set_shutter_state
from .shutter_alarm import check_pending_alarm
from .types import ShutterSettings
from .waits import is_void_for_schedule, start_wait
from .window import drop_stored_closing, read_window, skip_opening, store_drive
from .window_level import drive_window_level

# actions of a shutter that was closed for the night (down, between position, xmas, frost,
# closed with pending sun protection)
NIGHT_ACTIONS = ["down", "middle", "Xmas", "frost", "OpenInSunProtect"]
# last automatic actions that closed the shutter for the night
NIGHT_AUTO_ACTIONS = [
    "Down_Brightness", "Down_LivingTime", "Down_SleepTime", "Down_ChildrenTime", "Down_Complete", "Down_Late",
    "Sunset_down", "GoldenHour_down", "Elevation_down", "Down_MakeUp",
]
# no action known: after the nightly reset at 02:30 (calcTimer) and on a fresh install
NO_ACTIONS = ["none", "", "undefined", "null"]


def is_in_night_position(shutter: Any) -> bool:
    """True if the shutter is closed for the night (#794)."""
    # while a window is open the action before the window was opened counts
    action = js_str(
        shutter["triggerAction"]
        if js_str(shutter["currentAction"]).startswith("triggered")
        else shutter["currentAction"]
    )
    last_auto_action = js_str(shutter["lastAutoAction"])
    if action in NIGHT_ACTIONS or last_auto_action in NIGHT_AUTO_ACTIONS or is_own_down_action(last_auto_action):
        return True
    # the nightly reset sets all actions to 'none' - then the position decides:
    # a shutter that is not open and not at the sun protection height still counts as closed for the night
    if action in NO_ACTIONS and js_str(shutter["lastAutoAction"]) in NO_ACTIONS:
        height = parse_float(shutter["currentHeight"])
        if is_blind(shutter) and height == parse_float(shutter["heightDown"]):
            # closed and half open slats can have the same position
            return True
        return height != parse_float(shutter["heightUp"]) and height != parse_float(shutter["heightDownSun"])
    return False


def is_closed_for_the_night(row: ShutterSettings) -> bool:
    """Like is_in_night_position(). During an alarm the position before the alarm counts."""
    if row["currentAction"] in ALARM_ACTIONS:
        before = {"currentAction": row["alarmTriggerAction"], "currentHeight": row["alarmTriggerLevel"]}
        return is_in_night_position(ShutterSettings({**row, **before}))
    return is_in_night_position(row)


def get_brightness_limit(adapter: Any, shutter: Any, direction: str) -> float:
    """Brightness value of a shutter for closing ('down') or opening ('up') (#832)."""
    own = shutter["lightValueDown"] if direction == "down" else shutter["lightValueUp"]
    value = (
        float("nan")
        if own is None or js_str(own).strip() == ""
        else parse_float(js_str(own).replace(",", ".", 1))
    )
    if not is_nan(value):
        return value
    return to_number(adapter.config["lightsensorDown" if direction == "down" else "lightsensorUp"])


def _brightness(value: Any) -> float:
    """Number used by the comparisons of the original (null counts as 0)."""
    return 0 if value is None else to_number(value)


def brightness_state(adapter: Any, brightness_value: Any, shutter_settings: list[Any] | None) -> dict[str, bool]:
    """Brightness down state per shutter name."""
    down_time = adapter.config["lightsensorDownTime"]
    current_time = adapter.now().strftime("%H:%M")
    brightness_down: dict[str, bool] = {}

    for shutter in shutter_settings or []:
        if shutter["typeDown"] == "lightsensor":
            brightness_down[shutter["shutterName"]] = (
                isinstance(down_time, str)
                and current_time > down_time
                and _brightness(brightness_value) <= get_brightness_limit(adapter, shutter, "down")
            )
    return brightness_down


def count_missing_brightness_values(events: list[Any] | None) -> int:
    """Number of shutters without brightness values (configurations before #832)."""
    if not isinstance(events, list):
        return 0
    return len([e for e in events if e is not None and ("lightValueDown" not in e or "lightValueUp" not in e)])


def add_brightness_values(events: list[Any], lightsensor_down: Any, lightsensor_up: Any) -> list[Any]:
    """New list of the shutters with both values, taking over the global values where missing."""
    down = "" if lightsensor_down is None else js_str(lightsensor_down)
    up = "" if lightsensor_up is None else js_str(lightsensor_up)
    return [
        ShutterSettings(
            {
                **e,
                "lightValueDown": e["lightValueDown"] if "lightValueDown" in e else down,
                "lightValueUp": e["lightValueUp"] if "lightValueUp" in e else up,
            }
        )
        if e is not None
        else e
        for e in events
    ]


def is_brightness_down_for_all(brightness_down: dict[str, bool]) -> bool:
    """True if all shutters of type lightsensor are below their value for closing."""
    values = list(brightness_down.values())
    return len(values) > 0 and all(v is True for v in values)


async def shutter_brightness_sensor(
    adapter: Any,
    brightness_value: Any,
    shutter_settings: list[Any],
    brightness_down: dict[str, bool] | None,
) -> list[Any] | None:
    """Drive the shutters of type lightsensor up or down depending on the brightness."""
    down_time = adapter.config["lightsensorDownTime"]
    up_time = adapter.config["lightsensorUpTime"]
    delay = drive_delay(adapter, "driveDelayUpAstro")
    current_time = adapter.now().strftime("%H:%M")
    wait = start_wait()

    if shutter_settings is None:
        return None

    # every shutter is compared with its own brightness value (#832)
    if isinstance(down_time, str) and current_time >= down_time:
        selected = [
            row
            for row in shutter_settings
            if row["typeDown"] == "lightsensor"
            and is_enabled(row)
            and _brightness(brightness_value) <= get_brightness_limit(adapter, row, "down")
            and (brightness_down or {}).get(row["shutterName"]) is not True
        ]

        async def close(row: ShutterSettings) -> None:
            await _close(adapter, shutter_settings, row, delay, wait)

        await for_each(shutter_settings, selected, close)
    elif isinstance(up_time, str) and current_time > up_time:
        selected = [
            row
            for row in shutter_settings
            if row["typeUp"] == "lightsensor"
            and is_enabled(row)
            and _brightness(brightness_value) > get_brightness_limit(adapter, row, "up")
        ]

        async def open_(row: ShutterSettings) -> None:
            await _open(adapter, shutter_settings, row, delay, wait)

        await for_each(shutter_settings, selected, open_)
    return shutter_settings


async def _close(adapter: Any, rows: list[Any], row: ShutterSettings, delay: float, wait: int) -> None:
    """It is dark enough: close one shutter."""
    log = adapter.log
    name = js_str(row["shutterName"])
    name_device = device_name(name)
    target = await closing_target(adapter, row)
    if target.not_in_summer:
        return
    level, action = target.level, target.action
    if not await permitted(adapter, row, target.alarm_level, target.alarm_action, opening=False):
        return
    if is_void_for_schedule(row, wait):
        return
    row["alarmTriggerLevel"] = target.alarm_level
    row["alarmTriggerAction"] = target.alarm_action
    if target.pending_alarm:
        decide(row, target.alarm_level, target.alarm_action)
        log.info(f"Brighness down not moving now due to active alarm: {name} value: {js_str(level)}%")
        return

    window = await read_window(adapter, row)
    released = window.released or row["autoDrive"] not in ("onlyUp", "off")
    state = await adapter.get_foreign_state(row["name"])
    current = None
    if state is not None and state.val is not None:
        current = shutter_level(adapter, row, state.val)
    # without a released window only a shutter at one of its usual positions is moved
    usual = any(loose_eq(current, row[key]) for key in ("heightDownSun", "heightUp", "triggerDrive"))

    if released or not window.configured:
        if current is not None and current != level and (row["triggerAction"] != "down" if released else usual):
            row["currentHeight"] = level
            row["currentAction"] = action
            row["lastAutoAction"] = "Down_Brightness"
            if released:  # reset Trigger
                row["triggerHeight"] = level
                row["triggerAction"] = action
            text = "Lightsensor #8" if released else "Lightsensor #9"
            await set_shutter_state(adapter, rows, row, level, name_device, text, reason=LIGHT_SENSOR)
            log.debug(f"last automatic Action for {name}: {js_str(row['lastAutoAction'])}")
        elif is_blind(row) and row["currentAction"] == "triggered" and row["triggerAction"] == action:
            log.debug(f"Lightsensor down {name}: closed already, the slats are open because of the window")
        elif current == level and (not loose_eq(row["currentHeight"], level) or row["currentAction"] != action):
            row["currentHeight"] = level
            row["currentAction"] = action
            if is_blind(row):
                row["lastAutoAction"] = "Down_Brightness"
                if released:
                    row["triggerHeight"] = level
                    row["triggerAction"] = action
            await set_shutter_info(adapter, rows, row, name_device, reason=LIGHT_SENSOR)
            log.debug(f"Lightsensor down {name} already down at: {js_str(level)}% - setting current action: {action}")
        if released:
            # the shutter is closed first and only then moved to the ventilation height
            adapter.create_task(
                drive_window_level(adapter, rows, row, level, action, name_device), "driveWindowLevel"
            )
    elif (
        loose_eq(row["driveAfterClose"], True)
        and current is not None
        and ((current != level and usual) or (current == level and turns(row, action)))
    ):
        store_drive(row, level, action)
        log.info(f"Lightsensor #4 Will close ID: {name} value: {js_str(level)}% after the window has been closed")
    await adapter.delay(delay)


async def _open(adapter: Any, rows: list[Any], row: ShutterSettings, delay: float, wait: int) -> None:
    """It is bright enough: open one shutter that is still in its night position."""
    log = adapter.log
    name = js_str(row["shutterName"])
    name_device = device_name(name)
    if not is_in_night_position(row):
        log.debug(
            f"Lightsensor up {name}: not in night position (current action: {js_str(row['currentAction'])}, last "
            f"automatic action: {js_str(row['lastAutoAction'])}) - nothing to do"
        )
        drop_stored_closing(row)
        if js_str(row["triggerAction"]) in NO_ACTIONS:
            # opened by the window before the nightly reset: closing it does not lead back to the night
            skip_opening(row, *opening_target(row))
        if is_opening_due(row) is False:
            # somebody else opened it, but from now on this is what the schedule wants
            note_due(adapter, row, "up", parse_float(row["heightUp"]), None)
        return

    pending_alarm = await check_pending_alarm(adapter, row)
    level, action = opening_target(row)
    if not await permitted(adapter, row, level, action, opening=True) or is_void_for_schedule(row, wait):
        return
    if pending_alarm:
        decide(row, level, action)
        log.info(f"Brighness up not moving now due to active alarm: {name} value: {js_str(level)}%")
        return
    # saving current required values to alarmtrigger
    row["alarmTriggerLevel"] = level
    row["alarmTriggerAction"] = action

    window = await read_window(adapter, row)
    released = window.released or row["autoDrive"] not in ("onlyDown", "off")
    state = await adapter.get_foreign_state(row["name"])
    current = None
    if state is not None and state.val is not None:
        current = shutter_level(adapter, row, state.val)

    if released or not window.configured:
        if current == level and turns(row, action):
            row["lastAutoAction"] = "up_Brightness"
        drives = current != level and row["lastAutoAction"] != "up_Brightness"
        if current is not None and (drives or current == level):
            row["currentAction"] = action
            row["currentHeight"] = level
            if released:  # reset Trigger
                row["triggerHeight"] = level
                row["triggerAction"] = action
            if drives:
                row["lastAutoAction"] = "up_Brightness"
                text = "Lightsensor #5" if released else "Lightsensor #6"
                await set_shutter_state(adapter, rows, row, level, name_device, text, reason=LIGHT_SENSOR)
                log.debug(f"last automatic Action for {name}: {js_str(row['lastAutoAction'])}")
            else:
                await set_shutter_info(adapter, rows, row, name_device, reason=LIGHT_SENSOR)
                log.debug(f"Lightsensor up {name} already up - setting current action: {action}")
    elif loose_eq(row["driveAfterClose"], True):
        if current is not None:
            store_drive(row, level, action)
            number, after = ("#7", "the window has been closed") if current != level else (
                "#8", "is the value for Lightsensor up"
            )
            log.info(f"Lightsensor {number} Will open ID: {name} value: {js_str(level)}% after {after}")
    else:
        skip_opening(row, level, action, row["currentAction"])
    await adapter.delay(delay)


def latest_opening_plan(adapter: Any) -> Opening:
    """Opening at the latest time (lightsensorUpMax) of a shutter for which it did not get bright enough."""
    return Opening(
        auto_action="up_Brightness",
        text="Lightsensor latest time",
        text_free="Lightsensor latest time",
        stored=("Lightsensor latest time ", "the window has been closed"),
        stored_there=("Lightsensor latest time ", "is the value for Lightsensor up"),
        alarm="Lightsensor latest time",
        delay=drive_delay(adapter, "driveDelayUpAstro"),
        reason=LIGHT_SENSOR,
    )


def shutter_up_brightness_latest(adapter: Any, shutter_settings: list[Any] | None) -> None:
    """Schedule the latest time for opening by the light sensor."""
    adapter.cancel_job("shutterUpBrightnessLatest")
    time = adapter.config["lightsensorUpMax"]
    if not isinstance(time, str) or time == "":
        return

    async def job() -> None:
        if shutter_settings is None:
            return
        wait = start_wait()
        plan = latest_opening_plan(adapter)

        async def drive(row: ShutterSettings) -> None:
            if is_closed_for_the_night(row):
                await open_row(adapter, shutter_settings, row, plan, wait)
                return
            drop_stored_closing(row)
            if is_opening_due(row) is False:
                note_due(adapter, row, "up", parse_float(row["heightUp"]), None)

        selected = [row for row in shutter_settings if row["typeUp"] == "lightsensor" and is_enabled(row)]
        await for_each(shutter_settings, selected, drive)

    adapter.schedule_job("shutterUpBrightnessLatest", cron(time.split(":")), job)
