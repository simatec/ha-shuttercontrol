"""Port of test/lib/shutterBrightnessSensor.test.js."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pytest

from custom_components.shuttercontrol.core.shutter_brightness_sensor import (
    add_brightness_values,
    brightness_state,
    count_missing_brightness_values,
    get_brightness_limit,
    is_brightness_down_for_all,
    is_in_night_position,
    shutter_brightness_sensor,
)
from custom_components.shuttercontrol.core.types import ShutterSettings, State

from .fakes import TZ, FakeHost

SHUTTER_ID = "cover.shutter"
WINDOW_ID = "binary_sensor.window"
NOON = datetime(2026, 1, 15, 12, 0, tzinfo=TZ)
STATES = {"shutters.autoUp.": True, "shutters.autoDown.": True}


def _config(down_time: str = "23:59") -> dict[str, Any]:
    return {
        "shutterStateRound": 1,
        "driveDelayUpAstro": 0,
        "lightsensorDown": 400,
        "lightsensorUp": 500,
        "lightsensorUpTime": "00:00",
        "lightsensorDownTime": down_time,
        "alarmWind1": "",
        "alarmWind2": "",
        "alarmRain": "",
        "alarmFrost": "",
        "alarmFire": "",
    }


def _host(position: int) -> FakeHost:
    def foreign(state_id: str) -> State | None:
        if state_id == WINDOW_ID:
            return State(True, True)
        if state_id == SHUTTER_ID:
            return State(host.level(SHUTTER_ID, position), True)
        return None

    host = FakeHost(_config(), states={"shutters.autoUp.": True}, foreign=foreign, now=NOON)
    return host


def _shutter(**overrides: Any) -> ShutterSettings:
    values: dict[str, Any] = {
        "enabled": True,
        "shutterName": "S1",
        "name": SHUTTER_ID,
        "typeUp": "lightsensor",
        "typeDown": "lightsensor",
        "triggerID": "",
        "triggerState": "none",
        "triggerStateTilted": "none",
        "autoDrive": "off",
        "heightUp": "100",
        "heightDown": "0",
        "heightDownSun": "30",
        "currentHeight": 0,
        "currentAction": "down",
        "triggerAction": "down",
        "lastAutoAction": "Down_Brightness",
    }
    return ShutterSettings({**values, **overrides})


@pytest.mark.parametrize(
    ("position", "overrides", "writes", "action"),
    [
        (0, {}, [100], "up"),
        (0, {"currentAction": "OpenInSunProtect"}, [30], "sunProtect"),
        (0, {"currentAction": "sunProtect", "lastAutoAction": "down_Sunprotect"}, [], "sunProtect"),
        (50, {"currentAction": "Manu_Mode", "lastAutoAction": "up_Sunprotect_end", "currentHeight": 100}, [],
         "Manu_Mode"),
        (0, {"currentAction": "none", "triggerAction": "none", "lastAutoAction": "none"}, [100], "up"),
        (100, {"currentAction": "none", "triggerAction": "none", "lastAutoAction": "none", "currentHeight": 100},
         [], "none"),
        (20, {"currentAction": "Manu_Mode"}, [100], "up"),
    ],
)
async def test_up_only_from_the_night_position(position: int, overrides: dict, writes: list, action: str) -> None:
    host, settings = _host(position), [_shutter(**overrides)]
    await shutter_brightness_sensor(host, 1000, settings, {})
    assert host.written(SHUTTER_ID) == writes
    assert settings[0]["currentAction"] == action


async def test_keeps_an_open_window_and_stores_the_up_position() -> None:
    host = _host(30)
    settings = [_shutter(currentAction="triggered", triggerID=WINDOW_ID, triggerState="false",
                         driveAfterClose=True, currentHeight=30)]
    await shutter_brightness_sensor(host, 1000, settings, {})
    assert host.writes == []
    assert settings[0]["currentAction"] == "triggered"
    assert settings[0]["triggerAction"] == "up"
    assert settings[0]["triggerHeight"] == 100


def test_is_in_night_position() -> None:
    assert is_in_night_position(
        ShutterSettings(currentAction="triggered", triggerAction="down", lastAutoAction="up_Brightness")
    )
    assert not is_in_night_position(
        ShutterSettings(currentAction="triggered", triggerAction="sunProtect", lastAutoAction="down_Sunprotect")
    )
    assert not is_in_night_position(
        ShutterSettings(currentAction="up", triggerAction="up", lastAutoAction="up_Brightness")
    )
    base = {"triggerAction": "none", "lastAutoAction": "none", "heightUp": "100", "heightDownSun": "30"}
    assert is_in_night_position(ShutterSettings(base, currentAction="none", currentHeight=0))
    assert not is_in_night_position(ShutterSettings(base, currentAction="none", currentHeight="100"))
    assert not is_in_night_position(ShutterSettings(base, currentAction="none", currentHeight=30))
    assert is_in_night_position(ShutterSettings(base, currentAction=None, lastAutoAction=None, currentHeight=0))


def _multi(mode: str, positions: dict[str, int]) -> FakeHost:
    host = FakeHost(
        _config("00:00" if mode == "down" else "23:59"),
        states=dict(STATES),
        now=NOON,
    )
    host.foreign = lambda state_id: (
        State(host.level(state_id, positions[state_id]), True) if state_id in positions else None
    )
    return host


def _open(name: str, **overrides: Any) -> ShutterSettings:
    values: dict[str, Any] = {
        "shutterName": name, "name": f"cover.{name}", "triggerDrive": "100", "currentHeight": 100,
        "currentAction": "up", "triggerAction": "up", "lastAutoAction": "up_Brightness",
        "inSummerNotDown": False, "useXmasLevel": False, "betweenPosition": False,
    }
    return _shutter(**{**values, **overrides})


def _by_shutter(host: FakeHost) -> dict[str, list[Any]]:
    return {entity: host.written(entity) for entity, _ in host.writes}


async def test_closes_every_shutter_at_its_own_value() -> None:
    host = _multi("down", {"cover.street": 100, "cover.garden": 100})
    settings = [_open("street", lightValueDown="500"), _open("garden", lightValueDown="300")]

    down = brightness_state(host, 450, settings)
    await shutter_brightness_sensor(host, 450, settings, {})
    assert _by_shutter(host) == {"cover.street": [0]}
    assert settings[0]["lastAutoAction"] == "Down_Brightness"
    assert settings[1]["currentAction"] == "up"

    await shutter_brightness_sensor(host, 280, settings, down)
    assert _by_shutter(host) == {"cover.street": [0], "cover.garden": [0]}

    down = brightness_state(host, 280, settings)
    assert down == {"street": True, "garden": True}
    host.writes.append(("cover.street", 100))
    await shutter_brightness_sensor(host, 250, settings, down)
    assert _by_shutter(host) == {"cover.street": [0, 100], "cover.garden": [0]}


async def test_uses_the_global_value_without_own_value() -> None:
    host = _multi("down", {"cover.a": 100, "cover.b": 100})
    settings = [_open("a", lightValueDown=""), _open("b")]
    await shutter_brightness_sensor(host, 401, settings, {})
    assert host.writes == []
    await shutter_brightness_sensor(host, 400, settings, {})
    assert _by_shutter(host) == {"cover.a": [0], "cover.b": [0]}


async def test_opens_every_shutter_at_its_own_value() -> None:
    host = _multi("up", {"cover.street": 0, "cover.garden": 0})
    closed = {"currentHeight": 0, "currentAction": "down", "triggerAction": "down",
              "lastAutoAction": "Down_Brightness"}
    settings = [_open("street", **closed, lightValueUp="800"), _open("garden", **closed, lightValueUp="450")]
    await shutter_brightness_sensor(host, 600, settings, {})
    assert _by_shutter(host) == {"cover.garden": [100]}
    await shutter_brightness_sensor(host, 900, settings, {})
    assert _by_shutter(host) == {"cover.garden": [100], "cover.street": [100]}


@pytest.mark.parametrize(
    ("shutter", "direction", "expected"),
    [
        ({"lightValueDown": "250"}, "down", 250),
        ({"lightValueDown": 0}, "down", 0),
        ({"lightValueDown": ""}, "down", 400),
        ({"lightValueDown": "abc"}, "down", 400),
        ({}, "up", 500),
        ({"lightValueUp": "1200"}, "up", 1200),
    ],
)
def test_get_brightness_limit(shutter: dict, direction: str, expected: int) -> None:
    assert get_brightness_limit(_multi("down", {}), ShutterSettings(shutter), direction) == expected


def test_migration_of_the_brightness_values() -> None:
    events = [
        ShutterSettings(shutterName="old"),
        ShutterSettings(shutterName="own", lightValueDown="300", lightValueUp="700"),
        ShutterSettings(shutterName="empty", lightValueDown="", lightValueUp=""),
    ]
    assert add_brightness_values(events, 400, 500) == [
        {"shutterName": "old", "lightValueDown": "400", "lightValueUp": "500"},
        {"shutterName": "own", "lightValueDown": "300", "lightValueUp": "700"},
        {"shutterName": "empty", "lightValueDown": "", "lightValueUp": ""},
    ]
    assert events[0] == {"shutterName": "old"}

    events = [events[0], None, ShutterSettings(shutterName="own", lightValueDown="300", lightValueUp="")]
    assert count_missing_brightness_values(events) == 1
    assert count_missing_brightness_values(add_brightness_values(events, 400, 500)) == 0
    assert count_missing_brightness_values(add_brightness_values(events, None, None)) == 0
    assert add_brightness_values(events, None, None)[0] == {
        "shutterName": "old", "lightValueDown": "", "lightValueUp": "",
    }
    assert count_missing_brightness_values(None) == 0
    assert count_missing_brightness_values([]) == 0


def test_is_brightness_down_for_all() -> None:
    assert not is_brightness_down_for_all({})
    assert not is_brightness_down_for_all({"a": True, "b": False})
    assert is_brightness_down_for_all({"a": True, "b": True})
