"""Port of src/lib/buttonAction.ts: open / close / sun protect / auto buttons."""

from __future__ import annotations

from typing import Any

from .areas import own_area_button
from .awning import is_closed_for_the_day
from .js import device_name, js_str, loose_eq, parse_float, round_level, to_number
from .set_shutter import set_shutter_info, set_shutter_state
from .shutter_alarm import check_frost_alarm, is_fire_alarm


async def button_action(adapter: Any, button_state: str, shutter_settings: list[Any]) -> list[Any] | None:
    """Execute a button action for the shutters of the selected area."""
    adapter.log.debug("start buttonAction")

    drive_delay_up_living = (
        to_number(adapter.config["driveDelayUpLiving"]) * 1000
        if not loose_eq(adapter.config["driveDelayUpLiving"], 0)
        else 20
    )
    res_living: list[Any] | None = None
    # own area of the user: closeArea1 -> close, area1
    own_action, own_area = own_area_button(adapter.config, button_state) or ("", "")
    own_types = (own_area, f"{own_area}-auto")

    if shutter_settings is not None:
        # escape routes stay open: no button closes a shutter during a fire alarm
        if (
            own_action in ("close", "sunProtect") or button_state.startswith(("close", "sunProtect"))
        ) and await is_fire_alarm(adapter):
            adapter.log.warning(f"Button {button_state} is ignored: there is a fire alarm")
            return shutter_settings

        match button_state:
            case "openLiving":
                res_living = [d for d in shutter_settings if d["typeUp"] in ("living", "living-auto")]
            case "closeLiving":
                res_living = [d for d in shutter_settings if d["typeDown"] in ("living", "living-auto")]
            case "openSleep":
                res_living = [d for d in shutter_settings if d["typeUp"] in ("sleep", "sleep-auto")]
            case "closeSleep":
                res_living = [d for d in shutter_settings if d["typeDown"] in ("sleep", "sleep-auto")]
            case "openChildren":
                res_living = [d for d in shutter_settings if d["typeUp"] in ("children", "children-auto")]
            case "closeChildren":
                res_living = [d for d in shutter_settings if d["typeDown"] in ("children", "children-auto")]
            case "openAll":
                res_living = [d for d in shutter_settings if d["typeUp"] != "manual-only"]
            case "closeAll":
                res_living = [d for d in shutter_settings if d["typeDown"] != "manual-only"]
            case "sunProtect":
                res_living = [d for d in shutter_settings if d["typeDown"] != "manual-only"]
            case "sunProtectSleep":
                res_living = [d for d in shutter_settings if d["typeDown"] in ("sleep", "sleep-auto")]
            case "sunProtectChildren":
                res_living = [d for d in shutter_settings if d["typeDown"] in ("children", "children-auto")]
            case "sunProtectLiving":
                res_living = [d for d in shutter_settings if d["typeDown"] in ("living", "living-auto")]
            case "autoAll":
                res_living = [d for d in shutter_settings if d["typeUp"] != "manual-only"]
            case _ if own_action:
                own_type = "typeUp" if own_action == "open" else "typeDown"
                res_living = [d for d in shutter_settings if d[own_type] in own_types]

        # an unknown button raises here, as in the original
        result = [d for d in res_living if d["enabled"] is True or d["enabled"] == "true"]  # Filter enabled

        for i in range(len(result)):
            for s in range(len(shutter_settings)):
                if shutter_settings[s]["shutterName"] == result[i]["shutterName"]:
                    name_device = device_name(shutter_settings[s]["shutterName"])
                    target_level: float = 0
                    down_action = "down"

                    status_alarm_frost = await check_frost_alarm(adapter, shutter_settings[s])

                    if own_action == "close" or button_state in (
                        "closeAll", "closeLiving", "closeSleep", "closeChildren"
                    ):
                        target_level = parse_float(shutter_settings[s]["heightDown"])
                        down_action = "down"

                        # save current required position to alarmtrigger before overwriting
                        shutter_settings[s]["alarmTriggerLevel"] = target_level
                        shutter_settings[s]["alarmTriggerAction"] = down_action

                        # overwrite target position and downAction if frost alarm is set.
                        if loose_eq(status_alarm_frost, True) and loose_eq(
                            shutter_settings[s]["enableAlarmFrost"], True
                        ):
                            target_level = parse_float(adapter.config["alarmFrostLevel"])
                            down_action = "frost"

                        state = await adapter.get_foreign_state(shutter_settings[s]["name"])

                        if (
                            state is not None
                            and state.val is not None
                            and round_level(state.val, adapter.config["shutterStateRound"]) != target_level
                        ):
                            shutter_settings[s]["currentHeight"] = target_level
                            shutter_settings[s]["triggerHeight"] = target_level
                            shutter_settings[s]["currentAction"] = down_action
                            shutter_settings[s]["triggerAction"] = down_action

                            await set_shutter_state(
                                adapter, shutter_settings, shutter_settings[s], target_level, name_device,
                                f"Button {button_state}",
                            )

                            adapter.log.debug(
                                f"shutterDownButton {js_str(shutter_settings[s]['shutterName'])} old height: "
                                f"{js_str(shutter_settings[s]['oldHeight'])}% new height: {js_str(target_level)}%"
                            )
                        elif (
                            state is not None
                            and state.val is not None
                            and round_level(state.val, adapter.config["shutterStateRound"]) == target_level
                        ):
                            shutter_settings[s]["currentHeight"] = target_level
                            shutter_settings[s]["triggerHeight"] = target_level
                            shutter_settings[s]["currentAction"] = down_action
                            shutter_settings[s]["triggerAction"] = down_action

                            await set_shutter_info(adapter, shutter_settings, shutter_settings[s], name_device)

                            adapter.log.debug(
                                f"shutterDownButton {js_str(shutter_settings[s]['shutterName'])} already down at: "
                                f"{js_str(target_level)}% - setting current action: "
                                f"{js_str(shutter_settings[s]['currentAction'])}"
                            )
                    elif own_action == "open" or button_state in (
                        "openAll", "openLiving", "openSleep", "openChildren"
                    ):
                        state = await adapter.get_foreign_state(shutter_settings[s]["name"])

                        if (
                            state is not None
                            and state.val is not None
                            and not loose_eq(
                                round_level(state.val, adapter.config["shutterStateRound"]),
                                shutter_settings[s]["heightUp"],
                            )
                        ):
                            shutter_settings[s]["currentHeight"] = shutter_settings[s]["heightUp"]
                            shutter_settings[s]["triggerHeight"] = shutter_settings[s]["heightUp"]
                            shutter_settings[s]["alarmTriggerLevel"] = shutter_settings[s]["currentHeight"]
                            shutter_settings[s]["currentAction"] = "up"
                            shutter_settings[s]["triggerAction"] = "up"
                            shutter_settings[s]["alarmTriggerAction"] = shutter_settings[s]["currentAction"]

                            await set_shutter_state(
                                adapter, shutter_settings, shutter_settings[s],
                                parse_float(shutter_settings[s]["heightUp"]), name_device, f"Button {button_state}",
                            )

                            adapter.log.debug(
                                f"shutterUpButton {js_str(shutter_settings[s]['shutterName'])} old height: "
                                f"{js_str(shutter_settings[s]['oldHeight'])}% new height: "
                                f"{js_str(shutter_settings[s]['heightUp'])}%"
                            )
                        elif (
                            state is not None
                            and state.val is not None
                            and loose_eq(
                                round_level(state.val, adapter.config["shutterStateRound"]),
                                shutter_settings[s]["heightUp"],
                            )
                        ):
                            shutter_settings[s]["currentHeight"] = shutter_settings[s]["heightUp"]
                            shutter_settings[s]["triggerHeight"] = shutter_settings[s]["heightUp"]
                            shutter_settings[s]["alarmTriggerLevel"] = shutter_settings[s]["currentHeight"]
                            shutter_settings[s]["currentAction"] = "up"
                            shutter_settings[s]["triggerAction"] = "up"
                            shutter_settings[s]["alarmTriggerAction"] = shutter_settings[s]["currentAction"]

                            await set_shutter_info(adapter, shutter_settings, shutter_settings[s], name_device)

                            adapter.log.debug(
                                f"shutterUpButton {js_str(shutter_settings[s]['shutterName'])} already up at: "
                                f"{js_str(shutter_settings[s]['heightUp'])}% - setting current action: "
                                f"{js_str(shutter_settings[s]['currentAction'])}"
                            )
                    elif own_action == "sunProtect" or button_state in (
                        "sunProtect", "sunProtectLiving", "sunProtectSleep", "sunProtectChildren"
                    ):
                        state = await adapter.get_foreign_state(shutter_settings[s]["name"])

                        if (
                            state is not None
                            and state.val is not None
                            and not loose_eq(
                                round_level(state.val, adapter.config["shutterStateRound"]),
                                shutter_settings[s]["heightDownSun"],
                            )
                        ):
                            shutter_settings[s]["currentHeight"] = shutter_settings[s]["heightDownSun"]
                            shutter_settings[s]["triggerHeight"] = shutter_settings[s]["heightDownSun"]
                            shutter_settings[s]["alarmTriggerLevel"] = shutter_settings[s]["currentHeight"]
                            shutter_settings[s]["currentAction"] = "manu_sunProtect"
                            shutter_settings[s]["triggerAction"] = "manu_sunProtect"
                            shutter_settings[s]["alarmTriggerAction"] = shutter_settings[s]["currentAction"]

                            await set_shutter_state(
                                adapter, shutter_settings, shutter_settings[s],
                                parse_float(shutter_settings[s]["heightDownSun"]), name_device,
                                f"Button {button_state}",
                            )

                            adapter.log.debug(
                                f"shutterUpButton {js_str(shutter_settings[s]['shutterName'])} old height: "
                                f"{js_str(shutter_settings[s]['oldHeight'])}% new height: "
                                f"{js_str(shutter_settings[s]['heightUp'])}%"
                            )
                        elif (
                            state is not None
                            and state.val is not None
                            and loose_eq(
                                round_level(state.val, adapter.config["shutterStateRound"]),
                                shutter_settings[s]["heightDownSun"],
                            )
                        ):
                            shutter_settings[s]["currentHeight"] = shutter_settings[s]["heightDownSun"]
                            shutter_settings[s]["triggerHeight"] = shutter_settings[s]["heightDownSun"]
                            shutter_settings[s]["alarmTriggerLevel"] = shutter_settings[s]["currentHeight"]
                            shutter_settings[s]["currentAction"] = "manu_sunProtect"
                            shutter_settings[s]["triggerAction"] = "manu_sunProtect"
                            shutter_settings[s]["alarmTriggerAction"] = shutter_settings[s]["currentAction"]

                            await set_shutter_info(adapter, shutter_settings, shutter_settings[s], name_device)

                            adapter.log.debug(
                                f"shutterUpButton {js_str(shutter_settings[s]['shutterName'])} already down at: "
                                f"{js_str(shutter_settings[s]['heightDown'])}% - setting current action: "
                                f"{js_str(shutter_settings[s]['currentAction'])}"
                            )
                    elif button_state == "autoAll":
                        state = await adapter.get_foreign_state(shutter_settings[s]["name"])

                        if state is not None and state.val is not None:
                            adapter.log.info(
                                f"Set ID: {js_str(shutter_settings[s]['shutterName'])} to Auto-Mode"
                            )
                            level = round_level(state.val, adapter.config["shutterStateRound"])

                            if loose_eq(level, shutter_settings[s]["heightDownSun"]):
                                shutter_settings[s]["currentHeight"] = shutter_settings[s]["heightDownSun"]
                                shutter_settings[s]["triggerHeight"] = shutter_settings[s]["heightDownSun"]
                                shutter_settings[s]["alarmTriggerLevel"] = shutter_settings[s]["currentHeight"]
                                shutter_settings[s]["currentAction"] = "sunProtect"
                                shutter_settings[s]["triggerAction"] = "sunProtect"
                                shutter_settings[s]["alarmTriggerAction"] = shutter_settings[s]["currentAction"]

                                await set_shutter_info(adapter, shutter_settings, shutter_settings[s], name_device)

                                adapter.log.debug(
                                    f"shutterUpButton {js_str(shutter_settings[s]['shutterName'])} old height: "
                                    f"{js_str(shutter_settings[s]['oldHeight'])}% new height: "
                                    f"{js_str(shutter_settings[s]['heightDownSun'])}%"
                                )

                            elif loose_eq(level, shutter_settings[s]["heightUp"]) and not is_closed_for_the_day(
                                shutter_settings[s]
                            ):
                                shutter_settings[s]["currentHeight"] = shutter_settings[s]["heightUp"]
                                shutter_settings[s]["triggerHeight"] = shutter_settings[s]["heightUp"]
                                shutter_settings[s]["alarmTriggerLevel"] = shutter_settings[s]["currentHeight"]
                                shutter_settings[s]["currentAction"] = "up"
                                shutter_settings[s]["triggerAction"] = "up"
                                shutter_settings[s]["alarmTriggerAction"] = shutter_settings[s]["currentAction"]

                                await set_shutter_info(adapter, shutter_settings, shutter_settings[s], name_device)

                                adapter.log.debug(
                                    f"shutterUpButton {js_str(shutter_settings[s]['shutterName'])} old height: "
                                    f"{js_str(shutter_settings[s]['oldHeight'])}% new height: "
                                    f"{js_str(shutter_settings[s]['heightUp'])}%"
                                )

                            elif loose_eq(level, shutter_settings[s]["heightDown"]):
                                shutter_settings[s]["currentHeight"] = shutter_settings[s]["heightDown"]
                                shutter_settings[s]["triggerHeight"] = shutter_settings[s]["heightDown"]
                                shutter_settings[s]["alarmTriggerLevel"] = shutter_settings[s]["currentHeight"]
                                shutter_settings[s]["currentAction"] = "down"
                                shutter_settings[s]["triggerAction"] = "down"
                                shutter_settings[s]["alarmTriggerAction"] = shutter_settings[s]["currentAction"]

                                await set_shutter_info(adapter, shutter_settings, shutter_settings[s], name_device)

                                adapter.log.debug(
                                    f"shutterUpButton {js_str(shutter_settings[s]['shutterName'])} old height: "
                                    f"{js_str(shutter_settings[s]['oldHeight'])}% new height: "
                                    f"{js_str(shutter_settings[s]['heightDown'])}%"
                                )

                            else:
                                shutter_settings[s]["currentHeight"] = shutter_settings[s]["heightUp"]
                                shutter_settings[s]["triggerHeight"] = shutter_settings[s]["heightUp"]
                                shutter_settings[s]["alarmTriggerLevel"] = shutter_settings[s]["currentHeight"]
                                shutter_settings[s]["currentAction"] = "up"
                                shutter_settings[s]["triggerAction"] = "up"
                                shutter_settings[s]["alarmTriggerAction"] = shutter_settings[s]["currentAction"]

                                await set_shutter_state(
                                    adapter, shutter_settings, shutter_settings[s],
                                    parse_float(shutter_settings[s]["heightUp"]), name_device,
                                    f"Button {button_state}",
                                )
                                adapter.log.debug(
                                    f"shutterUpButton {js_str(shutter_settings[s]['shutterName'])} old height: "
                                    f"{js_str(shutter_settings[s]['oldHeight'])}% new height: "
                                    f"{js_str(shutter_settings[s]['heightUp'])}%"
                                )
            await adapter.delay(drive_delay_up_living)
        adapter.log.debug("Shuttercontrol save all shutter states")
        return shutter_settings
    return None
