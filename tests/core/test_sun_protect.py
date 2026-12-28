"""Sun protection (heatProtection.test.js, sunProtect.test.js, sunProtectResources.test.js and every type)."""

from __future__ import annotations

from typing import Any

import pytest

from custom_components.shuttercontrol.core.sun_protect import _hysteresis, sun_protect
from custom_components.shuttercontrol.core.types import ShutterSettings

from .fakes_sun import SunHost

LEVEL = "cover.s1"
OUTSIDE = "sensor.outside"
INSIDE = "sensor.inside"
LIGHT = "sensor.light"
WINDOW = "binary_sensor.window"
DRIVE_DELAY = 20  # seconds

HEAT_TYPES = [
    "in- & outside temperature",
    "in- & outside temperature and direction",
    "outside temperature and direction",
    "only outside temperature",
]
TYPES = [*HEAT_TYPES, "only direction", "only inside temperature"]


def host(level: Any = 30, **states: Any) -> SunHost:
    adapter = SunHost({"sunProtEndElevation": 0}, {LEVEL: level, OUTSIDE: 25, INSIDE: 25, LIGHT: 500, **states})
    adapter.default_own = True  # shutters.autoSun.*
    return adapter


def protected(**overrides: Any) -> ShutterSettings:
    """A shutter in sun protection (30 %)."""
    return ShutterSettings(
        {
            "shutterName": "S1",
            "name": LEVEL,
            "enabled": True,
            "type": "only outside temperature",
            "triggerID": "",
            "triggerState": "false",
            "triggerStateTilted": "none",
            "autoDrive": "onlyDown",
            "driveAfterClose": False,
            "outsideTempSensor": OUTSIDE,
            "tempSensor": INSIDE,
            "lightSensor": LIGHT,
            "tempOutside": "20",
            "hysteresisOutside": "5",
            "tempInside": 22,
            "hysteresisInside": 5,
            "valueLight": "100",
            "hysteresisLight": 50,
            "direction": "180",
            "directionRange": "50",
            "heightUp": 100,
            "heightDown": 0,
            "heightDownSun": 30,
            "currentHeight": 30,
            "currentAction": "sunProtect",
            "triggerAction": "",
            "firstCompleteUp": True,
            "lastAutoAction": "down_Sunprotect",
            "KeepSunProtect": False,
            "heatProtection": False,
            "tempHeatProtection": 30,
            "sunProtectEndDely": 1,
            "sunProtectEndtimerid": "",
            **overrides,
        }
    )


def is_open(**overrides: Any) -> ShutterSettings:
    return protected(**{"currentHeight": 100, "currentAction": "up", "lastAutoAction": "up", **overrides})


async def evening(adapter: SunHost, rows: list[ShutterSettings]) -> None:
    """Cool and dark: run until the end delay has expired and the sun protection ended."""
    adapter.states.update({OUTSIDE: 15, INSIDE: 18, LIGHT: 20})
    await sun_protect(adapter, 30, 180, rows)
    adapter.wait(60000)
    await sun_protect(adapter, 30, 180, rows)


# ---- heat protection (#794) -------------------------------------------------------------------------------


async def test_heat_closes_the_shutter_and_the_protection_ends_later() -> None:
    adapter = host(**{OUTSIDE: 32})
    rows = [protected(heatProtection=True)]
    await sun_protect(adapter, 30, 180, rows)
    assert adapter.values == [0]
    assert rows[0]["currentAction"] == "sunProtect"
    await evening(adapter, rows)
    assert adapter.values == [0, 100]


async def test_hot_but_cloudy_keeps_the_sun_protection() -> None:
    adapter = host(**{OUTSIDE: 32, LIGHT: 20})
    rows = [protected(heatProtection=True)]
    await sun_protect(adapter, 30, 180, rows)
    assert adapter.values == []
    assert rows[0]["currentAction"] == "sunProtect"
    await evening(adapter, rows)
    assert adapter.values == [100]
    assert rows[0]["currentAction"] == "up"


