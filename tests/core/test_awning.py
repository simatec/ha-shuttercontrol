"""What is different for an awning in the logic: alarms, sun protection, closing and the tilt of a situation."""

from __future__ import annotations

from typing import Any

import pytest

from custom_components.shuttercontrol.core.awning import (
    active_alarm,
    extends_upwards,
    is_awning,
    restore_after_skip,
    retracted_level,
    tilt_target,
)
from custom_components.shuttercontrol.core.button_action import button_action
from custom_components.shuttercontrol.core.is_summer_time import check_in_summer_not_down, get_xmas_level
from custom_components.shuttercontrol.core.shutter_alarm import shutter_alarm
from custom_components.shuttercontrol.core.sun_protect import sun_protect
from custom_components.shuttercontrol.core.types import ShutterSettings

from .fakes_sun import SunHost

AWNING = "cover.awning"
ALARMS = {"alarmWind1": "wind1", "alarmWind2": "wind2", "alarmRain": "rain", "alarmFrost": "frost", "alarmFire": "fire"}


class AwningHost(SunHost):
    """Collects (level, action) of the travels and the actions of the tilts without a travel."""

    def __init__(self, level: Any, **states: Any) -> None:
        super().__init__(
            {
                **ALARMS,
                **{f"{alarm}Level": "100" for alarm in ALARMS},
                "alarmFrostLevel": "80",
                "sunProtEndElevation": 5,
                "driveDelayUpLiving": 0,
                "XMas": True,
            },
            {AWNING: level, "sensor.outside": 30, **dict.fromkeys(ALARMS.values(), False), **states},
        )
        self.default_own = True
        self.travels: list[tuple[Any, Any]] = []
        self.tilts: list[Any] = []

    async def drive_awning(self, row: ShutterSettings, level: Any, action: Any) -> None:
        self.travels.append((level, action))
        self.states[row["name"]] = level

    async def tilt_awning(self, row: ShutterSettings, action: Any) -> None:
        self.tilts.append(action)


def awning(**overrides: Any) -> ShutterSettings:
    """A retracted awning, 0 = retracted."""
    return ShutterSettings(
        {
            "deviceType": "awning",
            "shutterName": "A",
            "name": AWNING,
            "enabled": True,
            "typeUp": "living",
            "typeDown": "living",
            "triggerID": "",
            "triggerState": "false",
            "triggerStateTilted": "none",
            "autoDrive": "upDown",
            "driveAfterClose": False,
            "heightUp": "0",
            "heightDown": "0",
            "heightDownSun": "100",
            "awningTiltSun": "80",
            "awningTiltDown": "20",
            "type": "only outside temperature",
            "outsideTempSensor": "sensor.outside",
            "lightSensor": "",
            "tempOutside": "20",
            "hysteresisOutside": "5",
            "KeepSunProtect": False,
            "sunProtectEndtimerid": "",
            "currentHeight": 0,
            "currentAction": "up",
            "triggerHeight": 0,
            "triggerAction": "up",
            **{f"enableA{alarm[1:]}": True for alarm in ALARMS},
            **overrides,
        }
    )


REVERSED = {"heightUp": "100", "heightDown": "100", "heightDownSun": "10", "currentHeight": 100, "triggerHeight": 100}


def test_values() -> None:
    row = awning()
    assert is_awning(row)
    assert not is_awning(ShutterSettings({}))
    assert (retracted_level(row), extends_upwards(row)) == (0, True)
    row = awning(**REVERSED)
    assert (retracted_level(row), extends_upwards(row)) == (100, False)
    assert retracted_level(awning(awningRetracted="5")) == 5


@pytest.mark.parametrize(
    ("action", "tilt"),
    [("sunProtect", 80), ("manu_sunProtect", 80), ("down", 20), ("middle", 20), ("up", 50), ("wind1", 50),
     ("frost", 50), ("triggered", 50), ("Manu_Mode", 50), (None, 50)],
)
def test_tilt_target(action: Any, tilt: int) -> None:
    assert tilt_target(awning(), action) == tilt


