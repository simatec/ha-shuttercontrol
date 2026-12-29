"""Alarms (shutterAlarm.test.js, alarmTriggerLevel.test.js and every alarm type)."""

from __future__ import annotations

from datetime import timedelta
import math
from typing import Any

import pytest

from custom_components.shuttercontrol.core.elevation_down import elevation_down
from custom_components.shuttercontrol.core.set_shutter import set_shutter_state
from custom_components.shuttercontrol.core.shutter_alarm import (
    check_frost_alarm,
    check_pending_alarm,
    has_alarm_trigger_level,
    is_alarm_state_changed,
    shutter_alarm,
)
from custom_components.shuttercontrol.core.types import ShutterSettings, State

from .fakes_sun import SunHost

SHUTTER = "cover.shutter"
WINDOW = "binary_sensor.window"
ALL_ALARMS = {
    "alarmWind1": "wind1",
    "alarmWind2": "wind2",
    "alarmRain": "rain",
    "alarmFrost": "frost",
    "alarmFire": "fire",
}
LEVELS = {
    "alarmWind1Level": "100",
    "alarmWind2Level": "90",
    "alarmRainLevel": "80",
    "alarmFrostLevel": "10",
    "alarmFireLevel": "100",
}


def host(level: Any = 0, window: Any = None, **active: Any) -> SunHost:
    states = {SHUTTER: level, **{entity: active.get(entity, False) for entity in ALL_ALARMS.values()}}
    if window is not None:
        states[WINDOW] = window
    return SunHost({**ALL_ALARMS, **LEVELS}, states)


def shutter(**overrides: Any) -> ShutterSettings:
    return ShutterSettings(
        {
            "enabled": True,
            "shutterName": "test shutter",
            "name": SHUTTER,
            "triggerID": "",
            "triggerState": "false",
            "triggerStateTilted": "none",
            "triggerDrive": "100",
            "heightUp": "100",
            "heightDown": "0",
            "driveAfterClose": False,
            "enableAlarmWind1": True,
            "enableAlarmWind2": True,
            "enableAlarmRain": True,
            "enableAlarmFrost": True,
            "enableAlarmFire": True,
            "currentHeight": 0,
            "currentAction": "down",
            "triggerHeight": 0,
            "triggerAction": "down",
            **overrides,
        }
    )


def test_is_alarm_state_changed() -> None:
    assert is_alarm_state_changed(State(False, ts=1000, lc=1000)) is True
    # only refreshed with the same value
    assert is_alarm_state_changed(State(False, ts=2000, lc=1000)) is False
    # time of the last change unknown
    assert is_alarm_state_changed(State(True, ts=2000, lc=None)) is True  # type: ignore[arg-type]
    assert is_alarm_state_changed(None) is False


@pytest.mark.parametrize(
    ("level", "expected"), [(0, True), ("35", True), (None, False), ("", False), (math.nan, False)]
)
def test_has_alarm_trigger_level(level: Any, expected: bool) -> None:
    assert has_alarm_trigger_level(ShutterSettings(alarmTriggerLevel=level)) is expected
    assert has_alarm_trigger_level(ShutterSettings()) is False


async def test_end_drives_back_to_the_saved_position() -> None:
    adapter = host(80)
    row = shutter(currentAction="rain", alarmTriggerLevel=30, alarmTriggerAction="sunProtect")
    await shutter_alarm(adapter, "alarmRain", [row])
    assert adapter.drives == [(SHUTTER, 30)]
    assert row["currentAction"] == "sunProtect"


async def test_end_does_not_drive_without_a_saved_position() -> None:
    adapter = host(80)
    row = shutter(currentAction="rain", currentHeight=80)
    await shutter_alarm(adapter, "alarmRain", [row])
    assert adapter.drives == []
    assert row["currentHeight"] == 80


