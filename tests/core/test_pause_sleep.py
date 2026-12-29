"""Pause of the automatic and sleeping persons."""

from __future__ import annotations

from typing import Any

import pytest

from .test_waiting_drives import ALARMS, ENABLED, QUIET
from .virtual import day, move, press, put, shutter, switch, window

NIGHT = {"dev.A": 0}
CATCH_UP = {"pauseCatchUp": True}
PAUSE = switch("control.pause", True)
GO_ON = switch("control.pause", False)
SUN = {"type": "only direction", "direction": "180", "directionRange": "50", "heightDownSun": "30"}
ASTRO = [("living", "living"), ("sunrise", "sunset"), ("goldenhour End", "goldenhour")]
PLACES = {
    "own switch": ({}, {}, {"control.pause": True}),
    "switch of the shutter": ({}, {}, {"shutters.pause.A": True}),
    "entity": ({}, {"pauseEntity": "b.p"}, {"b.p": "on"}),
    "entity of the shutter": ({"pauseEntity": "b.p"}, {}, {"b.p": "on"}),
}


# ---- pause -----------------------------------------------------------------------------------------------


@pytest.mark.parametrize("place", PLACES)
@pytest.mark.parametrize(("up", "down"), ASTRO)
def test_pause_blocks_the_schedule(place: str, up: str, down: str) -> None:
    row, config, states = PLACES[place]
    common: dict[str, Any] = {"begin": "2:00", "end": "23:30"}
    paused = day(shutter(typeUp=up, typeDown=down, **row), states=NIGHT | states, config=config, **common)
    assert paused.drives == []
    running = day(shutter(typeUp=up, typeDown=down, **row), states=NIGHT, config=config, **common)
    assert [entry[1] for entry in running.drives] == [100, 0]


def test_pause_of_one_shutter() -> None:
    result = day(
        [shutter("A"), shutter("B")], begin="2:00", end="9:00", states=NIGHT | {"dev.B": 0, "shutters.pause.A": True}
    )
    assert result.drives == [("B", "07:00", 100, "schedule")]


def test_a_pause_entity_that_is_unavailable_keeps_its_value() -> None:
    row = shutter(pauseEntity="b.p")
    result = day(row, ("6:00", put("b.p", "unavailable")), begin="2:00", end="9:00", states=NIGHT | {"b.p": "on"})
    assert result.drives == []
    result = day(row, begin="2:00", end="9:00", states=NIGHT | {"b.p": "unavailable"})
    assert result.drives == [("07:00", 100, "schedule")]


def test_pause_blocks_late_closing_and_intermediate_position() -> None:
    config = {"LateAllDown": True, "LateAllDownTime": "22:00", "betweenPositionTime": "21:30"}
    row = shutter(LateDown=True, betweenPosition=True, betweenPositionLevel="40", typeUp="off")
    result = day(row, begin="2:00", config=config)
    # the late closing always sends its command
    assert [entry[1:] for entry in result.drives] == [
        (40, "schedule"), (0, "intermediate_position"), (0, "late_closing")
    ]  # fmt: skip
    result = day(row, ("21:10", PAUSE), begin="2:00", config=config)
    assert result.drives == [("21:00", 40, "schedule")]


def test_pause_blocks_the_light_sensor() -> None:
    config = {"lightsensorUpDown": "lux", "lightsensorUpMax": "08:30"}
    row = shutter(typeUp="lightsensor", typeDown="lightsensor")
    events = [("7:30", put("lux", 1000)), ("21:30", put("lux", 0))]
    states = NIGHT | {"lux": 0}
    result = day(row, *events, begin="2:00", states=states, config=config)
    assert [entry[1:] for entry in result.drives] == [(100, "light_sensor"), (0, "light_sensor")]
    result = day(row, *events, begin="2:00", states=states | {"control.pause": True}, config=config)
    assert result.drives == []


def test_pause_blocks_the_elevation() -> None:
    row = shutter(typeUp="off", typeDown="elevation", elevation="5")
    assert [entry[1:] for entry in day(row, begin="2:00").drives] == [(0, "elevation")]
    assert day(row, begin="2:00", states={"control.pause": True}).drives == []


def test_pause_blocks_the_window() -> None:
    row = window(typeUp="off", typeDown="off")
    events = [("12:00", put("win.A", "2")), ("13:00", put("win.A", "0"))]
    result = day(row, *events, begin="2:00", states=NIGHT | {"win.A": "0", "control.pause": True})
    assert result.drives == []


def test_pause_lets_buttons_and_persons_drive() -> None:
    result = day(
        shutter(), ("12:00", press("closeAll")), ("13:00", press("openAll")), ("14:00", move("A", 40)),
        begin="2:00", states={"control.pause": True},
    )  # fmt: skip
    assert [entry[1:] for entry in result.drives] == [(0, "button"), (100, "button")]
    assert result.level() == 40


