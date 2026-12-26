"""Port of src/lib/elevationDown.ts: close shutters when the sun elevation falls below their value."""

from __future__ import annotations

from typing import Any

from .is_summer_time import check_in_summer_not_down, get_xmas_level
from .js import device_name, js_str, loose_eq, parse_float, round_level, to_number, truthy
from .set_shutter import set_shutter_info, set_shutter_state
from .shutter_alarm import check_frost_alarm, check_pending_alarm
from .sun_protect import sun_protect
from .window_level import drive_window_level


async def elevation_down(
    adapter: Any, elevation: float, azimuth: float, shutter_settings: list[Any]
) -> list[Any] | None:
    """Close the shutters of type elevation."""
    if shutter_settings is not None:
        drive_delay_up_astro = (
            to_number(adapter.config["driveDelayUpAstro"]) * 1000
            if not loose_eq(adapter.config["driveDelayUpAstro"], 0)
            else 20
        )
        res_living = [d for d in shutter_settings if d["typeDown"] == "elevation"]
        result = [d for d in res_living if d["enabled"] is True or d["enabled"] == "true"]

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

                    # between Position Level
                    between_time = adapter.config["betweenPositionTime"]
                    if isinstance(between_time, str) and adapter.now().strftime("%H:%M") < between_time:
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
                        truthy(status_alarm_frost)
                        and loose_eq(shutter_settings[s]["enableAlarmFrost"], True)
                        and down_action != "Xmas"
                    ):
                        target_level = parse_float(adapter.config["alarmFrostLevel"])
                        down_action = "frost"
                    if not truthy(in_summer_not_down):
                        auto_down_state = await adapter.get_state(f"shutters.autoDown.{name_device}")

                        if auto_down_state is not None and auto_down_state.val is True:
                            elevation_end = to_number(shutter_settings[s]["elevation"]) - 1

                            if (
                                to_number(elevation) <= to_number(shutter_settings[s]["elevation"])
                                and to_number(elevation) >= elevation_end
                                and shutter_settings[s]["currentAction"] != "down"
                                and to_number(azimuth) > 180
                            ):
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
                                            shutter_settings[s]["lastAutoAction"] = "Elevation_down"
                                            shutter_settings[s]["triggerHeight"] = target_level  # reset Trigger
                                            shutter_settings[s]["triggerAction"] = down_action  # reset Trigger

                                            await set_shutter_state(
                                                adapter, shutter_settings, shutter_settings[s], target_level,
                                                name_device, "Elevation Down #3",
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
                                            == target_level
                                        ):
                                            shutter_settings[s]["currentHeight"] = target_level
                                            shutter_settings[s]["currentAction"] = down_action

                                            await set_shutter_info(
                                                adapter, shutter_settings, shutter_settings[s], name_device
                                            )

                                            adapter.log.debug(
                                                f"Elevation down {js_str(shutter_settings[s]['shutterName'])} already "
                                                f"down at: {js_str(target_level)}% - setting current action: "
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
                                            and round_level(state.val, adapter.config["shutterStateRound"])
                                            != target_level
                                        ):
                                            shutter_settings[s]["currentHeight"] = target_level
                                            shutter_settings[s]["currentAction"] = down_action
                                            shutter_settings[s]["lastAutoAction"] = "Elevation_down"

                                            await set_shutter_state(
                                                adapter, shutter_settings, shutter_settings[s], target_level,
                                                name_device, "Elevation Down #4",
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
                                            == target_level
                                        ):
                                            shutter_settings[s]["currentHeight"] = target_level
                                            shutter_settings[s]["currentAction"] = down_action

                                            adapter.log.debug(
                                                f"elevation down {js_str(shutter_settings[s]['shutterName'])} already "
                                                f"down at: {js_str(target_level)}% - setting current action: "
                                                f"{js_str(shutter_settings[s]['currentAction'])}"
                                            )

                                            await set_shutter_info(
                                                adapter, shutter_settings, shutter_settings[s], name_device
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
                                                f"#5 Will close ID: {js_str(shutter_settings[s]['shutterName'])} "
                                                f"value: {js_str(target_level)}% after the window has been closed"
                                            )
                                            adapter.log.debug(f"save new trigger height: {js_str(target_level)}%")
                                            adapter.log.debug(
                                                "save new trigger action: "
                                                f"{js_str(shutter_settings[s]['triggerAction'])}"
                                            )
                                    else:
                                        adapter.log.info(
                                            "Elevation down not moving now due to active alarm: "
                                            f"{js_str(shutter_settings[s]['shutterName'])} "
                                            f"value: {js_str(target_level)}%"
                                        )
                                        shutter_settings[s]["alarmTriggerLevel"] = target_level
                                        shutter_settings[s]["alarmTriggerAction"] = down_action
                                    await adapter.delay(drive_delay_up_astro)
                                else:
                                    adapter.log.info(
                                        "Elevation down not moving now due to active alarm: "
                                        f"{js_str(shutter_settings[s]['shutterName'])} value: {js_str(target_level)}%"
                                    )

        def _after_drive() -> None:
            if to_number(elevation) <= to_number(adapter.config["sunProtEndElevation"]):
                adapter.create_task(sun_protect(adapter, elevation, azimuth, shutter_settings), "sunProtect")

        adapter.set_timeout(_after_drive, 120000)
        return shutter_settings
    return None