async def test_set_shutter_state_sends_only_valid_levels() -> None:
    adapter = host()
    row = shutter()
    await set_shutter_state(adapter, [row], row, math.nan, "test_shutter", "test", reason="schedule")
    await set_shutter_state(adapter, [row], row, None, "test_shutter", "test", reason="schedule")
    assert adapter.drives == []
    await set_shutter_state(adapter, [row], row, 0, "test_shutter", "test", reason="schedule")
    assert adapter.drives == [(SHUTTER, 0)]


@pytest.mark.parametrize("alarm", ALL_ALARMS)
async def test_alarm_and_way_back(alarm: str) -> None:
    entity = ALL_ALARMS[alarm]
    level = int(LEVELS[f"{alarm}Level"])
    adapter = host(0, **{entity: True})
    row = shutter()
    await shutter_alarm(adapter, alarm, [row])
    assert adapter.values == [level]
    assert (row["currentAction"], row["currentHeight"]) == (entity, level)
    assert (row["alarmTriggerAction"], row["alarmTriggerLevel"]) == ("down", 0)
    assert ("shutters.autoState.test_shutter", entity, True) in adapter.written

    adapter.states[entity] = False
    await shutter_alarm(adapter, alarm, [row])
    # the fire alarm never drives back
    assert adapter.values == ([level] if alarm == "alarmFire" else [level, 0])


async def test_next_alarm_when_one_ends() -> None:
    adapter = host(100, wind2=True, rain=True)
    row = shutter(currentAction="wind1", currentHeight=100, alarmTriggerLevel=0, alarmTriggerAction="down")
    await shutter_alarm(adapter, "alarmWind1", [row])
    assert adapter.values == [80]
    assert row["currentAction"] == "rain"

    adapter.states.update(wind2=False, rain=False, frost=True)
    await shutter_alarm(adapter, "alarmRain", [row])
    # the shutter was closed before the alarm: only to the frost level
    assert adapter.values == [80, 10]
    assert row["currentAction"] == "frost"


async def test_nothing_drives_against_a_fire_alarm() -> None:
    adapter = host(100, fire=True, wind2=True, rain=True, frost=True, wind1=True)
    row = shutter(currentAction="fire", currentHeight=100)
    for alarm in ("alarmWind2", "alarmRain", "alarmFrost"):
        await shutter_alarm(adapter, alarm, [row])
    assert adapter.drives == []


async def test_frost_only_concerns_closed_shutters() -> None:
    adapter = host(50, frost=True)
    row = shutter(currentHeight=50, currentAction="middle")
    await shutter_alarm(adapter, "alarmFrost", [row])
    assert adapter.drives == []
    assert row["currentAction"] == "middle"


async def test_open_window_keeps_the_trigger_position() -> None:
    adapter = host(100, True, rain=True)
    row = shutter(
        triggerID=WINDOW, driveAfterClose=True, currentHeight=100, currentAction="triggered", triggerDrive="70"
    )
    await shutter_alarm(adapter, "alarmRain", [row])
    assert (row["alarmTriggerLevel"], row["alarmTriggerAction"]) == (0, "down")
    adapter.states["rain"] = False
    await shutter_alarm(adapter, "alarmRain", [row])
    # back to the open window level, the shutter closes with the window
    assert adapter.values == [80, 70]
    assert (row["triggerHeight"], row["triggerAction"], row["currentAction"]) == (0, "down", "triggered")


async def test_only_enabled_shutters() -> None:
    adapter = host(0, rain=True)
    rows = [shutter(enabled=False), shutter(shutterName="b", enableAlarmRain=False)]
    assert await shutter_alarm(adapter, "alarmRain", rows) is rows
    assert adapter.drives == []


async def test_check_pending_and_frost_alarm() -> None:
    adapter = host(frost=True)
    assert await check_pending_alarm(adapter, shutter()) is False
    assert await check_frost_alarm(adapter, shutter()) is True
    assert await check_pending_alarm(adapter, shutter(currentAction="fire")) is True
    adapter.states["rain"] = True
    assert await check_pending_alarm(adapter, shutter()) is True
    assert await check_pending_alarm(adapter, shutter(enableAlarmRain=False)) is False


