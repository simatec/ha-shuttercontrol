"""Port of src/lib/triggerChange.ts: reaction to a change of a window trigger state."""

from __future__ import annotations

from typing import Any

from .awning import extends_upwards, is_awning
from .js import device_name, js_str, loose_eq, parse_float, parse_int, round_level, to_number, truthy
from .set_shutter import set_shutter_info, set_shutter_state
from .shutter_state import shutter_state


async def trigger_change(res_trigger_change: str, adapter: Any, shutter_settings: list[Any]) -> list[Any] | None:
    """React to a change of the window trigger `res_trigger_change`."""
    if shutter_settings is not None:
        # Filter changed Trigger
        array_change_trigger = [d for d in shutter_settings if d["triggerID"] == res_trigger_change]
        result = [d for d in array_change_trigger if d["enabled"] is True or d["enabled"] == "true"]

        for i in range(len(result)):
            for s in range(len(shutter_settings)):
                if shutter_settings[s]["shutterName"] == result[i]["shutterName"]:
                    if (
                        shutter_settings[s]["triggerChange"] == "onlyUp"
                        or shutter_settings[s]["triggerChange"] == "upDown"
                        or (
                            shutter_settings[s]["triggerChange"] == "off"
                            and loose_eq(shutter_settings[s]["driveAfterClose"], True)
                        )
                    ):
                        name_device = device_name(shutter_settings[s]["shutterName"])
                        auto_up_state = await adapter.get_state(f"shutters.autoUp.{name_device}")

                        if shutter_settings[s]["ignoreTriggerAutoState"] is True or (
                            auto_up_state is not None and auto_up_state.val is True
                        ):
                            convert_shutter = not (
                                parse_int(shutter_settings[s]["heightDown"])
                                < parse_int(shutter_settings[s]["heightUp"])
                            )
                            if is_awning(shutter_settings[s]):
                                convert_shutter = extends_upwards(shutter_settings[s])
                            adapter.log.debug(
                                f"{js_str(shutter_settings[s]['shutterName'])} - shutter conversion is: "
                                f"{js_str(convert_shutter)}"
                            )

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

                            if current_value != must_value:
                                set_trigger_height = (
                                    parse_float(shutter_settings[s]["triggerDriveTildet"])
                                    if current_value == must_value_tilted
                                    else parse_float(shutter_settings[s]["triggerDrive"])
                                )

                                state = await adapter.get_foreign_state(shutter_settings[s]["name"])

                                if state is not None and state.val is not None:
                                    adapter.log.debug(
                                        f"{js_str(shutter_settings[s]['shutterName'])} - shutter current state.val is: "
                                        f"{js_str(round_level(state.val, adapter.config['shutterStateRound']))}%"
                                    )
                                adapter.log.debug(
                                    f"{js_str(shutter_settings[s]['shutterName'])} - shutter trigger drive-up is: "
                                    f"{js_str(set_trigger_height)}%"
                                )
                                adapter.log.debug(
                                    f"{js_str(shutter_settings[s]['shutterName'])} - shutter trigger change is: "
                                    f"{js_str(shutter_settings[s]['triggerChange'])}"
                                )

                                if (
                                    state is not None
                                    and state.val is not None
                                    and round_level(parse_float(state.val), adapter.config["shutterStateRound"])
                                    != set_trigger_height
                                    and shutter_settings[s]["triggerChange"] != "off"
                                    and (
                                        (
                                            parse_float(shutter_settings[s]["triggerDriveTildet"])
                                            == set_trigger_height
                                            and round_level(
                                                parse_float(state.val), adapter.config["shutterStateRound"]
                                            )
                                            != set_trigger_height
                                            and shutter_settings[s]["currentAction"] == "triggered"
                                        )
                                        or (
                                            round_level(parse_float(state.val), adapter.config["shutterStateRound"])
                                            < set_trigger_height
                                            and convert_shutter is False
                                        )
                                        or (
                                            round_level(parse_float(state.val), adapter.config["shutterStateRound"])
                                            > set_trigger_height
                                            and convert_shutter is True
                                        )
                                    )
                                ):
                                    await adapter.delay(
                                        to_number(shutter_settings[s]["trigDelyUp"]) * 1000
                                        if truthy(shutter_settings[s]["trigDelyUp"])
                                        else 10
                                    )

                                    shutter_settings[s]["triggerHeight"] = (
                                        round_level(parse_float(state.val), adapter.config["shutterStateRound"])
                                        if shutter_settings[s]["currentAction"] != "triggered"
                                        else shutter_settings[s]["triggerHeight"]
                                    )
                                    shutter_settings[s]["triggerAction"] = (
                                        shutter_settings[s]["currentAction"]
                                        if shutter_settings[s]["currentAction"] != "triggered"
                                        else shutter_settings[s]["triggerAction"]
                                    )

                                    adapter.log.debug(
                                        f"#1 save trigger height: {js_str(shutter_settings[s]['triggerHeight'])}% "
                                        f"for device {js_str(shutter_settings[s]['shutterName'])}"
                                    )
                                    adapter.log.debug(
                                        f"#1 save trigger action: {js_str(shutter_settings[s]['triggerAction'])} "
                                        f"for device {js_str(shutter_settings[s]['shutterName'])}"
                                    )
                                    adapter.log.info(
                                        f"#1 Set ID: {js_str(shutter_settings[s]['shutterName'])} value: "
                                        f"{js_str(set_trigger_height)}%"
                                    )

                                    trigger_state_2 = (
                                        await adapter.get_foreign_state(shutter_settings[s]["triggerID"])
                                        if shutter_settings[s]["triggerID"] != ""
                                        else None
                                    )

                                    must_value_2 = js_str(shutter_settings[s]["triggerState"])
                                    current_value = (
                                        js_str(trigger_state_2.val)
                                        if trigger_state_2 is not None and trigger_state_2.val is not None
                                        else ""
                                    )

                                    if current_value != must_value_2:
                                        shutter_settings[s]["currentHeight"] = set_trigger_height
                                        shutter_settings[s]["currentAction"] = "triggered"

                                        adapter.log.debug(
                                            f"#1 current height: {js_str(shutter_settings[s]['currentHeight'])}% "
                                            f"for device {js_str(shutter_settings[s]['shutterName'])}"
                                        )
                                        adapter.log.debug(
                                            f"#1 current action: {js_str(shutter_settings[s]['currentAction'])} "
                                            f"for device {js_str(shutter_settings[s]['shutterName'])}"
                                        )

                                        try:
                                            await set_shutter_state(
                                                adapter, shutter_settings, shutter_settings[s], set_trigger_height,
                                                name_device, "triggered #1",
                                            )
                                        except Exception as err:  # noqa: BLE001 - .catch() of the original
                                            adapter.log.warning(f"#triggerChange 1: {err}")

                                        adapter.log.debug(
                                            f"{js_str(shutter_settings[s]['shutterName'])} - window is still open -> "
                                            f"driving now to: {js_str(set_trigger_height)}%"
                                        )

                                elif state is not None and state.val is not None:
                                    shutter_settings[s]["triggerHeight"] = (
                                        round_level(parse_float(state.val), adapter.config["shutterStateRound"])
                                        if shutter_settings[s]["currentAction"] != "triggered"
                                        else shutter_settings[s]["triggerHeight"]
                                    )
                                    shutter_settings[s]["triggerAction"] = (
                                        shutter_settings[s]["currentAction"]
                                        if shutter_settings[s]["currentAction"] != "triggered"
                                        else shutter_settings[s]["triggerAction"]
                                    )

                                    saved_action = (
                                        shutter_settings[s]["currentAction"]
                                        if shutter_settings[s]["currentAction"] != "triggered"
                                        else shutter_settings[s]["triggerAction"]
                                    )
                                    adapter.log.debug(
                                        f"#2 save trigger action: {js_str(saved_action)} "
                                        f"for device: {js_str(shutter_settings[s]['shutterName'])}"
                                    )
                                    adapter.log.debug(
                                        f"#2 save trigger height: {js_str(shutter_settings[s]['triggerHeight'])}% "
                                        f"for device: {js_str(shutter_settings[s]['shutterName'])}"
                                    )

                                    await shutter_state(
                                        shutter_settings[s]["name"], adapter, shutter_settings, False
                                    )
                    if (
                        shutter_settings[s]["triggerChange"] == "onlyDown"
                        or shutter_settings[s]["triggerChange"] == "upDown"
                    ):
                        name_device = device_name(shutter_settings[s]["shutterName"])

                        auto_down_state = await adapter.get_state(f"shutters.autoDown.{name_device}")

                        if shutter_settings[s]["ignoreTriggerAutoState"] is True or (
                            auto_down_state is not None and auto_down_state.val is True
                        ):
                            trigger_state = (
                                await adapter.get_foreign_state(shutter_settings[s]["triggerID"])
                                if shutter_settings[s]["triggerID"] != ""
                                else None
                            )

                            if trigger_state is not None and trigger_state.val is not None:
                                current_value = js_str(trigger_state.val)
                                must_value = js_str(shutter_settings[s]["triggerState"])

                                if current_value == must_value:
                                    state = await adapter.get_foreign_state(shutter_settings[s]["name"])

                                    if state is not None and state.val is not None:
                                        adapter.log.debug(
                                            f"{js_str(shutter_settings[s]['shutterName'])} - shutter current state.val "
                                            f"is: "
                                            f"{js_str(round_level(state.val, adapter.config['shutterStateRound']))}%"
                                        )
                                    adapter.log.debug(
                                        f"{js_str(shutter_settings[s]['shutterName'])} - shutter current Height is: "
                                        f"{js_str(shutter_settings[s]['currentHeight'])}%"
                                    )
                                    adapter.log.debug(
                                        f"{js_str(shutter_settings[s]['shutterName'])} - shutter trigger Height is: "
                                        f"{js_str(shutter_settings[s]['triggerHeight'])}%"
                                    )
                                    adapter.log.debug(
                                        f"{js_str(shutter_settings[s]['shutterName'])} - shutter trigger Action is: "
                                        f"{js_str(shutter_settings[s]['triggerAction'])}"
                                    )
                                    adapter.log.debug(
                                        f"{js_str(shutter_settings[s]['shutterName'])} - shutter trigger Change is: "
                                        f"{js_str(shutter_settings[s]['triggerChange'])}"
                                    )

                                    if (
                                        state is not None
                                        and state.val is not None
                                        and shutter_settings[s]["triggerHeight"] is not None
                                        and shutter_settings[s]["triggerAction"] is not None
                                        and not loose_eq(
                                            round_level(parse_float(state.val), adapter.config["shutterStateRound"]),
                                            shutter_settings[s]["triggerHeight"],
                                        )
                                        and round_level(parse_float(state.val), adapter.config["shutterStateRound"])
                                        == parse_float(shutter_settings[s]["currentHeight"])
                                        and shutter_settings[s]["triggerChange"] != "off"
                                    ):
                                        await adapter.delay(
                                            to_number(shutter_settings[s]["trigDelyDown"]) * 1000
                                            if truthy(shutter_settings[s]["trigDelyDown"])
                                            else 10
                                        )

                                        if shutter_settings[s]["triggerAction"] == "":
                                            adapter.log.debug(
                                                "Warning! - not allowed empty values detected - close your window and "
                                                "initialize your shutters with button up! - triggerAction: "
                                                f"{js_str(shutter_settings[s]['triggerAction'])} at device: "
                                                f"{js_str(shutter_settings[s]['shutterName'])}"
                                            )
                                        trigger_state_2 = (
                                            await adapter.get_foreign_state(shutter_settings[s]["triggerID"])
                                            if shutter_settings[s]["triggerID"] != ""
                                            else None
                                        )

                                        if trigger_state_2 is not None and trigger_state_2.val is not None:
                                            current_value_2 = js_str(trigger_state_2.val)
                                            must_value_2 = js_str(shutter_settings[s]["triggerState"])

                                            if current_value_2 == must_value_2:
                                                row = shutter_settings[s]
                                                row["currentHeight"] = row["triggerHeight"]
                                                row["currentAction"] = row["triggerAction"]

                                                try:
                                                    await set_shutter_state(
                                                        adapter, shutter_settings, shutter_settings[s],
                                                        parse_float(shutter_settings[s]["triggerHeight"]),
                                                        name_device,
                                                        "Window is still closed -> drive to last height:",
                                                    )
                                                except Exception as err:  # noqa: BLE001 - .catch() of the original
                                                    adapter.log.warning(f"#triggerChange 2: {err}")

                                                adapter.log.debug(
                                                    "save back trigger action: "
                                                    f"{js_str(shutter_settings[s]['triggerAction'])} for device: "
                                                    f"{js_str(shutter_settings[s]['shutterName'])}"
                                                )

                                    elif (
                                        state is not None
                                        and state.val is not None
                                        and shutter_settings[s]["triggerHeight"] is not None
                                        and loose_eq(
                                            round_level(parse_float(state.val), adapter.config["shutterStateRound"]),
                                            shutter_settings[s]["triggerHeight"],
                                        )
                                        and shutter_settings[s]["triggerChange"] != "off"
                                    ):
                                        if shutter_settings[s]["triggerAction"] == "":
                                            adapter.log.debug(
                                                "Warning! - not allowed empty values detected - close your window and "
                                                "initialize your shutters with button up! - triggerAction: "
                                                f"{js_str(shutter_settings[s]['triggerAction'])} at device: "
                                                f"{js_str(shutter_settings[s]['shutterName'])}"
                                            )
                                        shutter_settings[s]["currentHeight"] = shutter_settings[s]["triggerHeight"]
                                        shutter_settings[s]["currentAction"] = shutter_settings[s]["triggerAction"]

                                        await set_shutter_info(
                                            adapter, shutter_settings, shutter_settings[s], name_device
                                        )

                                        adapter.log.debug(
                                            f"#1 shutter trigger released {js_str(shutter_settings[s]['shutterName'])} "
                                            f"already in place: {js_str(shutter_settings[s]['triggerHeight'])}%"
                                        )
                                        adapter.log.debug(
                                            "save back trigger action: "
                                            f"{js_str(shutter_settings[s]['triggerAction'])} for device "
                                            f"{js_str(shutter_settings[s]['shutterName'])}"
                                        )
                                    # `!state?.val !== null` of the original is always true
                                    elif state is not None or shutter_settings[s]["triggerHeight"] is None:
                                        adapter.log.debug(
                                            "Nothing sent - triggerHeight undefined!! triggerHeigth: "
                                            f"{js_str(shutter_settings[s]['triggerHeight'])}%"
                                        )
                    if shutter_settings[s]["triggerChange"] == "off" and loose_eq(
                        shutter_settings[s]["driveAfterClose"], True
                    ):
                        name_device = device_name(shutter_settings[s]["shutterName"])

                        auto_down_state = await adapter.get_state(f"shutters.autoDown.{name_device}")

                        if shutter_settings[s]["ignoreTriggerAutoState"] is True or (
                            auto_down_state is not None and auto_down_state.val is True
                        ):
                            trigger_state = (
                                await adapter.get_foreign_state(shutter_settings[s]["triggerID"])
                                if shutter_settings[s]["triggerID"] != ""
                                else None
                            )

                            if trigger_state is not None and trigger_state.val is not None:
                                current_value = js_str(trigger_state.val)
                                must_value = js_str(shutter_settings[s]["triggerState"])
                                must_value_tilted = (
                                    js_str(shutter_settings[s]["triggerState"])
                                    if shutter_settings[s]["triggerStateTilted"] == "none"
                                    else js_str(shutter_settings[s]["triggerStateTilted"])
                                )

                                if current_value == must_value or current_value == must_value_tilted:
                                    state = await adapter.get_foreign_state(shutter_settings[s]["name"])
                                    if state is not None and state.val is not None:
                                        adapter.log.debug(
                                            f"{js_str(shutter_settings[s]['shutterName'])} - shutter current state.val "
                                            f"is: "
                                            f"{js_str(round_level(state.val, adapter.config['shutterStateRound']))}%"
                                        )
                                    adapter.log.debug(
                                        f"{js_str(shutter_settings[s]['shutterName'])} - shutter trigger Height is: "
                                        f"{js_str(shutter_settings[s]['triggerHeight'])}%"
                                    )
                                    adapter.log.debug(
                                        f"{js_str(shutter_settings[s]['shutterName'])} - shutter height down is: "
                                        f"{js_str(shutter_settings[s]['heightDown'])}%"
                                    )

                                    if (
                                        state is not None
                                        and state.val is not None
                                        and shutter_settings[s]["triggerHeight"] is not None
                                        and not loose_eq(
                                            round_level(parse_float(state.val), adapter.config["shutterStateRound"]),
                                            shutter_settings[s]["triggerHeight"],
                                        )
                                        and not loose_eq(
                                            round_level(parse_float(state.val), adapter.config["shutterStateRound"]),
                                            shutter_settings[s]["heightDown"],
                                        )
                                    ):
                                        await adapter.delay(
                                            to_number(shutter_settings[s]["trigDelyDown"]) * 1000
                                            if truthy(shutter_settings[s]["trigDelyDown"])
                                            else 10
                                        )

                                        if shutter_settings[s]["triggerAction"] == "":
                                            adapter.log.debug(
                                                "Warning! - not allowed empty values detected - close your window and "
                                                "initialize your shutters with button up! - triggerAction: "
                                                f"{js_str(shutter_settings[s]['triggerAction'])} at device: "
                                                f"{js_str(shutter_settings[s]['shutterName'])}"
                                            )

                                        trigger_state_2 = (
                                            await adapter.get_foreign_state(shutter_settings[s]["triggerID"])
                                            if shutter_settings[s]["triggerID"] != ""
                                            else None
                                        )

                                        if trigger_state_2 is not None and trigger_state_2.val is not None:
                                            current_value_2 = js_str(trigger_state_2.val)
                                            must_value_2 = js_str(shutter_settings[s]["triggerState"])

                                            if current_value_2 == must_value_2:
                                                row = shutter_settings[s]
                                                row["currentHeight"] = row["triggerHeight"]
                                                row["currentAction"] = row["triggerAction"]

                                                try:
                                                    await set_shutter_state(
                                                        adapter, shutter_settings, shutter_settings[s],
                                                        parse_float(shutter_settings[s]["triggerHeight"]),
                                                        name_device,
                                                        "Window was closed -> change to last requested height:",
                                                    )
                                                except Exception as err:  # noqa: BLE001 - .catch() of the original
                                                    adapter.log.warning(f"#triggerChange 2: {err}")

                                                adapter.log.debug(
                                                    "save back trigger action: "
                                                    f"{js_str(shutter_settings[s]['triggerAction'])} for device "
                                                    f"{js_str(shutter_settings[s]['shutterName'])}"
                                                )
                                    elif (
                                        state is not None
                                        and state.val is not None
                                        and shutter_settings[s]["triggerHeight"] is not None
                                        and loose_eq(
                                            round_level(parse_float(state.val), adapter.config["shutterStateRound"]),
                                            shutter_settings[s]["triggerHeight"],
                                        )
                                    ):
                                        if shutter_settings[s]["triggerAction"] == "":
                                            adapter.log.debug(
                                                "Warning! - not allowed empty values detected - close your window and "
                                                "initialize your shutters with button up! - triggerAction: "
                                                f"{js_str(shutter_settings[s]['triggerAction'])} at device: "
                                                f"{js_str(shutter_settings[s]['shutterName'])}"
                                            )
                                        shutter_settings[s]["currentHeight"] = shutter_settings[s]["triggerHeight"]
                                        shutter_settings[s]["currentAction"] = shutter_settings[s]["triggerAction"]

                                        await set_shutter_info(
                                            adapter, shutter_settings, shutter_settings[s], name_device
                                        )

                                        adapter.log.debug(
                                            f"#2 shutter trigger released {js_str(shutter_settings[s]['shutterName'])} "
                                            f"already in place: {js_str(shutter_settings[s]['triggerHeight'])}%"
                                        )
                                        adapter.log.debug(
                                            "save back trigger action: "
                                            f"{js_str(shutter_settings[s]['triggerAction'])} for device "
                                            f"{js_str(shutter_settings[s]['shutterName'])}"
                                        )
                                    # `!state?.val !== null` of the original is always true
                                    elif state is not None or shutter_settings[s]["triggerHeight"] is None:
                                        adapter.log.debug(
                                            "Nothing sent - triggerHeight undefined!! triggerHeigth: "
                                            f"{js_str(shutter_settings[s]['triggerHeight'])}%"
                                        )
                    await adapter.delay(1000)
        return shutter_settings
    return None