@pytest.mark.parametrize("alarm", ["b.wind", "b.rain"])
def test_alarms_during_a_pause(alarm: str) -> None:
    result = day(
        shutter(typeUp="off", **ENABLED), ("12:00", PAUSE), ("12:10", put(alarm, True)), ("22:00", put(alarm, False)),
        begin="2:00", states=QUIET | {"dev.A": 40}, config=ALARMS,
    )  # fmt: skip
    # the closing at 21:00 is in the pause, so the shutter goes back to its position before the alarm
    assert [entry[:2] for entry in result.drives] == [("12:10", 60), ("22:00", 40)]


@pytest.mark.parametrize("catch_up", [False, True])
def test_end_of_the_pause(catch_up: bool) -> None:
    result = day(
        shutter(), ("6:30", PAUSE), ("8:00", GO_ON), begin="2:00", states=NIGHT, config={"pauseCatchUp": catch_up}
    )
    assert result.drives == ([("08:00", 100, "pause_end")] if catch_up else []) + (
        [("21:00", 0, "schedule")] if catch_up else []
    )


def test_end_of_the_pause_takes_the_last_drive() -> None:
    result = day(shutter(), ("6:30", PAUSE), ("22:00", GO_ON), begin="2:00", config=CATCH_UP, states={"dev.A": 50})
    assert result.drives == [("22:00", 0, "pause_end")]


def test_end_of_the_pause_with_nothing_missed() -> None:
    result = day(shutter(), ("8:00", PAUSE), ("20:00", GO_ON), begin="2:00", states=NIGHT, config=CATCH_UP)
    assert result.drives == [("07:00", 100, "schedule"), ("21:00", 0, "schedule")]


@pytest.mark.parametrize("time", ["6:40", "7:30"])
def test_a_person_moved_the_shutter_during_the_pause(time: str) -> None:
    for event in (move("A", 40), press("sunProtect")):
        result = day(
            shutter(heightDownSun="40"), ("6:30", PAUSE), (time, event), ("8:00", GO_ON),
            begin="2:00", end="9:00", states=NIGHT, config=CATCH_UP,
        )  # fmt: skip
        assert "pause_end" not in [entry[2] for entry in result.drives]
        assert result.level() == 40


def test_end_of_the_pause_with_an_open_window() -> None:
    """The lock-out is still there, the drive follows when the window is closed."""
    result = day(
        window(triggerChange="off"), ("20:00", put("win.A", "2")), ("20:30", PAUSE), ("22:00", GO_ON),
        ("22:30", put("win.A", "0")), begin="2:00", states={"win.A": "0"}, config=CATCH_UP,
    )  # fmt: skip
    assert result.drives == [("22:30", 0, "window_closed")]


def test_end_of_the_pause_during_an_alarm() -> None:
    result = day(
        shutter(typeUp="off", **ENABLED), ("20:30", PAUSE), ("20:40", put("b.wind", True)), ("22:00", GO_ON),
        ("22:30", put("b.wind", False)), begin="2:00", states=QUIET, config=ALARMS | CATCH_UP,
    )  # fmt: skip
    assert result.drives == [("20:40", 60, "alarm_wind"), ("22:30", 0, "alarm_end")]


@pytest.mark.parametrize("catch_up", [False, True])
def test_sun_protection_and_pause(catch_up: bool) -> None:
    row = shutter(typeUp="off", typeDown="off", **SUN)
    config = {"pauseCatchUp": catch_up}
    # starts after the pause
    result = day(row, ("10:00", PAUSE), ("13:00", GO_ON), begin="2:00", config=config)
    assert result.drives == [("13:00", 30, "sun_protection_start"), ("15:10", 100, "sun_protection_end")]
    # and ends after it
    result = day(row, ("13:00", PAUSE), ("18:00", GO_ON), begin="2:00", config=config)
    assert result.drives == [("11:05", 30, "sun_protection_start"), ("18:00", 100, "sun_protection_end")]


def test_sun_protection_that_ended_by_the_elevation_during_the_pause() -> None:
    row = shutter(typeUp="off", typeDown="off", **SUN | {"directionRange": "170"})
    result = day(row, ("16:00", PAUSE), ("22:20", GO_ON), begin="2:00")
    assert result.drives == [("06:10", 30, "sun_protection_start"), ("22:20", 100, "sun_protection_end")]


def test_end_of_the_pause_with_sun() -> None:
    """The opening was missed and the sun protection applies: directly to its height."""
    result = day(
        shutter(**SUN), ("6:10", PAUSE), ("13:00", GO_ON), begin="2:00", end="16:00", states=NIGHT, config=CATCH_UP
    )
    assert result.drives == [("13:00", 30, "pause_end"), ("15:10", 100, "sun_protection_end")]


def test_a_pause_while_the_shutters_drive_one_after_the_other() -> None:
    rows = [shutter(name, typeUp="off") for name in "ABC"]
    events = [("21:00:05", PAUSE), ("21:30", GO_ON)]
    result = day(rows, *events, begin="2:00")
    assert [entry[:3] for entry in result.drives] == [("A", "21:00", 0)]
    result = day(rows, *events, begin="2:00", config=CATCH_UP)
    assert [entry[:2] for entry in result.drives] == [("A", "21:00"), ("B", "21:30"), ("C", "21:30")]


