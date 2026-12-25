"""Scheduled down drive of an own area. Not part of the original, it does the same as shutter_down_sleep.py."""

from __future__ import annotations

from typing import Any

from .areas import area_name, area_token
from .is_summer_time import check_in_summer_not_down, get_xmas_level
from .js import device_name, js_str, loose_eq, parse_float, round_level, to_number, truthy
from .set_shutter import set_shutter_info, set_shutter_state
from .shutter_alarm import check_frost_alarm, check_pending_alarm
from .window_level import drive_window_level


async def _drive_shutter_down_area(
    adapter: Any,
    area_down_time: str,
    auto_str: str | bool,
    shutter_settings: list[Any],
    area: str,
    area_type: str,
    drive_delay: float,
    timeout_auto: float,
) -> list[Any] | None:
    name = area_name(adapter.config, area_token(area))
    if shutter_settings is not None:
        res_area = [d for d in shutter_settings if d["typeDown"] == area_type]  # Filter Area
        result = [d for d in res_area if d["enabled"] is True or d["enabled"] == "true"]  # Filter enabled

        number = 0

        if area_type == area:
            for _ in range(len(result)):
                number += 1
            timeout_auto = number * drive_delay

        for i in range(len(result)):
            for s in range(len(shutter_settings)):
                if shutter_settings[s]["shutterName"] == result[i]["shutterName"]:
                    in_summer_not_down = await check_in_summer_not_down(adapter, shutter_settings[s])
                    xmas_level = await get_xmas_level(adapter, shutter_settings[s])

                    target_level: float = 0
                    down_action = "down"

                    pending_alarm = await check_pending_alarm(adapter, shutter_settings[s])
                    status_alarm_frost = await check_frost_alarm(adapter, shutter_settings[s])

                    between_time = adapter.config["betweenPositionTime"]
                    if isinstance(between_time, str) and adapter.now().strftime("%H:%M") < between_time:
                        # between Position Level
                        target_level = (
                            parse_float(shutter_settings[s]["betweenPositionLevel"])
                            if loose_eq(shutter_settings[s]["betweenPosition"], True)
                            else parse_float(shutter_settings[s]["heightDown"])
                        )
                        down_action = "middle" if loose_eq(shutter_settings[s]["betweenPosition"], True) else "down"
                    else:
                        target_level = parse_float(shutter_settings[s]["heightDown"])
                        down_action = "down"

                    # xmas level or standard down level
                    target_level = xmas_level if xmas_level > -1 else target_level
                    down_action = "Xmas" if xmas_level > -1 else down_action

                    # position to return to after an alarm - stored below only if the shutter is really driven
                    # (or waits for an alarm)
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
                                        and round_level(state.val, adapter.config["shutterStateRound"]) != target_level
                                    ):
                                        shutter_settings[s]["currentHeight"] = target_level
                                        shutter_settings[s]["currentAction"] = down_action
                                        shutter_settings[s]["lastAutoAction"] = f"Down_{area_token(area)}Time"
                                        shutter_settings[s]["triggerHeight"] = target_level  # reset Trigger
                                        shutter_settings[s]["triggerAction"] = down_action  # reset Trigger

                                        await set_shutter_state(
                                            adapter, shutter_settings, shutter_settings[s], target_level, name_device,
                                            f"{name} down #26",
                                        )

                                        adapter.log.debug(
                                            f"last automatic Action for {js_str(shutter_settings[s]['shutterName'])}: "
                                            f"{js_str(shutter_settings[s]['lastAutoAction'])}"
                                        )
                                        adapter.log.debug(
                                            f"shutterDownArea #1 {js_str(shutter_settings[s]['shutterName'])} "
                                            f"old height: {js_str(shutter_settings[s]['oldHeight'])}% "
                                            f"new height: {js_str(target_level)}%"
                                        )
                                    elif (
                                        state is not None
                                        and state.val is not None
                                        and round_level(state.val, adapter.config["shutterStateRound"]) == target_level
                                    ):
                                        shutter_settings[s]["currentHeight"] = target_level
                                        shutter_settings[s]["currentAction"] = down_action
                                        shutter_settings[s]["triggerHeight"] = target_level  # reset Trigger
                                        shutter_settings[s]["triggerAction"] = down_action  # reset Trigger

                                        await set_shutter_info(
                                            adapter, shutter_settings, shutter_settings[s], name_device
                                        )

                                        adapter.log.debug(
                                            f"shutterDownArea #1 {js_str(shutter_settings[s]['shutterName'])} "
                                            f"already down at: {js_str(target_level)}% - setting current action: "
                                            f"{js_str(shutter_settings[s]['currentAction'])}"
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
                                        and round_level(state.val, adapter.config["shutterStateRound"]) != target_level
                                    ):
                                        shutter_settings[s]["currentHeight"] = target_level
                                        shutter_settings[s]["currentAction"] = down_action
                                        shutter_settings[s]["lastAutoAction"] = f"Down_{area_token(area)}Time"

                                        await set_shutter_state(
                                            adapter, shutter_settings, shutter_settings[s], target_level, name_device,
                                            f"{name} down #27",
                                        )

                                        adapter.log.debug(
                                            f"last automatic Action for {js_str(shutter_settings[s]['shutterName'])}: "
                                            f"{js_str(shutter_settings[s]['lastAutoAction'])}"
                                        )
                                        adapter.log.debug(
                                            f"shutterDownArea #2 {js_str(shutter_settings[s]['shutterName'])} "
                                            f"old height: {js_str(shutter_settings[s]['oldHeight'])}% "
                                            f"new height: {js_str(target_level)}%"
                                        )
                                    elif (
                                        state is not None
                                        and state.val is not None
                                        and round_level(state.val, adapter.config["shutterStateRound"]) == target_level
                                    ):
                                        shutter_settings[s]["currentHeight"] = target_level
                                        shutter_settings[s]["currentAction"] = down_action

                                        await set_shutter_info(
                                            adapter, shutter_settings, shutter_settings[s], name_device
                                        )

                                        adapter.log.debug(
                                            f"shutterDownArea #2 {js_str(shutter_settings[s]['shutterName'])} "
                                            f"already down at: {js_str(target_level)}% - setting current action: "
                                            f"{js_str(shutter_settings[s]['currentAction'])}"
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
                                        and round_level(state.val, adapter.config["shutterStateRound"]) != target_level
                                    ):
                                        shutter_settings[s]["triggerHeight"] = target_level
                                        shutter_settings[s]["triggerAction"] = down_action

                                        adapter.log.info(
                                            f"#28 Will close ID: {js_str(shutter_settings[s]['shutterName'])} value: "
                                            f"{js_str(target_level)}% after the window has been closed"
                                        )
                                        adapter.log.debug(
                                            f"save new trigger height: {js_str(shutter_settings[s]['triggerHeight'])}%"
                                        )
                                        adapter.log.debug(
                                            f"save new trigger action: {js_str(shutter_settings[s]['triggerAction'])}"
                                        )
                                await adapter.delay(drive_delay)
                            else:
                                adapter.log.info(
                                    f"Down {name} not moving now due to active alarm: "
                                    f"{js_str(shutter_settings[s]['shutterName'])} value: {js_str(target_level)}%"
                                )
        # start the auto group after the shutters of the area
        if loose_eq(auto_str, True) and area_type == area:
            await adapter.delay(timeout_auto)
            area_type = f"{area}-auto"
            adapter.create_task(
                _drive_shutter_down_area(
                    adapter, area_down_time, auto_str, shutter_settings, area, area_type,
                    drive_delay, timeout_auto,
                ),
                "driveshutterDownArea",
            )
        else:
            return shutter_settings
    return None


