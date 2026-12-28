"""Port of src/lib/shutterDownComplete.ts: close the shutters that are still at the between position."""

from __future__ import annotations

from typing import Any

from .js import is_enabled, js_str, loose_eq, to_number
from .reasons import INTERMEDIATE
from .schedule import Closing, close_row, closing_target, cron, drive_delay, for_each, permitted
from .types import ShutterSettings
from .waits import is_void_for_schedule, start_wait


async def shutter_down_complete(adapter: Any, delay_down: float, shutter_settings: list[Any]) -> None:
    """Schedule the complete down drive at the end of the between position time."""
    try:
        # there is no own setting for the down delay: use the delay of the living area like shutterDownLate.js
        drive_delay_down_living = drive_delay(adapter, "driveDelayUpLiving")
        down_time_complete = adapter.config["betweenPositionTime"].split(":")

        adapter.log.debug(f"complete down at {js_str(adapter.config['betweenPositionTime'])}")

        adapter.cancel_job("shutterDownComplete")

        async def _job() -> None:
            nonlocal delay_down
            # as in the original the delay is multiplied again on every run of the job
            delay_down = to_number(delay_down) * drive_delay_down_living

            if shutter_settings is None:
                return
            wait = start_wait()

            async def drive(row: ShutterSettings) -> None:
                if row["currentAction"] == "middle":
                    await close_row(adapter, shutter_settings, row, complete_plan(delay_down), wait)
                    return
                if row["dueAction"] == "middle":
                    # it is not at the intermediate position, but from now on the closed one would apply
                    row["dueAction"] = "down"
                await _retarget(adapter, row, wait)

            selected = [row for row in shutter_settings if loose_eq(row["betweenPosition"], True) and is_enabled(row)]
            await for_each(shutter_settings, selected, drive)

        adapter.schedule_job("shutterDownComplete", cron(down_time_complete), _job)
    except Exception as err:  # noqa: BLE001 - as in the original
        adapter.log.error(f"exception catch shutterDownComplete [{err}]")


async def _retarget(adapter: Any, row: ShutterSettings, wait: int) -> None:
    """An alarm or a window holds the shutter: it does not return to the intermediate but to the closed position."""
    keys = (("alarmTriggerLevel", "alarmTriggerAction"), ("triggerHeight", "triggerAction"))
    if not any(row[action] == "middle" for _, action in keys):
        return
    target = await closing_target(adapter, row, intermediate=False)
    if (
        target.not_in_summer
        or is_void_for_schedule(row, wait)
        or not await permitted(adapter, row, target.alarm_level, "down", opening=False)
    ):
        return
    for level, action in keys:
        if row[action] == "middle":
            row[level], row[action] = target.alarm_level, "down"


def complete_plan(delay: float) -> Closing:
    """From the intermediate to the closed position."""
    return Closing(
        auto_action="Down_Complete",
        text="Complete Down #12",
        text_free="Complete Down #13",
        stored="#14",
        alarm="Down Complete",
        delay=delay,
        stored_action="down",
        final_action="down",
        intermediate=False,
        reason=INTERMEDIATE,
    )
