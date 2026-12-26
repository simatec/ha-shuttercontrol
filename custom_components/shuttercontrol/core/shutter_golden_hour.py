"""Port of src/lib/shutterGoldenHour.ts: golden hour end (up) and golden hour (down) jobs."""

from __future__ import annotations

from typing import Any

from .is_summer_time import check_in_summer_not_down, get_xmas_level
from .js import device_name, js_str, loose_eq, parse_float, round_level, to_number, truthy
from .set_shutter import set_shutter_info, set_shutter_state
from .shutter_alarm import check_frost_alarm, check_pending_alarm
from .window_level import drive_window_level


async def shutter_golden_hour(
    adapter: Any, golden_hour_end: str, golden_hour: str, shutter_settings: list[Any]
) -> None:
    """Schedule the golden hour end (up) and golden hour (down) jobs."""
    drive_delay_up_astro = (
        to_number(adapter.config["driveDelayUpAstro"]) * 1000
        if not loose_eq(adapter.config["driveDelayUpAstro"], 0)
        else 20
    )

    if truthy(golden_hour_end):
        up_time = golden_hour_end.split(":")

        adapter.cancel_job("shutterUpGoldenHourEnd")

        async def _job_up() -> None:
            if shutter_settings is not None:
                # Filter Area goldenhour end
                res_living = [d for d in shutter_settings if d["typeUp"] == "goldenhour End"]
                result = [d for d in res_living if d["enabled"] is True or d["enabled"] == "true"]  # Filter enabled

                for i in range(len(result)):
                    for s in range(len(shutter_settings)):
                        if shutter_settings[s]["shutterName"] == result[i]["shutterName"]:
                            name_device = device_name(shutter_settings[s]["shutterName"])
                            pending_alarm = await check_pending_alarm(adapter, shutter_settings[s])

                            auto_up_state = await adapter.get_state(f"shutters.autoUp.{name_device}")

                            if auto_up_state is not None and auto_up_state.val is True:
                                shutter_height: float = 0

                                if (
                                    shutter_settings[s]["currentAction"] == "sunProtect"
                                    or shutter_settings[s]["currentAction"] == "OpenInSunProtect"
                                ):
                                    shutter_height = parse_float(shutter_settings[s]["heightDownSun"])
                                    shutter_settings[s]["currentAction"] = "sunProtect"
                                else:
                                    shutter_height = parse_float(shutter_settings[s]["heightUp"])
                                    shutter_settings[s]["currentAction"] = "up"

                                # position to return to after an alarm
                                shutter_settings[s]["alarmTriggerLevel"] = shutter_height
                                shutter_settings[s]["alarmTriggerAction"] = shutter_settings[s]["currentAction"]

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
                                            and shutter_settings[s]["autoDrive"] != "onlyDown"
                                            and shutter_settings[s]["autoDrive"] != "off"
                                        )
                                    ):
                                        state = await adapter.get_foreign_state(shutter_settings[s]["name"])

                                        if (
                                            state is not None
                                            and state.val is not None
                                            and round_level(state.val, adapter.config["shutterStateRound"])
                                            != shutter_height
                                        ):
                                            shutter_settings[s]["currentHeight"] = shutter_height
                                            shutter_settings[s]["lastAutoAction"] = "GoldenHour_up"
                                            # reset Trigger
                                            shutter_settings[s]["triggerHeight"] = shutter_settings[s]["currentHeight"]
                                            shutter_settings[s]["triggerAction"] = shutter_settings[s]["currentAction"]

                                            await set_shutter_state(
                                                adapter, shutter_settings, shutter_settings[s], shutter_height,
                                                name_device, "Goldenhour end #5",
                                            )

                                            adapter.log.debug(
                                                "last automatic Action for "
                                                f"{js_str(shutter_settings[s]['shutterName'])}: "
                                                f"{js_str(shutter_settings[s]['lastAutoAction'])}"
                                            )
                                            adapter.log.debug(
                                                f"save current height: {js_str(shutter_settings[s]['currentHeight'])}% "
                                                f"from {js_str(shutter_settings[s]['shutterName'])}"
                                            )
                                        elif (
                                            state is not None
                                            and state.val is not None
                                            and round_level(state.val, adapter.config["shutterStateRound"])
                                            == shutter_height
                                        ):
                                            shutter_settings[s]["currentHeight"] = shutter_height
                                            # reset Trigger
                                            shutter_settings[s]["triggerHeight"] = shutter_settings[s]["currentHeight"]
                                            shutter_settings[s]["triggerAction"] = shutter_settings[s]["currentAction"]

                                            await set_shutter_info(
                                                adapter, shutter_settings, shutter_settings[s], name_device
                                            )

                                            adapter.log.debug(
                                                f"GoldenHour up {js_str(shutter_settings[s]['shutterName'])} already "
                                                f"up at: {js_str(shutter_settings[s]['heightUp'])}% - setting current "
                                                f"action: {js_str(shutter_settings[s]['currentAction'])}"
                                            )
                                    elif shutter_settings[s]["triggerID"] == "":
                                        state = await adapter.get_foreign_state(shutter_settings[s]["name"])

                                        if (
                                            state is not None
                                            and state.val is not None
                                            and round_level(state.val, adapter.config["shutterStateRound"])
                                            != shutter_height
                                        ):
                                            shutter_settings[s]["currentHeight"] = shutter_height
                                            shutter_settings[s]["lastAutoAction"] = "GoldenHour_up"

                                            await set_shutter_state(
                                                adapter, shutter_settings, shutter_settings[s], shutter_height,
                                                name_device, "Goldenhour end #6",
                                            )

                                            adapter.log.debug(
                                                "last automatic Action for "
                                                f"{js_str(shutter_settings[s]['shutterName'])}: "
                                                f"{js_str(shutter_settings[s]['lastAutoAction'])}"
                                            )
                                            adapter.log.debug(
                                                f"save current height: {js_str(shutter_settings[s]['currentHeight'])}% "
                                                f"from {js_str(shutter_settings[s]['shutterName'])}"
                                            )
                                        elif (
                                            state is not None
                                            and state.val is not None
                                            and round_level(state.val, adapter.config["shutterStateRound"])
                                            == shutter_height
                                        ):
                                            shutter_settings[s]["currentHeight"] = shutter_height

                                            await set_shutter_info(
                                                adapter, shutter_settings, shutter_settings[s], name_device
                                            )

                                            adapter.log.debug(
                                                f"GoldenHour up {js_str(shutter_settings[s]['shutterName'])} already "
                                                f"up at: {js_str(shutter_settings[s]['heightUp'])}% - setting current "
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
                                            != shutter_height
                                        ):
                                            shutter_settings[s]["triggerHeight"] = shutter_height
                                            shutter_settings[s]["triggerAction"] = shutter_settings[s]["currentAction"]

                                            adapter.log.info(
                                                f"#7 Will open ID: {js_str(shutter_settings[s]['shutterName'])} value: "
                                                f"{js_str(shutter_height)}% after the window has been closed "
                                            )
                                            adapter.log.debug(f"save new trigger height: {js_str(shutter_height)}%")
                                            adapter.log.debug(
                                                "save new trigger action: "
                                                f"{js_str(shutter_settings[s]['triggerAction'])}"
                                            )
                                        elif (
                                            state is not None
                                            and state.val is not None
                                            and round_level(state.val, adapter.config["shutterStateRound"])
                                            == shutter_height
                                        ):
                                            shutter_settings[s]["triggerHeight"] = shutter_height
                                            shutter_settings[s]["triggerAction"] = shutter_settings[s]["currentAction"]

                                            adapter.log.info(
                                                f"#8 Will open ID: {js_str(shutter_settings[s]['shutterName'])} value: "
                                                f"{js_str(shutter_height)}% after is the value for Goldenhour up"
                                            )
                                            adapter.log.debug(f"save new trigger height: {js_str(shutter_height)}%")
                                            adapter.log.debug(
                                                "save new trigger action: "
                                                f"{js_str(shutter_settings[s]['triggerAction'])}"
                                            )
                                else:
                                    adapter.log.info(
                                        "Goldenhour up not moving now due to active alarm: "
                                        f"{js_str(shutter_settings[s]['shutterName'])} value: {js_str(shutter_height)}%"
                                    )
                                await adapter.delay(drive_delay_up_astro)

        adapter.schedule_job(
            "shutterUpGoldenHourEnd", f"{up_time[1] if len(up_time) > 1 else 'undefined'} {up_time[0]} * * *", _job_up
        )

    if truthy(golden_hour):
        down_time = golden_hour.split(":")

        adapter.cancel_job("shutterDownGoldenHour")

        async def _job_down() -> None:
            if shutter_settings is not None:
                res_living = [d for d in shutter_settings if d["typeDown"] == "goldenhour"]  # Filter Area Goldenhour
                result = [d for d in res_living if d["enabled"] is True or d["enabled"] == "true"]  # Filter enabled

                for i in range(len(result)):
                    for s in range(len(shutter_settings)):
                        if shutter_settings[s]["shutterName"] == result[i]["shutterName"]:
                            in_summer_not_down = await check_in_summer_not_down(adapter, shutter_settings[s])
                            xmas_level = await get_xmas_level(adapter, shutter_settings[s])
                            name_device = device_name(shutter_settings[s]["shutterName"])

                            pending_alarm = await check_pending_alarm(adapter, shutter_settings[s])
                            status_alarm_frost = await check_frost_alarm(adapter, shutter_settings[s])

                            target_level: float = 0
                            down_action = "down"

                            between_time = adapter.config["betweenPositionTime"]
                            if isinstance(between_time, str) and adapter.now().strftime("%H:%M") < between_time:
                                # between Position Level
                                target_level = (
                                    parse_float(shutter_settings[s]["betweenPositionLevel"])
                                    if loose_eq(shutter_settings[s]["betweenPosition"], True)
                                    else parse_float(shutter_settings[s]["heightDown"])
                                )
                                down_action = (
                                    "middle" if loose_eq(shutter_settings[s]["betweenPosition"], True) else "down"
                                )
                            else:
                                target_level = parse_float(shutter_settings[s]["heightDown"])
                                down_action = "down"

                            # xmas level or standard down level
                            target_level = xmas_level if xmas_level > -1 else target_level
                            down_action = "Xmas" if xmas_level > -1 else down_action

                            # position to return to after an alarm - stored below only if the shutter is really
                            # driven (or waits for an alarm)
                            alarm_trigger_level = target_level
                            alarm_trigger_action = down_action

                            # overwrite target position and downAction if frost alarm is set.
                            if (
                                loose_eq(status_alarm_frost, True)
                                and loose_eq(shutter_settings[s]["enableAlarmFrost"], True)
                            ):
                                target_level = parse_float(adapter.config["alarmFrostLevel"])
                                down_action = "frost"

                            if not truthy(in_summer_not_down):
                                auto_down_state = await adapter.get_state(f"shutters.autoDown.{name_device}")

                                if auto_down_state is not None and auto_down_state.val is True:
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
                                                shutter_settings[s]["currentAction"] = down_action
                                                shutter_settings[s]["lastAutoAction"] = "GoldenHour_down"
                                                shutter_settings[s]["triggerHeight"] = target_level  # reset Trigger
                                                shutter_settings[s]["triggerAction"] = down_action  # reset Trigger

                                                await set_shutter_state(
                                                    adapter, shutter_settings, shutter_settings[s], target_level,
                                                    name_device, "Goldenhour #8",
                                                )

                                                adapter.log.debug(
                                                    "last automatic Action for "
                                                    f"{js_str(shutter_settings[s]['shutterName'])}: "
                                                    f"{js_str(shutter_settings[s]['lastAutoAction'])}"
                                                )
                                                adapter.log.debug(
                                                    "save current height: "
                                                    f"{js_str(shutter_settings[s]['currentHeight'])}% "
                                                    f"from {js_str(shutter_settings[s]['shutterName'])}"
                                                )
                                            elif (
                                                state is not None
                                                and state.val is not None
                                                and round_level(state.val, adapter.config["shutterStateRound"])
                                                == target_level
                                            ):
                                                shutter_settings[s]["currentHeight"] = target_level
                                                shutter_settings[s]["currentAction"] = down_action

                                                await set_shutter_info(
                                                    adapter, shutter_settings, shutter_settings[s], name_device
                                                )

                                                adapter.log.debug(
                                                    f"GoldenHour down {js_str(shutter_settings[s]['shutterName'])} "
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
                                                shutter_settings[s]["currentAction"] = down_action
                                                shutter_settings[s]["lastAutoAction"] = "GoldenHour_down"

                                                await set_shutter_state(
                                                    adapter, shutter_settings, shutter_settings[s], target_level,
                                                    name_device, "Goldenhour #9",
                                                )

                                                adapter.log.debug(
                                                    "last automatic Action for "
                                                    f"{js_str(shutter_settings[s]['shutterName'])}: "
                                                    f"{js_str(shutter_settings[s]['lastAutoAction'])}"
                                                )
                                                adapter.log.debug(
                                                    "save current height: "
                                                    f"{js_str(shutter_settings[s]['currentHeight'])}% "
                                                    f"from {js_str(shutter_settings[s]['shutterName'])}"
                                                )
                                            elif (
                                                state is not None
                                                and state.val is not None
                                                and round_level(state.val, adapter.config["shutterStateRound"])
                                                == target_level
                                            ):
                                                shutter_settings[s]["currentHeight"] = target_level
                                                shutter_settings[s]["currentAction"] = down_action

                                                await set_shutter_info(
                                                    adapter, shutter_settings, shutter_settings[s], name_device
                                                )

                                                adapter.log.debug(
                                                    f"GoldenHour down {js_str(shutter_settings[s]['shutterName'])} "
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
                                                shutter_settings[s]["triggerAction"] = down_action

                                                adapter.log.info(
                                                    f"#7 Will close ID: {js_str(shutter_settings[s]['shutterName'])} "
                                                    f"value: {js_str(target_level)}% after the window has been closed "
                                                )
                                                adapter.log.debug(f"save new trigger height: {js_str(target_level)}%")
                                                adapter.log.debug(
                                                    "save new trigger action: "
                                                    f"{js_str(shutter_settings[s]['triggerAction'])}"
                                                )
                                        await adapter.delay(drive_delay_up_astro)
                                    else:
                                        adapter.log.info(
                                            "Goldenhour down not moving now due to active alarm: "
                                            f"{js_str(shutter_settings[s]['shutterName'])} "
                                            f"value: {js_str(target_level)}%"
                                        )

        adapter.schedule_job(
            "shutterDownGoldenHour",
            f"{down_time[1] if len(down_time) > 1 else 'undefined'} {down_time[0]} * * *",
            _job_down,
        )