async def test_heat_closes_the_shutter_when_the_sun_comes_out_later() -> None:
    adapter = host(**{OUTSIDE: 32, LIGHT: 20})
    rows = [protected(heatProtection=True)]
    await sun_protect(adapter, 30, 180, rows)
    assert adapter.values == []
    adapter.states[LIGHT] = 500
    await sun_protect(adapter, 30, 180, rows)
    assert adapter.values == [0]
    assert rows[0]["currentAction"] == "sunProtect"


async def test_heat_with_inside_temperature() -> None:
    # hot outside, the room is below 22 °C but above the hysteresis (20.9 °C)
    adapter = host(**{OUTSIDE: 32, INSIDE: 21.5})
    rows = [protected(heatProtection=True, type="in- & outside temperature")]
    await sun_protect(adapter, 30, 180, rows)
    assert adapter.values == []
    assert rows[0]["currentAction"] == "sunProtect"
    await evening(adapter, rows)
    assert adapter.values == [100]


# ---- end delay --------------------------------------------------------------------------------------------


async def test_end_after_the_delay() -> None:
    adapter = host(**{LIGHT: 20})
    rows = [protected()]
    await sun_protect(adapter, 30, 180, rows)
    assert adapter.values == []
    adapter.wait(59999)
    assert rows[0]["sunProtectEndtimerid"] not in ("", "0")
    adapter.wait(1)
    assert rows[0]["sunProtectEndtimerid"] == "0"
    await sun_protect(adapter, 30, 180, rows)
    assert adapter.values == [100]
    assert rows[0]["sunProtectEndtimerid"] == ""


async def test_delay_starts_again_when_it_was_bright_in_between() -> None:
    adapter = host(**{LIGHT: 20})
    rows = [protected()]
    await sun_protect(adapter, 30, 180, rows)
    adapter.wait(60000)
    assert rows[0]["sunProtectEndtimerid"] == "0"
    adapter.states[LIGHT] = 200
    await sun_protect(adapter, 30, 180, rows)
    assert rows[0]["sunProtectEndtimerid"] == ""
    adapter.states[LIGHT] = 20
    await sun_protect(adapter, 30, 180, rows)
    assert adapter.values == []
    assert rows[0]["sunProtectEndtimerid"] in adapter.timers


async def test_bright_again_stops_the_running_delay() -> None:
    adapter = host(**{LIGHT: 20})
    rows = [protected()]
    await sun_protect(adapter, 30, 180, rows)
    adapter.states[LIGHT] = 200
    await sun_protect(adapter, 30, 180, rows)
    assert rows[0]["sunProtectEndtimerid"] == ""
    assert adapter.timers == []


@pytest.mark.parametrize(
    ("percent", "value", "expected"), [("5", "22", 20.9), (0, 0.125, 0.13), (0, -0.125, -0.13), (50, "30000", 15000)]
)
def test_hysteresis(percent: Any, value: Any, expected: float) -> None:
    assert _hysteresis(percent, value) == expected
    assert _hysteresis(None, value) != _hysteresis(None, value)  # NaN


# ---- every type -------------------------------------------------------------------------------------------


@pytest.mark.parametrize("kind", TYPES)
async def test_start_and_end(kind: str) -> None:
    adapter = host(100)
    rows = [is_open(type=kind)]
    await sun_protect(adapter, 30, 180, rows)
    assert adapter.values == [30]
    assert rows[0]["currentAction"] == "sunProtect"
    assert adapter.own["shutters.autoState.S1"] == "sunProtect"
    adapter.states.update({OUTSIDE: 10, INSIDE: 10})
    await sun_protect(adapter, 30, 240, rows)
    assert adapter.values == [30, 100]
    assert (rows[0]["currentAction"], rows[0]["lastAutoAction"]) == ("up", "up_Sunprotect_end")


@pytest.mark.parametrize("kind", TYPES)
async def test_inverted_levels(kind: str) -> None:
    adapter = host(0)
    rows = [is_open(type=kind, heightUp="0", heightDown="100", heightDownSun="70", currentHeight="0")]
    await sun_protect(adapter, 30, 180, rows)
    assert adapter.values == [70]


@pytest.mark.parametrize("kind", [kind for kind in TYPES if "direction" in kind])
@pytest.mark.parametrize("azimuth", [130, 230])
async def test_outside_the_direction(kind: str, azimuth: int) -> None:
    adapter = host(100)
    await sun_protect(adapter, 30, azimuth, [is_open(type=kind)])
    assert adapter.values == []


