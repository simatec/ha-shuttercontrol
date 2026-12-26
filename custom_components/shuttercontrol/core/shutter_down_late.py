"""Port of src/lib/shutterDownLate.ts: the late down drive."""

from __future__ import annotations

from typing import Any

from .js import device_name, js_str, loose_eq, parse_float, to_number, truthy
from .set_shutter import set_shutter_state
from .shutter_alarm import check_frost_alarm, check_pending_alarm
from .window_level import drive_window_level


async def shutter_down_late(adapter: Any, shutter_settings: list[Any]) -> None:
    """Schedule the late down drive."""
    try:
        if truthy(adapter.config["LateAllDown"]):
            drive_delay_down_living = (
                to_number(adapter.config["driveDelayUpLiving"]) * 1000
                if not loose_eq(adapter.config["driveDelayUpLiving"], 0)
                else 20
            )
            down_time_late = adapter.config["LateAllDownTime"].split(":")

            adapter.log.debug(f"late down at {js_str(adapter.config['LateAllDownTime'])}")

            adapter.cancel_job("shutterDownLate")

            async def _job() -> None:
                if shutter_settings is not None:
                    res_enabled = [
                        d for d in shutter_settings if d["enabled"] is True or d["enabled"] == "true"
                    ]  # Filter enabled
                    res_late_down = [d for d in res_enabled if d["LateDown"] is True]  # Filter late down

                    for i in range(len(res_late_down)):
                        for s in range(len(shutter_settings)):
                            if shutter_settings[s]["shutterName"] == res_late_down[i]["shutterName"]:
                                target_level = parse_float(shutter_settings[s]["heightDown"])
                                down_action = "down"

                                pending_alarm = await check_pending_alarm(adapter, shutter_settings[s])
                                status_alarm_frost = await check_frost_alarm(adapter, shutter_settings[s])

                                # save current required position to alarmtrigger before overwriting
                                shutter_settings[s]["alarmTriggerLevel"] = target_level
                                shutter_settings[s]["alarmTriggerAction"] = down_action

                                # overwrite target position and downAction if frost alarm is set.
                                if loose_eq(status_alarm_frost, True) and loose_eq(
                                    shutter_settings[s]["enableAlarmFrost"], True
                                ):
                                    target_level = parse_float(adapter.config["alarmFrostLevel"])
                                    down_action = "frost"

                                if not pending_alarm:
                                    name_device = device_name(shutter_settings[s]["shutterName"])

                                    # window / door contact: like the other down drives, an open window blocks the
                                    # drive unless the lockout protection allows it (autoDrive) - see
                                    # shutterDownLiving
                                    trigger_state = (
                                        await adapter.get_foreign_state(shutter_settings[s]["triggerID"])
                                        if shutter_settings[s]["triggerID"] != ""
                                        else None
                                    )
                                    must_value = js_str(shutter_settings[s]["triggerState"])
                                    must_value_tilted = (
                                        js_str(shutter_settings[s]["triggerState"])
                                        if shutter_settings[s]["triggerStateTilted"] == "none"
                                        else js_str(shutter_settings[s]["triggerStateTilted"])
                                    )
                                    current_value = (
                                        js_str(trigger_state.val)
                                        if trigger_state is not None and trigger_state.val is not None
                                        else ""
                                    )
                                    window_open = (
                                        shutter_settings[s]["triggerID"] != ""
                                        and current_value != must_value
                                        and current_value != must_value_tilted
                                    )

                                    if window_open and (
                                        shutter_settings[s]["autoDrive"] == "onlyUp"
                                        or shutter_settings[s]["autoDrive"] == "off"
                                    ):
                                        if loose_eq(shutter_settings[s]["driveAfterClose"], True):
                                            shutter_settings[s]["triggerHeight"] = target_level
                                            shutter_settings[s]["triggerAction"] = down_action

                                            adapter.log.info(
                                                f"#26 Will close ID: {js_str(shutter_settings[s]['shutterName'])} "
                                                f"value: {js_str(target_level)}% after the window has been closed"
                                            )
                                            adapter.log.debug(
                                                "save new trigger height: "
                                                f"{js_str(shutter_settings[s]['triggerHeight'])}%"
                                            )
                                            adapter.log.debug(
                                                "save new trigger action: "
                                                f"{js_str(shutter_settings[s]['triggerAction'])}"
                                            )
                                        else:
                                            adapter.log.info(
                                                f"Down Late not moving {js_str(shutter_settings[s]['shutterName'])}: "
                                                "window / door is open"
                                            )
                                        continue

                                    shutter_settings[s]["currentHeight"] = target_level
                                    shutter_settings[s]["currentAction"] = down_action
                                    shutter_settings[s]["lastAutoAction"] = "Down_Late"
                                    shutter_settings[s]["triggerHeight"] = target_level  # reset Trigger
                                    shutter_settings[s]["triggerAction"] = down_action  # reset Trigger

                                    await set_shutter_state(
                                        adapter, shutter_settings, shutter_settings[s], target_level, name_device,
                                        "Down Late #25",
                                    )

                                    adapter.log.debug(
                                        f"last automatic Action for {js_str(shutter_settings[s]['shutterName'])}: "
                                        f"{js_str(shutter_settings[s]['lastAutoAction'])}"
                                    )
                                    adapter.log.debug(
                                        f"save current height: {js_str(shutter_settings[s]['currentHeight'])}% "
                                        f"from {js_str(shutter_settings[s]['shutterName'])}"
                                    )

                                    # the shutter is closed first and only then moved to the ventilation height
                                    adapter.create_task(
                                        drive_window_level(
                                            adapter, shutter_settings, shutter_settings[s], target_level,
                                            down_action, name_device,
                                        ),
                                        "driveWindowLevel",
                                    )

                                    await adapter.delay(drive_delay_down_living)
                                else:
                                    adapter.log.info(
                                        "Down Late not moving now due to active alarm: "
                                        f"{js_str(shutter_settings[s]['shutterName'])} "
                                        f"value: {js_str(target_level)}%"
                                    )

            adapter.schedule_job(
                "shutterDownLate",
                f"{down_time_late[1] if len(down_time_late) > 1 else 'undefined'} {down_time_late[0]} * * *",
                _job,
            )
    except Exception as err:  # noqa: BLE001 - as in the original
        adapter.log.error(f"exception catch shutterDownLate [{err}]")
