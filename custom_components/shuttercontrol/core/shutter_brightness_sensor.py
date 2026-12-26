"""Port of src/lib/shutterBrightnessSensor.ts: drives by the light sensor."""

from __future__ import annotations

from typing import Any

from .areas import is_own_down_action
from .is_summer_time import check_in_summer_not_down, get_xmas_level
from .js import device_name, is_nan, js_str, loose_eq, parse_float, round_level, to_number, truthy
from .set_shutter import set_shutter_info, set_shutter_state
from .shutter_alarm import check_frost_alarm, check_pending_alarm
from .types import ShutterSettings
from .window_level import drive_window_level

# actions of a shutter that was closed for the night (down, between position, xmas, frost,
# closed with pending sun protection)
NIGHT_ACTIONS = ["down", "middle", "Xmas", "frost", "OpenInSunProtect"]
# last automatic actions that closed the shutter for the night
NIGHT_AUTO_ACTIONS = [
    "Down_Brightness", "Down_LivingTime", "Down_SleepTime", "Down_ChildrenTime", "Down_Complete", "Down_Late",
    "Sunset_down", "GoldenHour_down", "Elevation_down",
]
# no action known: after the nightly reset at 02:30 (calcTimer) and on a fresh install
NO_ACTIONS = ["none", "", "undefined", "null"]


def is_in_night_position(shutter: Any) -> bool:
    """True if the shutter is closed for the night (#794)."""
    # while a window is open the action before the window was opened counts
    action = js_str(
        shutter["triggerAction"]
        if js_str(shutter["currentAction"]).startswith("triggered")
        else shutter["currentAction"]
    )
    last_auto_action = js_str(shutter["lastAutoAction"])
    if action in NIGHT_ACTIONS or last_auto_action in NIGHT_AUTO_ACTIONS or is_own_down_action(last_auto_action):
        return True
    # the nightly reset sets all actions to 'none' - then the position decides:
    # a shutter that is not open and not at the sun protection height still counts as closed for the night
    if action in NO_ACTIONS and js_str(shutter["lastAutoAction"]) in NO_ACTIONS:
        height = parse_float(shutter["currentHeight"])
        return height != parse_float(shutter["heightUp"]) and height != parse_float(shutter["heightDownSun"])
    return False


def get_brightness_limit(adapter: Any, shutter: Any, direction: str) -> float:
    """Brightness value of a shutter for closing ('down') or opening ('up') (#832)."""
    own = shutter["lightValueDown"] if direction == "down" else shutter["lightValueUp"]
    value = (
        float("nan")
        if own is None or js_str(own).strip() == ""
        else parse_float(js_str(own).replace(",", ".", 1))
    )
    if not is_nan(value):
        return value
    return to_number(adapter.config["lightsensorDown" if direction == "down" else "lightsensorUp"])


def _brightness(value: Any) -> float:
    """Number used by the comparisons of the original (null counts as 0)."""
    return 0 if value is None else to_number(value)


def brightness_state(adapter: Any, brightness_value: Any, shutter_settings: list[Any] | None) -> dict[str, bool]:
    """Brightness down state per shutter name."""
    down_time = adapter.config["lightsensorDownTime"]
    current_time = adapter.now().strftime("%H:%M")
    brightness_down: dict[str, bool] = {}

    for shutter in shutter_settings or []:
        if shutter["typeDown"] == "lightsensor":
            brightness_down[shutter["shutterName"]] = (
                isinstance(down_time, str)
                and current_time > down_time
                and _brightness(brightness_value) <= get_brightness_limit(adapter, shutter, "down")
            )
    return brightness_down


def count_missing_brightness_values(events: list[Any] | None) -> int:
    """Number of shutters without brightness values (configurations before #832)."""
    if not isinstance(events, list):
        return 0
    return len([e for e in events if e is not None and ("lightValueDown" not in e or "lightValueUp" not in e)])


