"""Earliest closing of the areas, latest opening of the light sensor and neverRaiseOnClose."""

from __future__ import annotations

from typing import Any

import pytest

from custom_components.shuttercontrol.core.areas import expand_areas

from .test_waiting_drives import ALARMS, ENABLED, QUIET
from .virtual import NS, TIMES, Day, day, move, press, put, shutter, window

SATURDAY = "2024-06-15"
AREAS = ["Living", "Sleep", "Children"]


def down_time(result: Day, area: str = "Living") -> Any:
    return result.world.states[f"{NS}.info.downTime{area}"].val


def closing(area: str, *, kind: str, latest: str, earliest: str, date: str = "2024-06-10") -> Day:
    week = "WE" if date == SATURDAY else "W"
    config = {
        f"{area.lower()}Automatic": f"{area.lower()}{kind}",
        f"{week}_shutterDown{area}": latest,
        f"{week}_shutterDown{area}Min": earliest,
    }
    return day(shutter(typeUp="off", typeDown=area.lower()), begin="2:00", end="23:50", date=date, config=config)


@pytest.mark.parametrize("area", AREAS)
@pytest.mark.parametrize("date", ["2024-06-10", SATURDAY])
def test_earliest_closing(area: str, date: str) -> None:
    # golden hour: 21:02, sunset: 21:28
    for kind, latest, earliest, expected in (
        ("GoldenHour", "23:00", "", None),
        ("GoldenHour", "23:00", "21:15", "21:15"),
        ("GoldenHour", "23:00", "18:00", None),
        ("GoldenHour", "19:00", "18:00", "19:00"),
        ("GoldenHour", "21:00", "22:00", "21:00"),
        ("Time", "21:00", "", "21:00"),
        ("Time", "21:00", "20:00", "21:00"),
        ("Time", "21:00", "22:00", "21:00"),
    ):
        result = closing(area, kind=kind, latest=latest, earliest=earliest, date=date)
        time = expected or closing(area, kind=kind, latest=latest, earliest="", date=date).drives[0][0]
        assert result.drives == [(time, 0, "schedule")]
        assert down_time(result, area) == time


def test_earliest_closing_of_an_own_area() -> None:
    area = {"id": "area1", "name": "Office", "automatic": "GoldenHour", "driveDelayUp": 0, "triggerAuto": "",
            "schoolfree": False, **{f"{week}_shutterDown": "23:00" for week in ("W", "WE")},
            **{f"{week}_shutterUp{limit}": "07:00" for week in ("W", "WE") for limit in ("Min", "Max")}}  # fmt: skip
    for earliest, time in ((None, "21:02"), ("", "21:02"), ("21:15", "21:15"), ("23:30", "23:00")):
        config: dict[str, Any] = {"areas": [area if earliest is None else {**area, "W_shutterDownMin": earliest}]}
        expand_areas(config)
        result = day(shutter(typeUp="off", typeDown="area1"), begin="2:00", end="23:50", config=config)
        assert result.drives == [(time, 0, "schedule")]
        assert down_time(result, "Area1") == time


# ---- latest opening of the light sensor ------------------------------------------------------------------


LIGHT = {"lightsensorUpDown": "lux", "lightsensorUpMax": "08:30"}


def light(**settings: Any) -> dict[str, Any]:
    return shutter(**{"typeUp": "lightsensor", **settings})


def test_latest_opening() -> None:
    common: dict[str, Any] = {"begin": "20:00", "end": "1 12:00", "states": {"lux": 0}}
    assert day(light(), config=LIGHT, **common).drives[1:] == [("08:30", 100, "light_sensor")]
    assert day(light(), config=LIGHT | {"lightsensorUpMax": ""}, **common).drives[1:] == []
    # it is open already
    result = day(light(), ("1 7:30", put("lux", 1000)), config=LIGHT, **common)
    assert [entry[1:] for entry in result.drives] == [(0, "schedule"), (100, "light_sensor")]
    # other shutters do not care
    assert day(shutter(typeUp="off"), config=LIGHT, **common).drives[1:] == []


def test_latest_opening_and_a_shutter_that_was_moved() -> None:
    result = day(light(), ("1 7:00", move("A", 40)), begin="20:00", end="1 12:00", states={"lux": 0}, config=LIGHT)
    assert result.drives == [("21:00", 0, "schedule")]


def test_latest_opening_with_an_open_window() -> None:
    row = window(typeUp="lightsensor", triggerChange="off", autoDrive="off")
    events = [("1 5:00", put("win.A", "2")), ("1 9:00", put("win.A", "0"))]
    result = day(row, *events, begin="20:00", end="1 12:00", states={"lux": 0, "win.A": "0"}, config=LIGHT)
    assert result.drives[1:] == [("09:00", 100, "window_closed")]