@pytest.mark.parametrize("kind", TYPES)
async def test_open_window_is_made_up_for_after_closing(kind: str) -> None:
    adapter = host(100, **{WINDOW: True})
    row = is_open(type=kind, triggerID=WINDOW, driveAfterClose=True, autoDrive="onlyUp")
    await sun_protect(adapter, 30, 180, [row])
    assert adapter.values == []
    assert (row["triggerAction"], row["triggerHeight"]) == ("sunProtect", 30)
    adapter.states.update({OUTSIDE: 10, INSIDE: 10})
    row["autoDrive"] = "onlyDown"
    await sun_protect(adapter, 30, 240, [row])
    assert adapter.values == []
    assert (row["triggerAction"], row["triggerHeight"]) == ("up", 100)


@pytest.mark.parametrize("kind", TYPES)
async def test_closed_shutter_opens_into_the_sun_protection(kind: str) -> None:
    adapter = host(0)
    row = is_open(type=kind, currentHeight=0, currentAction="none")
    await sun_protect(adapter, 30, 180, [row])
    assert row["currentAction"] == "OpenInSunProtect"
    # the original does not publish the state for this one type
    published = kind != "in- & outside temperature and direction"
    assert ("shutters.autoState.S1" in adapter.own) is published
    adapter.states.update({OUTSIDE: 10, INSIDE: 10})
    await sun_protect(adapter, 30, 240, [row])
    assert row["currentAction"] == "none"
    assert adapter.values == []


@pytest.mark.parametrize("kind", TYPES)
async def test_restart_in_sun_protection_position(kind: str) -> None:
    adapter = host(30)
    row = protected(type=kind, currentAction="")
    await sun_protect(adapter, 30, 180, [row])
    assert row["currentAction"] == "sunProtect"


@pytest.mark.parametrize("kind", TYPES)
async def test_pending_alarm(kind: str) -> None:
    adapter = host(100, rain=True)
    adapter.config["alarmRain"] = "rain"
    row = is_open(type=kind, enableAlarmRain=True)
    await sun_protect(adapter, 30, 180, [row])
    assert adapter.values == []
    assert (row["alarmTriggerAction"], row["alarmTriggerLevel"]) == ("sunProtect", 30)
    adapter.states.update({OUTSIDE: 10, INSIDE: 10})
    await sun_protect(adapter, 30, 240, [row])
    assert (row["alarmTriggerAction"], row["alarmTriggerLevel"]) == ("up", 100)


@pytest.mark.parametrize("change", [{"currentAction": "Manu_Mode"}, {"currentHeight": 60}, {"enabled": False}])
async def test_not_started(change: dict[str, Any]) -> None:
    adapter = host(100)
    await sun_protect(adapter, 30, 180, [is_open(**change)])
    assert adapter.values == []


async def test_keep_sun_protect() -> None:
    adapter = host(**{OUTSIDE: 10})
    row = protected(KeepSunProtect=True)
    await sun_protect(adapter, 30, 180, [row])
    await sun_protect(adapter, -0.5, 180, [row])
    assert adapter.values == []


@pytest.mark.parametrize(("elevation", "drives"), [(0, [100]), (-0.9, [100]), (-1.1, [])])
async def test_end_elevation(elevation: float, drives: list[int]) -> None:
    adapter = host()
    row = protected(currentAction="manu_sunProtect")
    await sun_protect(adapter, elevation, 180, [row])
    assert adapter.values == drives


async def test_end_elevation_with_open_window() -> None:
    adapter = host(100, **{WINDOW: True})
    row = protected(triggerID=WINDOW, driveAfterClose=True, triggerAction="sunProtect", triggerHeight=30)
    await sun_protect(adapter, -0.5, 180, [row])
    assert adapter.values == []
    assert (row["triggerAction"], row["triggerHeight"]) == ("up", 100)


async def test_missing_sensor_values_count_as_zero() -> None:
    adapter = host(**{OUTSIDE: None})
    row = protected()
    await sun_protect(adapter, 30, 180, [row])
    assert adapter.values == [100]


# ---- resources --------------------------------------------------------------------------------------------