def add_brightness_values(events: list[Any], lightsensor_down: Any, lightsensor_up: Any) -> list[Any]:
    """New list of the shutters with both values, taking over the global values where missing."""
    down = "" if lightsensor_down is None else js_str(lightsensor_down)
    up = "" if lightsensor_up is None else js_str(lightsensor_up)
    return [
        ShutterSettings(
            {
                **e,
                "lightValueDown": e["lightValueDown"] if "lightValueDown" in e else down,
                "lightValueUp": e["lightValueUp"] if "lightValueUp" in e else up,
            }
        )
        if e is not None
        else e
        for e in events
    ]


def is_brightness_down_for_all(brightness_down: dict[str, bool]) -> bool:
    """True if all shutters of type lightsensor are below their value for closing."""
    values = list(brightness_down.values())
    return len(values) > 0 and all(v is True for v in values)


async def shutter_brightness_sensor(
    adapter: Any,
    brightness_value: Any,
    shutter_settings: list[Any],
    brightness_down: dict[str, bool] | None,
) -> list[Any] | None:
    """Drive the shutters of type lightsensor up or down depending on the brightness."""
    shutter_down_brightness_time = adapter.config["lightsensorDownTime"]
    shutter_up_brightness_time = adapter.config["lightsensorUpTime"]
    drive_delay_astro = (
        to_number(adapter.config["driveDelayUpAstro"]) * 1000
        if not loose_eq(adapter.config["driveDelayUpAstro"], 0)
        else 20
    )
    current_time = adapter.now().strftime("%H:%M")

    if shutter_settings is None:
        return None

    # every shutter is compared with its own brightness value (#832)
    if isinstance(shutter_down_brightness_time, str) and current_time >= shutter_down_brightness_time:
        result = [
            d
            for d in shutter_settings
            if d["typeDown"] == "lightsensor"
            and (d["enabled"] is True or d["enabled"] == "true")
            and _brightness(brightness_value) <= get_brightness_limit(adapter, d, "down")
            and (brightness_down or {}).get(d["shutterName"]) is not True
        ]

        if len(result):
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
                            auto_down_state = await adapter.get_state(f"shutters.autoDown.{name_device}")

                            if auto_down_state is not None and auto_down_state.val is True:
                                shutter_settings[s]["alarmTriggerLevel"] = alarm_trigger_level
                                shutter_settings[s]["alarmTriggerAction"] = alarm_trigger_action

                                # always true in the original
                                if (
                                    shutter_settings[s]["currentAction"] != "triggered"
                                    or shutter_settings[s]["currentAction"] != "triggered_Tilted"
                                    or shutter_settings[s]["currentAction"] != "down"
                                ):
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
                                                and shutter_settings[s]["triggerAction"] != "down"
                                            ):
                                                shutter_settings[s]["currentHeight"] = target_level
                                                shutter_settings[s]["currentAction"] = down_action
                                                shutter_settings[s]["lastAutoAction"] = "Down_Brightness"
                                                shutter_settings[s]["triggerHeight"] = target_level  # reset Trigger
                                                shutter_settings[s]["triggerAction"] = down_action  # reset Trigger

                                                await set_shutter_state(
                                                    adapter, shutter_settings, shutter_settings[s], target_level,
                                                    name_device, "Lightsensor #8",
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
                                                and (
                                                    not loose_eq(shutter_settings[s]["currentHeight"], target_level)
                                                    or shutter_settings[s]["currentAction"] != down_action
                                                )
                                            ):
                                                shutter_settings[s]["currentHeight"] = target_level
                                                shutter_settings[s]["currentAction"] = down_action

                                                await set_shutter_info(
                                                    adapter, shutter_settings, shutter_settings[s], name_device
                                                )

                                                adapter.log.debug(
                                                    f"Lightsensor down {js_str(shutter_settings[s]['shutterName'])} "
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
                                                and (
                                                    loose_eq(
                                                        round_level(state.val, adapter.config["shutterStateRound"]),
                                                        shutter_settings[s]["heightDownSun"],
                                                    )
                                                    or loose_eq(
                                                        round_level(state.val, adapter.config["shutterStateRound"]),
                                                        shutter_settings[s]["heightUp"],
                                                    )
                                                    or loose_eq(
                                                        round_level(state.val, adapter.config["shutterStateRound"]),
                                                        shutter_settings[s]["triggerDrive"],
                                                    )
                                                )
                                            ):
                                                shutter_settings[s]["currentHeight"] = target_level
                                                shutter_settings[s]["currentAction"] = down_action
                                                shutter_settings[s]["lastAutoAction"] = "Down_Brightness"

                                                await set_shutter_state(
                                                    adapter, shutter_settings, shutter_settings[s], target_level,
                                                    name_device, "Lightsensor #9",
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
                                                and (
                                                    not loose_eq(shutter_settings[s]["currentHeight"], target_level)
                                                    or shutter_settings[s]["currentAction"] != down_action
                                                )
                                            ):
                                                shutter_settings[s]["currentHeight"] = target_level
                                                shutter_settings[s]["currentAction"] = down_action

                                                await set_shutter_info(
                                                    adapter, shutter_settings, shutter_settings[s], name_device
                                                )

                                                adapter.log.debug(
                                                    f"Lightsensor down {js_str(shutter_settings[s]['shutterName'])} "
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
                                                and (
                                                    loose_eq(
                                                        round_level(state.val, adapter.config["shutterStateRound"]),
                                                        shutter_settings[s]["heightDownSun"],
                                                    )
                                                    or loose_eq(
                                                        round_level(state.val, adapter.config["shutterStateRound"]),
                                                        shutter_settings[s]["heightUp"],
                                                    )
                                                    or loose_eq(
                                                        round_level(state.val, adapter.config["shutterStateRound"]),
                                                        shutter_settings[s]["triggerDrive"],
                                                    )
                                                )
                                            ):
                                                shutter_settings[s]["triggerHeight"] = target_level
                                                shutter_settings[s]["triggerAction"] = down_action

                                                adapter.log.info(
                                                    "Lightsensor #4 Will close ID: "
                                                    f"{js_str(shutter_settings[s]['shutterName'])} value: "
                                                    f"{js_str(target_level)}% after the window has been closed"
                                                )
                                                adapter.log.debug(f"save new trigger height: {js_str(target_level)}%")
                                                adapter.log.debug(
                                                    "save new trigger action: "
                                                    f"{js_str(shutter_settings[s]['triggerAction'])}"
                                                )
                                        await adapter.delay(drive_delay_astro)
                                    else:
                                        adapter.log.info(
                                            "Brighness down not moving now due to active alarm: "
                                            f"{js_str(shutter_settings[s]['shutterName'])} "
                                            f"value: {js_str(target_level)}%"
                                        )
    elif isinstance(shutter_up_brightness_time, str) and current_time > shutter_up_brightness_time:
        result = [
            d
            for d in shutter_settings
            if d["typeUp"] == "lightsensor"
            and (d["enabled"] is True or d["enabled"] == "true")
            and _brightness(brightness_value) > get_brightness_limit(adapter, d, "up")
        ]

        if len(result):
            for i in range(len(result)):
                for s in range(len(shutter_settings)):
                    if shutter_settings[s]["shutterName"] == result[i]["shutterName"]:
                        name_device = device_name(shutter_settings[s]["shutterName"])

                        if not is_in_night_position(shutter_settings[s]):
                            adapter.log.debug(
                                f"Lightsensor up {js_str(shutter_settings[s]['shutterName'])}: not in night position "
                                f"(current action: {js_str(shutter_settings[s]['currentAction'])}, last automatic "
                                f"action: {js_str(shutter_settings[s]['lastAutoAction'])}) - nothing to do"
                            )
                            continue

                        pending_alarm = await check_pending_alarm(adapter, shutter_settings[s])

                        auto_up_state = await adapter.get_state(f"shutters.autoUp.{name_device}")

                        if auto_up_state is not None and auto_up_state.val is True:
                            if not pending_alarm:
                                shutter_height: float = 0
                                # action after opening - set below only when the shutter is driven (or already
                                # there), so an open window ('triggered') keeps its state and only gets the new
                                # trigger action
                                up_action = "up"
                                if (
                                    shutter_settings[s]["currentAction"] == "sunProtect"
                                    or shutter_settings[s]["currentAction"] == "OpenInSunProtect"
                                ):
                                    shutter_height = parse_float(shutter_settings[s]["heightDownSun"])
                                    up_action = "sunProtect"
                                else:
                                    shutter_height = parse_float(shutter_settings[s]["heightUp"])

                                # saving current required values to alarmtrigger
                                shutter_settings[s]["alarmTriggerLevel"] = shutter_height
                                shutter_settings[s]["alarmTriggerAction"] = up_action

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

                                if not pending_alarm:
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
                                            and shutter_settings[s]["lastAutoAction"] != "up_Brightness"
                                        ):
                                            shutter_settings[s]["currentAction"] = up_action
                                            shutter_settings[s]["currentHeight"] = shutter_height
                                            shutter_settings[s]["lastAutoAction"] = "up_Brightness"
                                            # reset Trigger
                                            shutter_settings[s]["triggerHeight"] = shutter_settings[s]["currentHeight"]
                                            shutter_settings[s]["triggerAction"] = shutter_settings[s]["currentAction"]

                                            await set_shutter_state(
                                                adapter, shutter_settings, shutter_settings[s], shutter_height,
                                                name_device, "Lightsensor #5",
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
                                            shutter_settings[s]["currentAction"] = up_action
                                            shutter_settings[s]["currentHeight"] = shutter_height
                                            # reset Trigger
                                            shutter_settings[s]["triggerHeight"] = shutter_settings[s]["currentHeight"]
                                            shutter_settings[s]["triggerAction"] = shutter_settings[s]["currentAction"]

                                            await set_shutter_info(
                                                adapter, shutter_settings, shutter_settings[s], name_device
                                            )

                                            adapter.log.debug(
                                                f"Lightsensor up {js_str(shutter_settings[s]['shutterName'])} already "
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
                                            and shutter_settings[s]["lastAutoAction"] != "up_Brightness"
                                        ):
                                            shutter_settings[s]["currentAction"] = up_action
                                            shutter_settings[s]["currentHeight"] = shutter_height
                                            shutter_settings[s]["lastAutoAction"] = "up_Brightness"

                                            await set_shutter_state(
                                                adapter, shutter_settings, shutter_settings[s], shutter_height,
                                                name_device, "Lightsensor #6",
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
                                            shutter_settings[s]["currentAction"] = up_action
                                            shutter_settings[s]["currentHeight"] = shutter_height
                                            await set_shutter_info(
                                                adapter, shutter_settings, shutter_settings[s], name_device
                                            )

                                            adapter.log.debug(
                                                f"Lightsensor up {js_str(shutter_settings[s]['shutterName'])} already "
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
                                            shutter_settings[s]["triggerAction"] = up_action

                                            adapter.log.info(
                                                "Lightsensor #7 Will open ID: "
                                                f"{js_str(shutter_settings[s]['shutterName'])} value: "
                                                f"{js_str(shutter_height)}% after the window has been closed"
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
                                            shutter_settings[s]["triggerAction"] = up_action

                                            adapter.log.info(
                                                "Lightsensor #8 Will open ID: "
                                                f"{js_str(shutter_settings[s]['shutterName'])} value: "
                                                f"{js_str(shutter_height)}% after is the value for Lightsensor up"
                                            )
                                            adapter.log.debug(f"save new trigger height: {js_str(shutter_height)}%")
                                            adapter.log.debug(
                                                "save new trigger action: "
                                                f"{js_str(shutter_settings[s]['triggerAction'])}"
                                            )
                                await adapter.delay(drive_delay_astro)
                            else:
                                shutter_height = 0

                                if (
                                    shutter_settings[s]["currentAction"] == "sunProtect"
                                    or shutter_settings[s]["currentAction"] == "OpenInSunProtect"
                                ):
                                    shutter_height = parse_float(shutter_settings[s]["heightDownSun"])
                                else:
                                    shutter_height = parse_float(shutter_settings[s]["heightUp"])
                                adapter.log.info(
                                    "Brighness up not moving now due to active alarm: "
                                    f"{js_str(shutter_settings[s]['shutterName'])} value: {js_str(shutter_height)}%"
                                )
    return shutter_settings