def test_latest_opening_during_an_alarm() -> None:
    result = day(
        light(**ENABLED), ("1 6:00", put("b.wind", True)), ("1 9:00", put("b.wind", False)),
        begin="20:00", end="1 12:00", states=QUIET | {"lux": 0}, config=LIGHT | ALARMS,
    )  # fmt: skip
    assert result.drives[-1] == ("09:00", 100, "alarm_end")


# ---- neverRaiseOnClose -----------------------------------------------------------------------------------


def slit(**settings: Any) -> dict[str, Any]:
    """Closes to 20."""
    return shutter(**{"typeUp": "off", "heightDown": "20", "neverRaiseOnClose": True, **settings})


def test_a_closing_does_not_raise() -> None:
    result = day(slit(), begin="2:00", states={"dev.A": 0})
    assert result.drives == []
    assert result.row()["currentAction"] == "down"
    assert day(slit(neverRaiseOnClose=False), begin="2:00", states={"dev.A": 0}).drives == [("21:00", 20, "schedule")]
    assert day(slit(), begin="2:00").drives == [("21:00", 20, "schedule")]


def test_a_closing_does_not_raise_with_inverted_heights() -> None:
    row = slit(heightUp="0", heightDown="80")
    assert day(row, begin="2:00", states={"dev.A": 100}).drives == []
    assert day({**row, "neverRaiseOnClose": False}, begin="2:00", states={"dev.A": 100}).drives[0][1] == 80
    assert day(row, begin="2:00", states={"dev.A": 0}).drives == [("21:00", 80, "schedule")]


@pytest.mark.parametrize("down", ["sunset", "goldenhour", "lightsensor", "elevation", "sleep"])
def test_all_closings_do_not_raise(down: str) -> None:
    config = {"lightsensorUpDown": "lux"}
    for never, count in ((True, 0), (False, 1)):
        result = day(
            slit(typeDown=down, elevation="5", triggerDrive="0", neverRaiseOnClose=never), ("21:30", put("lux", 0)),
            begin="2:00", states={"dev.A": 0, "lux": 1000}, config=config,
        )  # fmt: skip
        assert len(result.drives) == count


def test_closed_after_the_window_when_the_intermediate_position_did_not_raise() -> None:
    """Held at 30 instead of 40 and ventilated with 50: the end of the intermediate time still closes it."""
    row = slit(
        triggerID="win.A", triggerState="0", triggerStateTilted="1", triggerDrive="50", triggerDriveTildet="50",
        triggerChange="upDown", autoDrive="upDown", useOpenWindowLevel=True, driveAfterClose=True,
        betweenPosition=True, betweenPositionLevel="40", heightDownSun="30", trigDelyUp="0", trigDelyDown="0",
    )  # fmt: skip
    result = day(
        row, ("13:00", move("A", 30)), ("23:00", put("win.A", "0")), begin="2:00",
        states={"dev.A": 100, "win.A": "2"}, config={"betweenPositionTime": "22:00"}, end="23:30",
    )  # fmt: skip
    assert result.level() == 20


def test_the_intermediate_position_does_not_raise() -> None:
    row = slit(heightDown="0", betweenPosition=True, betweenPositionLevel="40")
    config = {"betweenPositionTime": "22:00"}
    result = day(row, begin="2:00", states={"dev.A": 10}, config=config)
    assert result.drives == [("22:00", 0, "intermediate_position")]


def test_what_may_raise() -> None:
    # frost
    states = QUIET | {"dev.A": 0, "b.frost": True}
    result = day(slit(**ENABLED), begin="2:00", states=states, config=ALARMS | {"alarmFrostLevel": 25})
    assert result.drives == [("21:00", 25, "schedule")]
    # ventilation height
    row = window(typeUp="off", neverRaiseOnClose=True, useOpenWindowLevel=True, triggerDriveTildet="20")
    result = day(row, begin="2:00", states={"win.A": "1", "dev.A": 0})
    assert [entry[1:] for entry in result.drives] == [(20, "ventilation")]
    # a button is no automatic closing
    assert day(slit(), ("12:00", press("closeAll")), begin="2:00", end="13:00", states={"dev.A": 0}).drives == [
        ("12:00", 20, "button")
    ]


def test_the_position_before_the_alarm_counts() -> None:
    result = day(
        slit(**ENABLED), ("20:00", put("b.wind", True)), ("22:00", put("b.wind", False)),
        begin="2:00", states=QUIET | {"dev.A": 0}, config=ALARMS,
    )  # fmt: skip
    assert [entry[:2] for entry in result.drives] == [("20:00", 60), ("22:00", 0)]


def test_times_of_the_helper() -> None:
    assert TIMES["W_shutterDownLiving"] == "21:00"


def test_the_late_closing_does_not_raise() -> None:
    config = {"LateAllDown": True, "LateAllDownTime": "22:00"}
    row = slit(typeDown="off", LateDown=True)
    result = day(row, begin="2:00", states={"dev.A": 0}, config=config)
    assert result.drives == []
    assert result.row()["currentAction"] == "down"
    assert day(row, begin="2:00", config=config).drives == [("22:00", 20, "late_closing")]
