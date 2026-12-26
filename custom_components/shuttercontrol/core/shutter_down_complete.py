"""Port of src/lib/shutterDownComplete.ts: close the shutters that are still at the between position."""

from __future__ import annotations

from typing import Any

from .is_summer_time import check_in_summer_not_down, get_xmas_level
from .js import device_name, js_str, loose_eq, parse_float, round_level, to_number, truthy
from .set_shutter import set_shutter_info, set_shutter_state
from .shutter_alarm import check_frost_alarm, check_pending_alarm
from .window_level import drive_window_level


async def shutter_down_complete(adapter: Any, delay_down: float, shutter_settings: list[Any]) -> None:
    """Schedule the complete down drive at the end of the between position time."""
    try:
        # there is no own setting for the down delay: use the delay of the living area like shutterDownLate.js
        drive_delay_down_living = (
            to_number(adapter.config["driveDelayUpLiving"]) * 1000
            if not loose_eq(adapter.config["driveDelayUpLiving"], 0)
            else 20
        )
        down_time_complete = adapter.config["betweenPositionTime"].split(":")

        adapter.log.debug(f"complete down at {js_str(adapter.config['betweenPositionTime'])}")

        adapter.cancel_job("shutterDownComplete")

        async def _job() -> None:
            nonlocal delay_down
            # as in the original the delay is multiplied again on every run of the job
            delay_down = to_number(delay_down) * drive_delay_down_living

            if shutter_settings is not None:
                # Filter Area Living
                res_living = [d for d in shutter_settings if loose_eq(d["betweenPosition"], True)]
                result = [d for d in res_living if d["enabled"] is True or d["enabled"] == "true"]  # Filter enabled

                for i in range(len(result)):
                    for s in range(len(shutter_settings)):
                        if (
                            shutter_settings[s]["shutterName"] == result[i]["shutterName"]
                            and shutter_settings[s]["currentAction"] == "middle"
                        ):
                            in_summer_not_down = await check_in_summer_not_down(adapter, shutter_settings[s])
                            xmas_level = await get_xmas_level(adapter, shutter_settings[s])
                            target_level: float = 0
                            down_action = "down"

                            pending_alarm = await check_pending_alarm(adapter, shutter_settings[s])
                            status_alarm_frost = await check_frost_alarm(adapter, shutter_settings[s])

                            # xmas level or standard down level
                            target_level = (
                                xmas_level if xmas_level > -1 else parse_float(shutter_settings[s]["heightDown"])
                            )
                            # xmas Action or standard down Action
                            down_action = "Xmas" if xmas_level > -1 else down_action

                            # position to return to after an alarm - stored below only if the shutter is really
                            # driven (or waits for an alarm)
                            alarm_trigger_level = target_level
                            alarm_trigger_action = down_action

                            # overwrite target position and downAction if frost alarm is set.
                            if (
                                loose_eq(status_alarm_frost, True)
                                and loose_eq(shutter_settings[s]["enableAlarmFrost"], True)
                                and down_action != "Xmas"
                            ):
                                target_level = parse_float(adapter.config["alarmFrostLevel"])
                                down_action = "frost"

                            if not truthy(in_summer_not_down):
                                name_device = device_name(shutter_settings[s]["shutterName"])

                                auto_down_state = await adapter.get_state(f"shutters.autoDown.{name_device}")

                                if auto_down_state is not None and truthy(auto_down_state.val):
                                    shutter_settings[s]["alarmTriggerLevel"] = alarm_trigger_level
                                    shutter_settings[s]["alarmTriggerAction"] = alarm_trigger_action

                                    if not pending_alarm:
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

                                        if (
                                            current_value == must_value
                                            or current_value == must_value_tilted
                                            or (
                                                current_value != must_value
                                                and current_value != must_value_tilted
                                                and shutter_settings[s]["autoDrive"] != "onlyUp"
                                                and shutter_settings[s]["autoDrive"] != "off"
                                            )
                                        ):
                                            state = await adapter.get_foreign_state(shutter_settings[s]["name"])

                                            if (
                                                state is not None
                                                and state.val is not None
                                                and round_level(state.val, adapter.config["shutterStateRound"])
                                                != target_level
                                            ):
                                                shutter_settings[s]["currentHeight"] = target_level
                                                shutter_settings[s]["currentAction"] = "down"
                                                shutter_settings[s]["lastAutoAction"] = "Down_Complete"
                                                shutter_settings[s]["triggerHeight"] = target_level  # reset Trigger
                                                shutter_settings[s]["triggerAction"] = "down"  # reset Trigger

                                                await set_shutter_state(
                                                    adapter, shutter_settings, shutter_settings[s], target_level,
                                                    name_device, "Complete Down #12",
                                                )

                                                adapter.log.debug(
                                                    "last automatic Action for "
                                                    f"{js_str(shutter_settings[s]['shutterName'])}: "
                                                    f"{js_str(shutter_settings[s]['lastAutoAction'])}"
                                                )
                                            elif (
                                                state is not None
                                                and state.val is not None
                                                and round_level(state.val, adapter.config["shutterStateRound"])
                                                == target_level
                                            ):
                                                shutter_settings[s]["currentHeight"] = target_level
                                                shutter_settings[s]["currentAction"] = "down"

                                                await set_shutter_info(
                                                    adapter, shutter_settings, shutter_settings[s], name_device
                                                )

                                                adapter.log.debug(
                                                    f"Complete down {js_str(shutter_settings[s]['shutterName'])} "
                                                    f"already down at: {js_str(target_level)}% - setting current "
                                                    f"action: {js_str(shutter_settings[s]['currentAction'])}"
                                                )

                                            # the shutter is closed first and only then moved to the ventilation height
                                            adapter.create_task(
                                                drive_window_level(
                                                    adapter, shutter_settings, shutter_settings[s], target_level,
                                                    down_action, name_device,
                                                ),
                                                "driveWindowLevel",
                                            )
                                        elif shutter_settings[s]["triggerID"] == "":
                                            state = await adapter.get_foreign_state(shutter_settings[s]["name"])

                                            if (
                                                state is not None
                                                and state.val is not None
                                                and round_level(state.val, adapter.config["shutterStateRound"])
                                                != target_level
                                            ):
                                                shutter_settings[s]["currentHeight"] = target_level
                                                shutter_settings[s]["currentAction"] = "down"
                                                shutter_settings[s]["lastAutoAction"] = "Down_Complete"

                                                await set_shutter_state(
                                                    adapter, shutter_settings, shutter_settings[s], target_level,
                                                    name_device, "Complete Down #13",
                                                )

                                                adapter.log.debug(
                                                    "last automatic Action for "
                                                    f"{js_str(shutter_settings[s]['shutterName'])}: "
                                                    f"{js_str(shutter_settings[s]['lastAutoAction'])}"
                                                )
                                            elif (
                                                state is not None
                                                and state.val is not None
                                                and round_level(state.val, adapter.config["shutterStateRound"])
                                                == target_level
                                            ):
                                                shutter_settings[s]["currentHeight"] = target_level
                                                shutter_settings[s]["currentAction"] = "down"

                                                await set_shutter_info(
                                                    adapter, shutter_settings, shutter_settings[s], name_device
                                                )

                                                adapter.log.debug(
                                                    f"Complete down {js_str(shutter_settings[s]['shutterName'])} "
                                                    f"already down at: {js_str(target_level)}% - setting current "
                                                    f"action: {js_str(shutter_settings[s]['currentAction'])}"
                                                )
                                        elif (
                                            current_value != must_value
                                            and current_value != must_value_tilted
                                            and loose_eq(shutter_settings[s]["driveAfterClose"], True)
                                        ):
                                            state = await adapter.get_foreign_state(shutter_settings[s]["name"])

                                            if (
                                                state is not None
                                                and state.val is not None
                                                and round_level(state.val, adapter.config["shutterStateRound"])
                                                != target_level
                                            ):
                                                shutter_settings[s]["triggerHeight"] = target_level
                                                shutter_settings[s]["triggerAction"] = "down"

                                                adapter.log.info(
                                                    f"#14 Will close ID: {js_str(shutter_settings[s]['shutterName'])} "
                                                    f"value: {js_str(target_level)}% after the window has been closed "
                                                )
                                                adapter.log.debug(f"save new trigger height: {js_str(target_level)}%")
                                                adapter.log.debug(
                                                    "save new trigger action: "
                                                    f"{js_str(shutter_settings[s]['triggerAction'])}"
                                                )
                                        await adapter.delay(delay_down)
                                    else:
                                        adapter.log.info(
                                            "Down Complete not moving now due to active alarm: "
                                            f"{js_str(shutter_settings[s]['shutterName'])} "
                                            f"value: {js_str(target_level)}%"
                                        )

        adapter.schedule_job(
            "shutterDownComplete",
            f"{down_time_complete[1] if len(down_time_complete) > 1 else 'undefined'} {down_time_complete[0]} * * *",
            _job,
        )
    except Exception as err:  # noqa: BLE001 - as in the original
        adapter.log.error(f"exception catch shutterDownComplete [{err}]")