@pytest.mark.parametrize("alarm", list(ALARMS))
@pytest.mark.parametrize(("extended", "retracted", "row"), [(100, 0, {}), (10, 100, REVERSED)])
async def test_alarm_retracts(alarm: str, extended: int, retracted: int, row: dict[str, Any]) -> None:
    """Not to the global levels, frost included, and it stays retracted afterwards."""
    adapter = AwningHost(extended, **{ALARMS[alarm]: True})
    rows = [awning(**{**row, "currentHeight": extended, "currentAction": "sunProtect"})]
    await shutter_alarm(adapter, alarm, rows)
    assert adapter.travels == [(retracted, ALARMS[alarm])]
    assert await active_alarm(adapter, rows[0]) == ALARMS[alarm]
    adapter.states[ALARMS[alarm]] = False
    await shutter_alarm(adapter, alarm, rows)
    assert len(adapter.travels) == 1
    assert rows[0]["currentAction"] == ("fire" if alarm == "alarmFire" else "up")


async def test_alarm_not_enabled() -> None:
    adapter = AwningHost(100, wind1=True)
    rows = [awning(enableAlarmWind1=False, currentHeight=100, currentAction="sunProtect")]
    await shutter_alarm(adapter, "alarmWind1", rows)
    assert adapter.travels == []


async def test_second_alarm_goes_on() -> None:
    adapter = AwningHost(100, wind1=True, rain=True)
    rows = [awning(currentHeight=100, currentAction="sunProtect")]
    await shutter_alarm(adapter, "alarmWind1", rows)
    adapter.states["wind1"] = False
    await shutter_alarm(adapter, "alarmWind1", rows)
    assert rows[0]["currentAction"] == "rain"
    assert {level for level, _ in adapter.travels} == {0}


@pytest.mark.parametrize("button", ["sunProtect", "closeAll", "openAll"])
@pytest.mark.parametrize("alarm", ["wind1", "rain", "frost"])
async def test_buttons_during_an_alarm(button: str, alarm: str) -> None:
    """The frost level of 80 % would extend it."""
    adapter = AwningHost(100, **{alarm: True})
    await button_action(adapter, button, [awning(currentHeight=100, heightDown="50")])
    assert {level for level, _ in adapter.travels} <= {0}
    assert adapter.states[AWNING] == 0


@pytest.mark.parametrize(("retracted", "extended", "row"), [(0, 100, {}), (100, 10, REVERSED)])
async def test_sun_protection(retracted: int, extended: int, row: dict[str, Any]) -> None:
    adapter = AwningHost(retracted)
    rows = [awning(**row, heatProtection=True, tempHeatProtection="25")]
    await sun_protect(adapter, 40, 180, rows)
    assert adapter.travels == [(extended, "sunProtect")]
    await sun_protect(adapter, 40, 180, rows)
    assert len(adapter.travels) == 1
    # far below the end of the sun protection, e.g. after a pause
    await sun_protect(adapter, -10, 180, rows)
    assert adapter.travels[1:] == [(retracted, "up")]


async def test_no_sun_protection_after_closing() -> None:
    adapter = AwningHost(0)
    await sun_protect(adapter, 40, 180, [awning(currentAction="down")])
    assert adapter.travels == []


async def test_no_christmas_and_no_summer_exception() -> None:
    adapter = AwningHost(0)
    row = awning(useXmasLevel=True, XmasLevel="100", inSummerNotDown=True)
    assert await get_xmas_level(adapter, row) == -1
    assert not await check_in_summer_not_down(adapter, row)


@pytest.mark.parametrize(
    ("level", "action"), [(100, "sunProtect"), (0, "up"), (40, "none")]
)
def test_restore_after_skip(level: int, action: str) -> None:
    row = awning(currentHeight=77, currentAction="down")
    restore_after_skip(row, level)
    assert (row["currentHeight"], row["currentAction"], row["oldHeight"]) == (level, action, level)
