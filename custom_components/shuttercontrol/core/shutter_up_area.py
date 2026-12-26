"""Scheduled up drive of an own area. Not part of the original, it does the same as shutter_up_sleep.py."""

from __future__ import annotations

from typing import Any

from .areas import area_name, area_token
from .js import device_name, js_str, loose_eq, parse_float, round_level, to_number
from .set_shutter import set_shutter_info, set_shutter_state
from .shutter_alarm import check_pending_alarm


async def _drive_shutter_up_area(
    adapter: Any,
    area_up_time: str,
    auto_str: str | bool,
    shutter_settings: list[Any],
    area: str,
    area_type: str,
    drive_delay: float,
    timeout_auto: float,
    no_go_delay: float,
) -> list[Any] | None:
    name = area_name(adapter.config, area_token(area))
    if shutter_settings is not None:
        adapter.log.debug(f"{name}-type: {area_type}")

        res_area = [d for d in shutter_settings if d["typeUp"] == area_type]  # Filter Area
        result = [d for d in res_area if d["enabled"] is True or d["enabled"] == "true"]  # Filter enabled

        number = 0

        if area_type == area:
            for _ in range(len(result)):
                number += 1
            timeout_auto = number * drive_delay if number != 0 else drive_delay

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

                        # saving current required values to alarmtrigger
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
                                    and round_level(state.val, adapter.config["shutterStateRound"]) != shutter_height
                                    and adapter.now_ms() >= (state.lc + no_go_delay)
                                ):
                                    shutter_settings[s]["currentHeight"] = shutter_height
                                    shutter_settings[s]["lastAutoAction"] = f"up_{area_token(area)}Time"
                                    # reset Trigger
                                    shutter_settings[s]["triggerHeight"] = shutter_settings[s]["currentHeight"]
                                    # reset Trigger
                                    shutter_settings[s]["triggerAction"] = shutter_settings[s]["currentAction"]

                                    await set_shutter_state(
                                        adapter, shutter_settings, shutter_settings[s], shutter_height, name_device,
                                        f"{name} up #21",
                                    )

                                    adapter.log.debug(
                                        f"last automatic Action for {js_str(shutter_settings[s]['shutterName'])}: "
                                        f"{js_str(shutter_settings[s]['lastAutoAction'])}"
                                    )
                                    adapter.log.debug(
                                        f"shutterUpArea #1 {js_str(shutter_settings[s]['shutterName'])} old height: "
                                        f"{js_str(shutter_settings[s]['oldHeight'])}% new height: "
                                        f"{js_str(shutter_height)}%"
                                    )
                                elif (
                                    state is not None
                                    and state.val is not None
                                    and round_level(state.val, adapter.config["shutterStateRound"]) == shutter_height
                                    and adapter.now_ms() >= (state.lc + no_go_delay)
                                ):
                                    shutter_settings[s]["currentHeight"] = shutter_height
                                    # reset Trigger
                                    shutter_settings[s]["triggerHeight"] = shutter_settings[s]["currentHeight"]
                                    # reset Trigger
                                    shutter_settings[s]["triggerAction"] = shutter_settings[s]["currentAction"]

                                    await set_shutter_info(adapter, shutter_settings, shutter_settings[s], name_device)

                                    adapter.log.debug(
                                        f"shutterUpArea #1 {js_str(shutter_settings[s]['shutterName'])} already up "
                                        "at: "
                                        f"{js_str(shutter_height)}% - setting current action: "
                                        f"{js_str(shutter_settings[s]['currentAction'])}"
                                    )
                            elif shutter_settings[s]["triggerID"] == "":
                                state = await adapter.get_foreign_state(shutter_settings[s]["name"])

                                if (
                                    state is not None
                                    and state.val is not None
                                    and round_level(state.val, adapter.config["shutterStateRound"]) != shutter_height
                                    and adapter.now_ms() >= (state.lc + no_go_delay)
                                ):
                                    shutter_settings[s]["currentHeight"] = shutter_height
                                    shutter_settings[s]["lastAutoAction"] = f"up_{area_token(area)}Time"

                                    await set_shutter_state(
                                        adapter, shutter_settings, shutter_settings[s], shutter_height, name_device,
                                        f"{name} up #22",
                                    )

                                    adapter.log.debug(
                                        f"last automatic Action for {js_str(shutter_settings[s]['shutterName'])}: "
                                        f"{js_str(shutter_settings[s]['lastAutoAction'])}"
                                    )
                                    adapter.log.debug(
                                        f"shutterUpArea #2 {js_str(shutter_settings[s]['shutterName'])} old height: "
                                        f"{js_str(shutter_settings[s]['oldHeight'])}% new height: "
                                        f"{js_str(shutter_height)}%"
                                    )
                                elif (
                                    state is not None
                                    and state.val is not None
                                    and round_level(state.val, adapter.config["shutterStateRound"]) == shutter_height
                                    and adapter.now_ms() >= (state.lc + no_go_delay)
                                ):
                                    shutter_settings[s]["currentHeight"] = shutter_height

                                    await set_shutter_info(adapter, shutter_settings, shutter_settings[s], name_device)

                                    adapter.log.debug(
                                        f"shutterUpArea #2 {js_str(shutter_settings[s]['shutterName'])} already up "
                                        "at: "
                                        f"{js_str(shutter_height)}% - setting current action: "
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
                                    and round_level(state.val, adapter.config["shutterStateRound"]) != shutter_height
                                ):
                                    shutter_settings[s]["triggerHeight"] = shutter_height
                                    shutter_settings[s]["triggerAction"] = shutter_settings[s]["currentAction"]

                                    adapter.log.info(
                                        f"#23 Will open ID: {js_str(shutter_settings[s]['shutterName'])} value: "
                                        f"{js_str(shutter_height)}% after the window has been closed"
                                    )
                                    adapter.log.debug(f"save new trigger height: {js_str(shutter_height)}%")
                                    adapter.log.debug(
                                        f"save new trigger action: {js_str(shutter_settings[s]['triggerAction'])}"
                                    )
                                elif (
                                    state is not None
                                    and state.val is not None
                                    and round_level(state.val, adapter.config["shutterStateRound"]) == shutter_height
                                ):
                                    shutter_settings[s]["triggerHeight"] = shutter_height
                                    shutter_settings[s]["triggerAction"] = shutter_settings[s]["currentAction"]

                                    adapter.log.info(
                                        f"#24 Will open ID: {js_str(shutter_settings[s]['shutterName'])} value: "
                                        f"{js_str(shutter_height)}% after is the value for {name} up"
                                    )
                                    adapter.log.debug(f"save new trigger height: {js_str(shutter_height)}%")
                                    adapter.log.debug(
                                        f"save new trigger action: {js_str(shutter_settings[s]['triggerAction'])}"
                                    )
                        else:
                            adapter.log.info(
                                f"{name} up not moving now due to active alarm: "
                                f"{js_str(shutter_settings[s]['shutterName'])} value: {js_str(shutter_height)}%"
                            )
                        await adapter.delay(drive_delay)
        adapter.log.debug(f"Adapter Auto-{name} is: {js_str(auto_str)}")

        # start the auto group after the shutters of the area
        if (auto_str is True or auto_str == "true") and area_type == area:
            await adapter.delay(timeout_auto)
            area_type = f"{area}-auto"
            adapter.create_task(
                _drive_shutter_up_area(
                    adapter, area_up_time, auto_str, shutter_settings, area, area_type,
                    drive_delay, timeout_auto, no_go_delay,
                ),
                "driveshutterUpArea",
            )
        else:
            return shutter_settings
    return None


async def shutter_up_area(
    adapter: Any,
    area: str,
    area_up_time: str | None,
    delay_up: float,
    auto_str: str | bool,
    shutter_settings: list[Any],
) -> None:
    """Schedule the up drive of an own area. delay_up: number of shutters that drive before."""
    token = area_token(area)
    job_name = f"shutterUp{token}"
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
    no_go_delay = to_number(adapter.config["noGoTime"]) * 1000 * 60

    area_up_time = adapter.config[f"W_shutterUp{token}Max"] if area_up_time is None else area_up_time

    up_time = area_up_time.split(":")
    timeout_auto = 0

    adapter.cancel_job(job_name)

    async def _job() -> None:
        await adapter.delay(to_number(delay_up) * drive_delay_up_living)
        adapter.create_task(
            _drive_shutter_up_area(
                adapter, area_up_time, auto_str, shutter_settings, area, area,
                drive_delay, timeout_auto, no_go_delay,
            ),
            "driveshutterUpArea",
        )

    adapter.schedule_job(
        job_name, f"{up_time[1] if len(up_time) > 1 else 'undefined'} {up_time[0]} * * *", _job
    )