def resources_host(position: Any = 30, **sensors: Any) -> SunHost:
    states = {f"cover.{name}": position for name in "ABC"}
    adapter = SunHost({"driveDelayUpAstro": DRIVE_DELAY, "sunProtEndElevation": 1}, {**states, **sensors})
    adapter.default_own = True
    return adapter


def plain(name: str, **overrides: Any) -> ShutterSettings:
    return ShutterSettings(
        {
            "enabled": True,
            "shutterName": name,
            "name": f"cover.{name}",
            "type": "only outside temperature",
            "triggerID": "",
            "heightUp": "100",
            "heightDown": "0",
            "heightDownSun": "30",
            "tempSensor": "",
            "outsideTempSensor": OUTSIDE,
            "lightSensor": "",
            "currentAction": "up",
            "currentHeight": 100,
            "KeepSunProtect": False,
            "triggerState": "none",
            "triggerStateTilted": "none",
            "autoDrive": "off",
            "sunProtectEndtimerid": "",
            **overrides,
        }
    )


def checked(adapter: SunHost) -> list[str]:
    prefix = "shutters.autoSun."
    return [state_id.removeprefix(prefix) for state_id in adapter.own_reads if state_id.startswith(prefix)]


SUNNY = {
    "tempOutside": "20",
    "lightSensor": LIGHT,
    "valueLight": "30000",
    "hysteresisOutside": "5",
    "hysteresisLight": "45",
}


async def test_no_drive_delay_without_a_drive() -> None:
    adapter = resources_host()
    await sun_protect(adapter, 30, 180, [plain("A"), plain("B"), plain("C")])
    assert checked(adapter) == ["A", "B", "C"]
    assert adapter.delays == [2000]


async def test_drive_delay_after_a_drive() -> None:
    adapter = resources_host()
    await sun_protect(adapter, 0.5, 250, [plain("A", currentAction="sunProtect", currentHeight=30)])
    assert adapter.values == [100]
    assert adapter.delays == [2000, DRIVE_DELAY * 1000]


async def test_only_shutters_with_the_changed_sensor() -> None:
    rows = [
        plain("A"),
        plain("B", outsideTempSensor="sensor.other"),
        plain("C", outsideTempSensor="", lightSensor=OUTSIDE),
    ]
    adapter = resources_host()
    await sun_protect(adapter, 30, 180, rows, OUTSIDE)
    assert checked(adapter) == ["A", "C"]
    # sun position changes check all shutters
    adapter = resources_host()
    await sun_protect(adapter, 30, 180, rows)
    assert checked(adapter) == ["A", "B", "C"]


async def test_shared_sensor_is_read_once_per_run() -> None:
    adapter = resources_host(100, **{OUTSIDE: 25, LIGHT: 1000})
    rows = [plain(name, **SUNNY) for name in "ABC"]
    await sun_protect(adapter, 30, 180, rows)
    assert adapter.values == []
    assert (adapter.reads.count(OUTSIDE), adapter.reads.count(LIGHT)) == (1, 1)
    await sun_protect(adapter, 30, 180, rows)
    assert adapter.reads.count(OUTSIDE) == 2


async def test_sensors_are_read_again_after_the_drive_delay() -> None:
    adapter = resources_host(100, **{OUTSIDE: 25, LIGHT: 50000})
    rows = [plain(name, **SUNNY) for name in "ABC"]
    await sun_protect(adapter, 30, 180, rows)
    assert adapter.values == [30, 30, 30]
    assert [row["currentAction"] for row in rows] == ["sunProtect"] * 3
    assert adapter.reads.count(LIGHT) == 3


async def test_it_gets_dark_during_the_drive_delay() -> None:
    adapter = resources_host(100, **{OUTSIDE: 25, LIGHT: 50000})

    def on_delay(ms: float) -> None:
        if ms == DRIVE_DELAY * 1000:
            adapter.states[LIGHT] = 1000

    adapter.on_delay = on_delay
    rows = [plain(name, **SUNNY) for name in "ABC"]
    await sun_protect(adapter, 30, 180, rows)
    assert adapter.values == [30]
    assert [row["currentAction"] for row in rows] == ["sunProtect", "up", "up"]
