"""Port of src/lib/shutterDownLate.ts: the late down drive."""

from __future__ import annotations

from typing import Any

from .after_alarm import decide
from .due import START, note_due
from .js import device_name, is_enabled, js_str, loose_eq, parse_float, truthy
from .permission import LATE, more_open, why_blocked
from .reasons import LATE_CLOSING
from .schedule import closed_already, cron, drive_delay, for_each, remember
from .set_shutter import set_shutter_info, set_shutter_state
from .shutter_alarm import check_frost_alarm, check_pending_alarm
from .types import ShutterSettings
from .waits import is_void_for_schedule, start_wait
from .window import read_window, store_drive
from .window_level import drive_window_level


async def shutter_down_late(adapter: Any, shutter_settings: list[Any]) -> None:
    """Schedule the late down drive."""
    try:
        if not truthy(adapter.config["LateAllDown"]):
            return
        delay = drive_delay(adapter, "driveDelayUpLiving")
        down_time_late = adapter.config["LateAllDownTime"].split(":")

        adapter.log.debug(f"late down at {js_str(adapter.config['LateAllDownTime'])}")

        adapter.cancel_job("shutterDownLate")

        async def _job() -> None:
            if shutter_settings is None:
                return
            wait = start_wait()

            async def drive(row: ShutterSettings) -> None:
                await late_row(adapter, shutter_settings, row, delay, wait)

            selected = [row for row in shutter_settings if is_enabled(row) and row["LateDown"] is True]
            if truthy(adapter.config["catchUp"]):
                for row in selected:
                    note_due(adapter, row, "down", parse_float(row["heightDown"]), START)
            await for_each(shutter_settings, selected, drive)

        adapter.schedule_job("shutterDownLate", cron(down_time_late), _job)
    except Exception as err:  # noqa: BLE001 - as in the original
        adapter.log.error(f"exception catch shutterDownLate [{err}]")


async def late_row(
    adapter: Any, rows: list[Any], row: ShutterSettings, delay: float, wait: int, reason: str = LATE_CLOSING
) -> None:
    """Close one shutter whatever its position is. Neither the switch autoDown nor the manual mode stops it."""
    log = adapter.log
    name = js_str(row["shutterName"])
    name_device = device_name(name)
    target_level = parse_float(row["heightDown"])
    down_action = "down"

    pending_alarm = await check_pending_alarm(adapter, row)
    limit = await closed_already(adapter, row, pending_alarm)
    stays = limit is not None and more_open(row, target_level, limit)
    if limit is not None and stays:
        target_level = limit
    status_alarm_frost = await check_frost_alarm(adapter, row)
    blocked = await why_blocked(adapter, row, LATE, opening=False)
    remember(adapter, row, target_level, down_action, blocked)
    if blocked is not None:
        return
    if is_void_for_schedule(row, wait):
        log.debug(f"{name} was moved by a person in the meantime - nothing to do")
        return

    # save current required position to alarmtrigger before overwriting
    row["alarmTriggerLevel"] = target_level
    row["alarmTriggerAction"] = down_action

    # overwrite target position and downAction if frost alarm is set.
    if loose_eq(status_alarm_frost, True) and loose_eq(row["enableAlarmFrost"], True):
        target_level = parse_float(adapter.config["alarmFrostLevel"])
        down_action = "frost"
        stays = False

    if pending_alarm:
        decide(row, row["alarmTriggerLevel"], row["alarmTriggerAction"])
        log.info(f"Down Late not moving now due to active alarm: {name} value: {js_str(target_level)}%")
        return

    # window / door contact: like the other down drives, an open window blocks the drive unless the lockout protection
    # allows it (autoDrive)
    window = await read_window(adapter, row)
    if not window.allows(opening=False):
        if loose_eq(row["driveAfterClose"], True):
            store_drive(row, target_level, down_action)
            log.info(f"#26 Will close ID: {name} value: {js_str(target_level)}% after the window has been closed")
        else:
            log.info(f"Down Late not moving {name}: window / door is open")
        return

    row["currentHeight"] = target_level
    row["currentAction"] = down_action
    row["lastAutoAction"] = "Down_Late"
    row["triggerHeight"] = target_level  # reset Trigger
    row["triggerAction"] = down_action  # reset Trigger

    if stays:
        await set_shutter_info(adapter, rows, row, name_device, reason=reason)
    else:
        await set_shutter_state(adapter, rows, row, target_level, name_device, "Down Late #25", reason=reason)
    log.debug(f"last automatic Action for {name}: {js_str(row['lastAutoAction'])}")

    # the shutter is closed first and only then moved to the ventilation height
    adapter.create_task(
        drive_window_level(adapter, rows, row, target_level, down_action, name_device), "driveWindowLevel"
    )
    await adapter.delay(delay)