# ---- alarm position (alarmTriggerLevel) of the elevation drive --------------------------------------------


def elevation_host(rain: bool = False, summer: bool = False) -> SunHost:
    adapter = SunHost(
        {"alarmRain": "rain", "betweenPositionTime": "00:00", "sunProtEndElevation": -90},
        {"rain": rain, SHUTTER: 100},
    )
    adapter.default_own = True
    days = [adapter.now() + timedelta(days=offset) for offset in (-1, 1)] if summer else []
    for key, day in zip(("SummerStart", "SummerEnd"), days, strict=False):
        adapter.config[key] = f"{day.day}.{day.month}."
    return adapter


def elevation_shutter(**overrides: Any) -> ShutterSettings:
    return shutter(
        typeUp="living",
        typeDown="elevation",
        elevation="8",
        betweenPosition=False,
        inSummerNotDown=False,
        currentHeight=100,
        currentAction="up",
        alarmTriggerLevel=100,
        alarmTriggerAction="up",
        **overrides,
    )


@pytest.mark.parametrize(
    ("elevation", "options", "in_summer_not_down", "drives", "saved"),
    [
        (30, {}, False, [], (100, "up")),
        (8, {"summer": True}, True, [], (100, "up")),
        (8, {}, False, [0], (0, "down")),
        # an alarm holds the shutter: it closes after the alarm
        (8, {"rain": True}, False, [], (0, "down")),
    ],
)
async def test_alarm_position_of_the_elevation_drive(
    elevation: float, options: dict[str, bool], in_summer_not_down: bool, drives: list[int], saved: tuple[int, str]
) -> None:
    adapter = elevation_host(**options)
    row = elevation_shutter()
    row["inSummerNotDown"] = in_summer_not_down
    await elevation_down(adapter, elevation, 200, [row])
    assert adapter.values == drives
    assert (row["alarmTriggerLevel"], row["alarmTriggerAction"]) == saved


@pytest.mark.parametrize("ended", ["alarmWind1", "alarmWind2", "alarmRain"])
async def test_alarm_that_is_not_enabled_does_not_move(ended: str) -> None:
    others = {entity: True for alarm, entity in ALL_ALARMS.items() if alarm not in (ended, "alarmFire")}
    adapter = host(100, **others)
    enabled = {f"enableA{alarm[1:]}": alarm == ended for alarm in ALL_ALARMS}
    row = shutter(currentAction=ALL_ALARMS[ended], currentHeight=100, alarmTriggerLevel=0, alarmTriggerAction="down",
                  **enabled)  # fmt: skip
    await shutter_alarm(adapter, ended, [row])
    # back to the position before the alarm, not to the position of another alarm
    assert adapter.values == [0]
    assert row["currentAction"] == "down"


async def test_position_is_saved_while_an_alarm_that_is_not_enabled_is_active() -> None:
    adapter = host(30, wind1=True, frost=True)
    row = shutter(enableAlarmFrost=False, currentHeight=30, currentAction="sunProtect")
    await shutter_alarm(adapter, "alarmWind1", [row])
    assert adapter.values == [100]
    assert (row["alarmTriggerAction"], row["alarmTriggerLevel"]) == ("sunProtect", 30)


async def test_frost_position_after_a_storm_at_christmas() -> None:
    adapter = host(100, frost=True)
    row = shutter(currentAction="wind1", currentHeight=100, alarmTriggerLevel=0, alarmTriggerAction="Xmas")
    await shutter_alarm(adapter, "alarmWind1", [row])
    assert adapter.values == [10]
    assert row["currentAction"] == "frost"

    adapter.states["frost"] = False
    await shutter_alarm(adapter, "alarmFrost", [row])
    assert adapter.values == [10, 0]
    assert row["currentAction"] == "Xmas"
