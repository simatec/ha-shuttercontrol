"""Own conditions of the sun protection: sunConditionEntity, sunElevationMin/Max and sunProtectStartDely."""

from __future__ import annotations

from typing import Any

import pytest

from .test_pause_sleep import GO_ON, PAUSE, SUN
from .test_waiting_drives import ALARMS, ENABLED, QUIET
from .virtual import Day, day, move, press, put, restart, shutter, window

START, END, HEAT = "sun_protection_start", "sun_protection_end", "heat_protection"
# the sun shines on the window from 11:05 to 15:10
PLAIN = [("11:05", 30, START), ("15:10", 100, END)]
OUTSIDE = {"type": "only outside temperature", "outsideTempSensor": "t.o", "tempOutside": "22", "directionRange": "50"}


def protected(**settings: Any) -> dict[str, Any]:
    return shutter(**{"typeUp": "off", "typeDown": "off", **SUN, **settings})


def run(row: Any, *events: Any, **more: Any) -> Day:
    return day(row, *events, **{"begin": "2:00", **more})


def test_without_the_settings() -> None:
    assert run(protected()).drives == PLAIN


# ---- condition -------------------------------------------------------------------------------------------


def test_condition_is_needed_for_the_start() -> None:
    row = protected(sunConditionEntity="b.c")
    assert run(row, states={"b.c": "off"}).drives == []
    assert run(row, states={"b.c": "on"}).drives == PLAIN
    # changes are looked at right away
    result = run(row, ("12:02", put("b.c", "on")), ("13:02", put("b.c", "off")), states={"b.c": "off"})
    assert result.drives == [("12:02", 30, START), ("13:02", 100, END)]


def test_condition_with_keep_sun_protect() -> None:
    row = protected(sunConditionEntity="b.c", KeepSunProtect=True)
    result = run(row, ("13:00", put("b.c", "off")), states={"b.c": "on"})
    assert result.drives == [("11:05", 30, START)]


def test_condition_without_a_value() -> None:
    row = protected(sunConditionEntity="b.c")
    assert run(row, states={"b.c": "unavailable"}).drives == PLAIN
    assert run(row, ("10:00", put("b.c", "unavailable")), states={"b.c": "off"}).drives == []
    assert run(row, ("13:00", put("b.c", "unavailable")), states={"b.c": "on"}).drives == PLAIN


@pytest.mark.parametrize("kind", ["in- & outside temperature", "in- & outside temperature and direction",
                                  "outside temperature and direction", "only direction", "only outside temperature",
                                  "only inside temperature"])  # fmt: skip
def test_conditions_for_all_types(kind: str) -> None:
    row = protected(
        type=kind, tempSensor="t.i", tempInside="22", outsideTempSensor="t.o", tempOutside="22", lightSensor="",
        sunConditionEntity="b.c",
    )  # fmt: skip
    events = [("12:00", put("b.c", "on")), ("13:00", put("b.c", "off"))]
    result = run(row, *events, states={"t.i": 25, "t.o": 25, "b.c": "off"})
    assert result.drives == [("12:00", 30, START), ("13:00", 100, END)]
    # the highest elevation ends it, too: the sun is above 58 degrees from 12:05 to 14:15
    result = run({**row, "sunConditionEntity": "", "sunElevationMax": "58"}, end="13:30", states={"t.i": 25, "t.o": 25})
    assert result.drives[-1] == ("12:05", 100, END)


def test_condition_does_not_end_a_manual_drive() -> None:
    row = protected(sunConditionEntity="b.c")
    result = run(row, ("12:00", move("A", 60)), ("13:00", put("b.c", "off")), states={"b.c": "on"})
    assert result.drives == [("11:05", 30, START)]


def test_condition_has_no_say_during_an_alarm() -> None:
    row = protected(sunConditionEntity="b.c", **ENABLED)
    result = run(
        row, ("12:00", put("b.wind", True)), ("12:30", put("b.c", "off")), ("13:00", put("b.wind", False)),
        states=QUIET | {"b.c": "on"}, config=ALARMS,
    )  # fmt: skip
    assert result.drives == [("11:05", 30, START), ("12:00", 60, "alarm_wind"), ("13:00", 100, "alarm_end")]


def test_condition_and_open_window() -> None:
    row = window(typeUp="off", typeDown="off", triggerChange="off", sunConditionEntity="b.c", **SUN)
    events = [("10:00", put("win.A", "2")), ("13:02", put("win.A", "0"))]
    # the protection is remembered until the window is closed
    assert run(row, *events, states={"win.A": "0", "b.c": "on"}).drives[0] == ("13:02", 30, "window_closed")
    # and forgotten when the condition does not hold any more
    result = run(row, *events, ("12:00", put("b.c", "off")), states={"win.A": "0", "b.c": "on"})
    assert [entry for entry in result.drives if entry[1] == 30] == []