async def shutter_down_area(
    adapter: Any,
    area: str,
    area_down_time: str,
    delay_down: float,
    auto_str: str | bool,
    shutter_settings: list[Any],
) -> None:
    """Schedule the down drive of an own area. delay_down: number of shutters that drive before."""
    token = area_token(area)
    job_name = f"shutterDown{token}"
    drive_delay = (
        to_number(adapter.config[f"driveDelayUp{token}"]) * 1000
        if not loose_eq(adapter.config[f"driveDelayUp{token}"], 0)
        else 20
    )
    drive_delay_up_living = (
        to_number(adapter.config["driveDelayUpLiving"]) * 1000
        if not loose_eq(adapter.config["driveDelayUpLiving"], 0)
        else 20
    )

    area_down_time = adapter.config[f"W_shutterDown{token}"] if area_down_time is None else area_down_time

    down_time = area_down_time.split(":")
    timeout_auto = 0

    adapter.cancel_job(job_name)

    async def _job() -> None:
        await adapter.delay(to_number(delay_down) * drive_delay_up_living)
        adapter.create_task(
            _drive_shutter_down_area(
                adapter, area_down_time, auto_str, shutter_settings, area, area,
                drive_delay, timeout_auto,
            ),
            "driveshutterDownArea",
        )

    adapter.schedule_job(
        job_name, f"{down_time[1] if len(down_time) > 1 else 'undefined'} {down_time[0]} * * *", _job
    )