# ---- sleep -----------------------------------------------------------------------------------------------


def sleeper(**settings: Any) -> dict[str, Any]:
    return shutter(sleepEntity="b.s", **settings)


SLEEPS = NIGHT | {"b.s": "on"}


@pytest.mark.parametrize(("up", "_down"), ASTRO)
def test_nobody_is_woken_up(up: str, _down: str) -> None:
    row = sleeper(typeUp=up)
    result = day(row, ("10:00", put("b.s", "off")), begin="2:00", end="11:00", states=SLEEPS)
    assert result.drives == [("10:00", 100, "sleep_end")]
    assert day(row, begin="2:00", end="11:00", states=SLEEPS).drives == []


def test_getting_up_early_does_nothing() -> None:
    result = day(sleeper(), ("6:00", put("b.s", "off")), begin="2:00", end="6:50", states=SLEEPS)
    assert result.drives == []
    result = day(sleeper(), ("6:00", put("b.s", "off")), begin="2:00", end="8:00", states=SLEEPS)
    assert result.drives == [("07:00", 100, "schedule")]


def test_a_closing_after_the_missed_opening_counts() -> None:
    result = day(sleeper(), ("22:00", put("b.s", "off")), begin="2:00", states=SLEEPS)
    assert result.drives == []


def test_closing_while_somebody_sleeps() -> None:
    result = day(sleeper(typeUp="off"), begin="2:00", states={"b.s": "on"})
    assert result.drives == [("21:00", 0, "schedule")]


def test_sleep_entity_without_a_value() -> None:
    result = day(sleeper(), ("5:00", put("b.s", "unknown")), begin="2:00", end="9:00", states=SLEEPS)
    assert result.drives == []
    result = day(sleeper(), begin="2:00", end="9:00", states=NIGHT | {"b.s": "unavailable"})
    assert result.drives == [("07:00", 100, "schedule")]


def test_after_waking_up_the_sun_protection_applies() -> None:
    result = day(sleeper(**SUN), ("12:00", put("b.s", "off")), begin="2:00", end="16:00", states=SLEEPS)
    assert result.drives == [("12:00", 30, "sleep_end"), ("15:10", 100, "sun_protection_end")]


def test_the_sun_protection_does_not_wake_up() -> None:
    result = day(
        sleeper(typeUp="off", typeDown="off", **SUN), ("18:00", put("b.s", "off")), begin="2:00", states={"b.s": "on"}
    )
    assert result.drives == [("11:05", 30, "sun_protection_start"), ("18:00", 100, "sun_protection_end")]


def test_the_light_sensor_does_not_wake_up() -> None:
    row = sleeper(typeUp="lightsensor")
    config = {"lightsensorUpDown": "lux", "lightsensorUpMax": "08:30"}
    result = day(
        row, ("7:30", put("lux", 1000)), ("10:00", put("b.s", "off")),
        begin="2:00", end="11:00", states=SLEEPS | {"lux": 0}, config=config,
    )  # fmt: skip
    assert [entry[:2] for entry in result.drives] == [("10:00", 100)]


def test_a_closed_window_does_not_wake_up() -> None:
    row = window(sleepEntity="b.s", triggerChange="off", autoDrive="off")
    events = [("5:00", put("win.A", "2")), ("8:00", put("win.A", "0")), ("9:00", put("b.s", "off"))]
    result = day(row, *events, begin="2:00", end="10:00", states=SLEEPS | {"win.A": "0"})
    assert result.drives == [("09:00", 100, "sleep_end")]


def test_window_buttons_and_alarms_work_while_somebody_sleeps() -> None:
    row = window(sleepEntity="b.s", typeUp="off", typeDown="off", **ENABLED)
    states = SLEEPS | QUIET | {"win.A": "0"}
    for event, reason in (
        (put("win.A", "2"), "window_open"), (press("openAll"), "button"), (put("b.fire", True), "alarm_fire")
    ):  # fmt: skip
        result = day(row, ("12:00", event), begin="2:00", end="13:00", states=states, config=ALARMS)
        assert result.drives == [("12:00", 100, reason)]


def test_somebody_opened_the_shutter_by_hand_while_the_other_one_slept() -> None:
    result = day(
        sleeper(), ("8:00", move("A", 50)), ("10:00", put("b.s", "off")), begin="2:00", end="11:00", states=SLEEPS
    )
    assert result.level() == 50


# ---- both ------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("first", ["pause", "sleep"])
def test_pause_and_sleep(first: str) -> None:
    """The opening follows when both have ended."""
    ends = {"pause": GO_ON, "sleep": put("b.s", "off")}
    second = "sleep" if first == "pause" else "pause"
    result = day(
        sleeper(), ("6:00", PAUSE), ("8:00", ends[first]), ("9:00", ends[second]),
        begin="2:00", end="10:00", states=SLEEPS, config=CATCH_UP,
    )  # fmt: skip
    assert result.drives == [("09:00", 100, f"{second}_end")]