# ---- elevation -------------------------------------------------------------------------------------------


WIDE = {"directionRange": "170"}


def test_lowest_elevation() -> None:
    row = protected(**WIDE, sunElevationMin="30")
    assert run(row).drives == [("08:30", 30, START), ("17:50", 100, END)]
    assert run({**row, "KeepSunProtect": True}).drives == [("08:30", 30, START)]
    # without it the setting for all shutters counts
    assert [entry[1:] for entry in run(protected(**WIDE)).drives] == [(30, START), (100, END)]


def test_the_morning_does_not_end_anything() -> None:
    # protected by a button before the sun is high enough
    result = run(protected(**WIDE, sunElevationMin="30"), ("7:00", press("sunProtect")), end="12:00")
    assert result.drives == [("07:00", 30, "button")]


def test_lowest_elevation_reached_while_not_running() -> None:
    result = run(protected(**WIDE, sunElevationMin="30"), ("16:00", restart(down=3 * 3600)))
    assert result.drives == [("08:30", 30, START), ("19:05", 100, END)]


def test_lowest_elevation_per_shutter() -> None:
    rows = [protected(**WIDE, sunElevationMin="30"), {**protected(**WIDE), "shutterName": "B", "name": "dev.B"}]
    result = run(rows)
    assert [entry[1] for entry in result.drives if entry[0] == "A"] == ["08:30", "17:50"]
    assert [entry[1] for entry in result.drives if entry[0] == "B"] != ["08:30", "17:50"]


def test_highest_elevation() -> None:
    row = protected(sunElevationMax="58")
    expected = [("11:05", 30, START), ("12:05", 100, END), ("14:15", 30, START), ("15:10", 100, END)]
    assert run(row).drives == expected
    assert run({**row, "KeepSunProtect": True}).drives == expected[:1]


# ---- delay before the start ------------------------------------------------------------------------------


def delayed(**settings: Any) -> dict[str, Any]:
    return protected(sunProtectStartDely="30", **settings)


def test_delay() -> None:
    assert run(delayed()).drives == [("11:35", 30, START), ("15:10", 100, END)]


def test_delay_begins_again_when_a_condition_is_lost() -> None:
    row = delayed(sunConditionEntity="b.c")
    result = run(row, ("11:20", put("b.c", "off")), ("11:21", put("b.c", "on")), states={"b.c": "on"})
    assert result.drives[0] == ("11:51", 30, START)
    result = run(delayed(**OUTSIDE), *[(f"12:{minute}", put("t.o", temp)) for minute, temp in
                                       (("00", 25), ("20", 21), ("30", 25))], states={"t.o": 10})  # fmt: skip
    assert result.drives[0] == ("13:00", 30, START)


@pytest.mark.parametrize("event", [move("A", 60), press("closeAll"), restart(down=1)])
def test_delay_ends_with_something_newer(event: Any) -> None:
    result = run(delayed(), ("11:20", event), end="11:40")
    assert START not in [entry[2] for entry in result.drives]


def test_delay_and_pause() -> None:
    result = run(delayed(), ("11:20", PAUSE), ("11:21", GO_ON))
    assert result.drives[0] == ("11:51", 30, START)


def test_delay_and_closing_by_the_schedule() -> None:
    result = run(delayed(typeDown="living"), end="11:40", config={"W_shutterDownLiving": "11:20"})
    assert result.drives == [("11:20", 0, "schedule")]


def test_delay_and_opened_window() -> None:
    row = window(typeUp="off", typeDown="off", triggerChange="off", autoDrive="off", driveAfterClose=False,
                 sunProtectStartDely="30", **SUN)  # fmt: skip
    result = run(row, ("11:20", put("win.A", "2")), ("11:25", put("win.A", "0")), states={"win.A": "0"})
    assert result.drives == [("11:55", 30, START), ("15:10", 100, END)]


def test_delay_of_the_heat_protection() -> None:
    row = delayed(**OUTSIDE, heatProtection=True, tempHeatProtection="30")
    events = [("10:00", put("t.o", 25)), ("13:00", put("t.o", 33)), ("14:00", put("t.o", 20))]
    result = run(row, *events, states={"t.o": 10})
    assert result.drives == [("10:30", 30, START), ("13:30", 0, HEAT), ("14:00", 100, END)]
    result = run({**row, "sunProtectStartDely": "0"}, *events, states={"t.o": 10})
    assert result.drives == [("10:00", 30, START), ("13:00", 0, HEAT), ("14:00", 100, END)]


def test_delay_does_not_open_a_closed_shutter() -> None:
    """The opening during the delay goes up first, the protection follows."""
    result = run(delayed(typeUp="living"), states={"dev.A": 0}, config={"W_shutterUpLivingMax": "11:20"})
    assert result.drives[0] == ("11:20", 100, "schedule")
    assert result.drives[1][1:] == (30, START)
