"""Port of src/lib/shutterUpChildren.ts: scheduled up drive of the children area."""

from __future__ import annotations

from typing import Any

from .js import device_name, js_str, loose_eq, parse_float, round_level, to_number
from .set_shutter import set_shutter_info, set_shutter_state
from .shutter_alarm import check_pending_alarm


async def _drive_shutter_up_children(
    adapter: Any,
    up_time_children: str,
    auto_children_str: str | bool,
    shutter_settings: list[Any],
    children_type: str,
    drive_delay_up_children: float,
    timeout_children_auto: float,
    no_go_delay: float,
) -> list[Any] | None:
    if shutter_settings is not None:
        adapter.log.debug(f"Children-type: {children_type}")

        res_children = [d for d in shutter_settings if d["typeUp"] == children_type]  # Filter Area Children
        result = [d for d in res_children if d["enabled"] is True or d["enabled"] == "true"]  # Filter enabled

        number = 0

        if children_type == "children":
            for _ in range(len(result)):
                number += 1
            timeout_children_auto = number * drive_delay_up_children if number != 0 else drive_delay_up_children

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
                                    shutter_settings[s]["lastAutoAction"] = "up_ChidrenTime"
                                    # reset Trigger
                                    shutter_settings[s]["triggerHeight"] = shutter_settings[s]["currentHeight"]
                                    # reset Trigger
                                    shutter_settings[s]["triggerAction"] = shutter_settings[s]["currentAction"]

                                    await set_shutter_state(
                                        adapter, shutter_settings, shutter_settings[s], shutter_height, name_device,
                                        "Children Up #21",
                                    )

                                    adapter.log.debug(
                                        f"last automatic Action for {js_str(shutter_settings[s]['shutterName'])}: "
                                        f"{js_str(shutter_settings[s]['lastAutoAction'])}"
                                    )
                                    adapter.log.debug(
                                        f"shutterUpChildren #1 {js_str(shutter_settings[s]['shutterName'])} old "
                                        "height: "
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
                                        f"shutterUpChildren #1 {js_str(shutter_settings[s]['shutterName'])} already up "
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
                                    shutter_settings[s]["lastAutoAction"] = "up_ChidrenTime"

                                    await set_shutter_state(
                                        adapter, shutter_settings, shutter_settings[s], shutter_height, name_device,
                                        "Children Up #22",
                                    )

                                    adapter.log.debug(
                                        f"last automatic Action for {js_str(shutter_settings[s]['shutterName'])}: "
                                        f"{js_str(shutter_settings[s]['lastAutoAction'])}"
                                    )
                                    adapter.log.debug(
                                        f"shutterUpChildren #2 {js_str(shutter_settings[s]['shutterName'])} old "
                                        "height: "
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
                                        f"shutterUpChildren #2 {js_str(shutter_settings[s]['shutterName'])} already up "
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
                                        f"#24 Will open ID: {js_str(shutter_settings[s]['shutterName'])} value: "
                                        f"{js_str(shutter_height)}% after is the value for Children up"
                                    )
                                    adapter.log.debug(f"save new trigger height: {js_str(shutter_height)}%")
                                    adapter.log.debug(
                                        f"save new trigger action: {js_str(shutter_settings[s]['triggerAction'])}"
                                    )
                        else:
                            adapter.log.info(
                                "Children up not moving now due to active alarm: "
                                f"{js_str(shutter_settings[s]['shutterName'])} value: {js_str(shutter_height)}%"
                            )
                        await adapter.delay(drive_delay_up_children)
        adapter.log.debug(f"Adapter Auto-Children is: {js_str(auto_children_str)}")

        # start children-auto after drive children shutter
        if (auto_children_str is True or auto_children_str == "true") and children_type == "children":
            await adapter.delay(timeout_children_auto)
            children_type = "children-auto"
            adapter.create_task(
                _drive_shutter_up_children(
                    adapter, up_time_children, auto_children_str, shutter_settings, children_type,
                    drive_delay_up_children, timeout_children_auto, no_go_delay,
                ),
                "driveshutterUpChildren",
            )
        else:
            return shutter_settings
    return None


async def shutter_up_children(
    adapter: Any,
    up_time_children: str | None,
    delay_up: float,
    auto_children_str: str | bool,
    shutter_settings: list[Any],
) -> None:
    """Schedule the up drive of the children area."""
    drive_delay_up_children = (
        to_number(adapter.config["driveDelayUpChildren"]) * 1000
        if not loose_eq(adapter.config["driveDelayUpChildren"], 0)
        else 20
    )
    drive_delay_up_living = (
        to_number(adapter.config["driveDelayUpLiving"]) * 1000
        if not loose_eq(adapter.config["driveDelayUpLiving"], 0)
        else 20
    )
    no_go_delay = to_number(adapter.config["noGoTime"]) * 1000 * 60

    up_time_children = (
        adapter.config["W_shutterUpChildrenMax"] if up_time_children is None else up_time_children
    )

    children_type = "children"
    up_time: list[str] | None = None

    try:
        up_time = up_time_children.split(":")
    except AttributeError:
        adapter.log.debug("Uptime for the childrenarea is not defined ... Please check your config!!")

    timeout_children_auto = 0

    adapter.cancel_job("shutterUpChildren")

    async def _job() -> None:
        nonlocal delay_up
        # as in the original the delay is multiplied again on every run of the job
        delay_up = to_number(delay_up) * drive_delay_up_living
        await adapter.delay(delay_up)
        adapter.create_task(
            _drive_shutter_up_children(
                adapter, up_time_children, auto_children_str, shutter_settings, children_type,
                drive_delay_up_children, timeout_children_auto, no_go_delay,
            ),
            "driveshutterUpChildren",
        )

    try:
        adapter.schedule_job(
            "shutterUpChildren", f"{up_time[1] if len(up_time) > 1 else 'undefined'} {up_time[0]} * * *", _job
        )
    except TypeError:
        adapter.log.debug("error on uptime for childrenarea ... please check your config!!")
