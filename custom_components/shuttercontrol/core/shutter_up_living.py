"""Port of src/lib/shutterUpLiving.ts: scheduled up drive of the living area."""

from __future__ import annotations

from typing import Any

from .js import device_name, js_str, loose_eq, parse_float, round_level, to_number
from .set_shutter import set_shutter_info, set_shutter_state
from .shutter_alarm import check_pending_alarm


async def _drive_shutter_up_living(
    adapter: Any,
    up_time_living: str,
    auto_living_str: str | bool,
    shutter_settings: list[Any],
    living_type: str,
    drive_delay_up_living: float,
    timeout_living_auto: float,
    no_go_delay: float,
) -> list[Any] | None:
    if shutter_settings is not None:
        adapter.log.debug(f"Living-type: {living_type}")

        res_living = [d for d in shutter_settings if d["typeUp"] == living_type]  # Filter Area Living
        result = [d for d in res_living if d["enabled"] is True or d["enabled"] == "true"]  # Filter enabled

        number = 0

        if living_type == "living":
            for _ in range(len(result)):
                number += 1
            timeout_living_auto = number * drive_delay_up_living if number != 0 else drive_delay_up_living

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
                                    shutter_settings[s]["lastAutoAction"] = "up_LivingTime"
                                    # reset Trigger
                                    shutter_settings[s]["triggerHeight"] = shutter_settings[s]["currentHeight"]
                                    # reset Trigger
                                    shutter_settings[s]["triggerAction"] = shutter_settings[s]["currentAction"]

                                    await set_shutter_state(
                                        adapter, shutter_settings, shutter_settings[s], shutter_height, name_device,
                                        "Living up #13",
                                    )

                                    adapter.log.debug(
                                        f"last automatic Action for {js_str(shutter_settings[s]['shutterName'])}: "
                                        f"{js_str(shutter_settings[s]['lastAutoAction'])}"
                                    )
                                    adapter.log.debug(
                                        f"shutterUpLiving #1 {js_str(shutter_settings[s]['shutterName'])} old height: "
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
                                        f"shutterUpLiving #1 {js_str(shutter_settings[s]['shutterName'])} already up "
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
                                    shutter_settings[s]["lastAutoAction"] = "up_LivingTime"

                                    await set_shutter_state(
                                        adapter, shutter_settings, shutter_settings[s], shutter_height, name_device,
                                        "Living up #13",
                                    )

                                    adapter.log.debug(
                                        f"last automatic Action for {js_str(shutter_settings[s]['shutterName'])}: "
                                        f"{js_str(shutter_settings[s]['lastAutoAction'])}"
                                    )
                                    adapter.log.debug(
                                        f"shutterUpLiving #2 {js_str(shutter_settings[s]['shutterName'])} old height: "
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
                                        f"shutterUpLiving #2 {js_str(shutter_settings[s]['shutterName'])} already up "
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
                                        f"#15 Will open ID: {js_str(shutter_settings[s]['shutterName'])} value: "
                                        f"{js_str(shutter_height)}% after the window has been closed "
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
                                        f"#16 Will open ID: {js_str(shutter_settings[s]['shutterName'])} value: "
                                        f"{js_str(shutter_height)}% after is the value for living up"
                                    )
                                    adapter.log.debug(f"save new trigger height: {js_str(shutter_height)}%")
                                    adapter.log.debug(
                                        f"save new trigger action: {js_str(shutter_settings[s]['triggerAction'])}"
                                    )
                        else:
                            adapter.log.info(
                                "Living up not moving now due to active alarm: "
                                f"{js_str(shutter_settings[s]['shutterName'])} value: {js_str(shutter_height)}%"
                            )
                        await adapter.delay(drive_delay_up_living)
        adapter.log.debug(f"Adapter Auto-Living is: {js_str(auto_living_str)}")

        # start living-auto after drive living shutter
        if (auto_living_str is True or auto_living_str == "true") and living_type == "living":
            await adapter.delay(timeout_living_auto)
            living_type = "living-auto"
            adapter.create_task(
                _drive_shutter_up_living(
                    adapter, up_time_living, auto_living_str, shutter_settings, living_type,
                    drive_delay_up_living, timeout_living_auto, no_go_delay,
                ),
                "driveshutterUpLiving",
            )
        else:
            return shutter_settings
    return None


async def shutter_up_living(
    adapter: Any,
    up_time_living: str | None,
    auto_living_str: str | bool,
    shutter_settings: list[Any],
) -> None:
    """Schedule the up drive of the living area."""
    drive_delay_up_living = (
        to_number(adapter.config["driveDelayUpLiving"]) * 1000
        if not loose_eq(adapter.config["driveDelayUpLiving"], 0)
        else 20
    )
    no_go_delay = to_number(adapter.config["noGoTime"]) * 1000 * 60

    up_time_living = adapter.config["W_shutterUpLivingMax"] if up_time_living is None else up_time_living

    living_type = "living"
    up_time = up_time_living.split(":")
    timeout_living_auto = 0

    adapter.cancel_job("shutterUpLiving")

    async def _job() -> None:
        adapter.create_task(
            _drive_shutter_up_living(
                adapter, up_time_living, auto_living_str, shutter_settings, living_type,
                drive_delay_up_living, timeout_living_auto, no_go_delay,
            ),
            "driveshutterUpLiving",
        )

    adapter.schedule_job(
        "shutterUpLiving", f"{up_time[1] if len(up_time) > 1 else 'undefined'} {up_time[0]} * * *", _job
    )
