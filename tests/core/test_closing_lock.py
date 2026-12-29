"""closeLockEntity: something else is still open, so the automatic does not close the shutter."""

from __future__ import annotations

import random
from typing import Any

import pytest

from custom_components.shuttercontrol.core import reasons

from .test_rules import History, clock, random_day, violations
from .test_waiting_drives import ALARMS, ENABLED, QUIET
from .virtual import Day, day, move, press, put, shutter, switch, window

LOCK, FREE = put("b.lock", "on"), put("b.lock", "off")
OPEN = {"dev.A": 100, "b.lock": "on"}


def row(**settings: Any) -> dict[str, Any]:
    return shutter(**{"typeUp": "off", "closeLockEntity": "b.lock", **settings})


@pytest.mark.parametrize("down", ["living", "sunset", "goldenhour", "elevation", "lightsensor"])
def test_every_closing_is_locked_and_made_up_for(down: str) -> None:
    config = {"lightsensorUpDown": "lux"}
    common: dict[str, Any] = {"begin": "12:00", "end": "23:50", "config": config, "states": OPEN | {"lux": 1000}}
    dark = ("21:30", put("lux", 0))
    assert day(row(typeDown=down, elevation="5"), dark, **common).drives == []
    result = day(row(typeDown=down, elevation="5"), dark, ("23:30", FREE), **common)
    assert result.drives == [("23:30", 0, "lock_end")]
    assert result.row()["currentAction"] == "down"


def test_late_closing_and_intermediate_position() -> None:
    config = {"LateAllDown": True, "LateAllDownTime": "22:30", "betweenPositionTime": "22:00"}
    late = row(typeDown="off", LateDown=True)
    assert day(late, ("23:00", FREE), config=config, states=OPEN, end="23:30").drives == [("23:00", 0, "lock_end")]
    middle = row(betweenPosition=True, betweenPositionLevel="40")
    result = day(middle, ("21:45", FREE), begin="12:00", config=config, states=OPEN, end="23:30")
    assert [entry[:2] for entry in result.drives] == [("21:45", 40), ("22:00", 0)]
    result = day(middle, ("23:00", FREE), begin="12:00", config=config, states=OPEN, end="23:30")
    assert result.drives == [("23:00", 0, "lock_end")]


def test_unlocked_in_time_changes_nothing() -> None:
    result = day(row(), ("20:00", FREE), begin="12:00", states=OPEN, end="23:30")
    assert [entry[1:] for entry in result.drives] == [(0, "schedule")]


def test_the_opening_of_the_morning_is_newer() -> None:
    result = day(row(typeUp="living"), ("1 9:00", FREE), begin="12:00", states=OPEN, end="1 12:00")
    assert 0 not in [entry[1] for entry in result.drives]


def test_opening_sun_protection_and_buttons_are_not_locked() -> None:
    sun = {"type": "only direction", "direction": "180", "directionRange": "50", "heightDownSun": "30"}
    result = day(row(typeUp="living", typeDown="off", **sun), begin="2:00", states=OPEN | {"dev.A": 0}, end="14:00")
    assert [entry[1] for entry in result.drives] == [100, 30]
    result = day(row(), ("13:00", press("closeAll")), begin="12:00", states=OPEN, end="14:00")
    assert result.drives == [("13:00", 0, "button")]


@pytest.mark.parametrize("event", [press("openAll"), move("A", 60)])
def test_nothing_is_made_up_for_against_a_person(event: Any) -> None:
    result = day(row(), ("22:30", event), ("23:00", FREE), begin="12:00", states=OPEN, end="23:30")
    assert not [entry for entry in result.drives if entry[2] == "lock_end"]


def test_lock_and_open_window() -> None:
    """Both have to be free, in any order."""
    door = {**window(), "typeUp": "off", "closeLockEntity": "b.lock"}
    states = OPEN | {"win.A": "2"}
    for events in (
        (("22:30", put("win.A", "0")), ("23:00", FREE)), (("22:30", FREE), ("23:00", put("win.A", "0"))),
    ):  # fmt: skip
        result = day(door, *events, begin="12:00", states=states, end="23:30")
        assert [entry[:2] for entry in result.drives] == [("23:00", 0)]


def test_lock_after_the_closing_was_stored_for_the_window() -> None:
    door = {**window(), "typeUp": "off", "closeLockEntity": "b.lock"}
    result = day(
        door, ("22:20", LOCK), ("22:30", put("win.A", "0")), ("23:00", FREE), begin="12:00",
        states={"dev.A": 100, "win.A": "2", "b.lock": "off"}, end="23:30",
    )  # fmt: skip
    assert [entry[:2] for entry in result.drives] == [("23:00", 0)]


@pytest.mark.parametrize("alarm", ["b.wind", "b.rain", "b.fire"])
def test_end_of_an_alarm(alarm: str) -> None:
    """Opened by the alarm in the night, somebody went out in the meantime."""
    result = day(
        row(**ENABLED), ("22:30", put(alarm, True)), ("22:40", LOCK), ("22:50", put(alarm, False)), ("23:00", FREE),
        begin="12:00", states=QUIET | {"dev.A": 100, "b.lock": "off"}, config=ALARMS, end="23:30",
    )  # fmt: skip
    levels = [entry[:2] for entry in result.drives]
    if alarm == "b.fire":
        assert [entry for entry in levels if entry[0] == "22:50"] == []
    else:
        assert levels[-1] == ("23:00", 0)
        assert len(levels) == 3


def test_end_of_an_alarm_after_the_reset_of_the_night() -> None:
    result = day(
        row(**ENABLED), ("4:00", put("b.wind", True)), ("4:10", put("b.wind", False)), ("4:30", FREE),
        begin="2:00", states=QUIET | OPEN | {"dev.A": 0}, config=ALARMS, end="5:00",
    )  # fmt: skip
    assert [entry[:2] for entry in result.drives][1:] == [("04:30", 0)]


def test_a_closing_during_an_alarm() -> None:
    result = day(
        row(**ENABLED), ("20:30", put("b.wind", True)), ("22:50", put("b.wind", False)), ("23:00", FREE),
        begin="12:00", states=QUIET | OPEN, config=ALARMS, end="23:30",
    )  # fmt: skip
    assert result.level() == 0
    assert [entry[:2] for entry in result.drives if entry[1] == 0] == [("23:00", 0)]


@pytest.mark.parametrize("catch_up", [True, False])
def test_lock_and_pause(catch_up: bool) -> None:
    """The lock ends during a pause: closed at its end, but only if missed drives are made up for."""
    result = day(
        row(), ("22:00", switch("control.pause", True)), ("22:30", FREE), ("23:00", switch("control.pause", False)),
        begin="12:00", states=OPEN, config={"pauseCatchUp": catch_up}, end="23:30",
    )  # fmt: skip
    assert result.drives == ([("23:00", 0, "pause_end")] if catch_up else [])


def test_awnings_ignore_it() -> None:
    result = day(row(deviceType="awning", typeDown="living"), begin="12:00", states=OPEN, end="23:30")
    without = row(deviceType="awning", typeDown="living", closeLockEntity="")
    plain = day(without, begin="12:00", states=OPEN, end="23:30")
    assert result.drives == plain.drives


def lock_day(seed: int, *, entity: str, moving: bool) -> Day:
    rows, config, events, states = random_day(seed)
    rng = random.Random(seed + 77)
    for item in rows:
        item["closeLockEntity"] = entity
    if moving:
        events = events + [(clock(rng), put("b.lock", rng.choice(["on", "off"]))) for _ in range(6)]
    states = states | {"b.lock": rng.choice(["on", "off"]) if moving else "off"}
    return day(rows, *events, begin="2:00", end="1 23:30", states=states, config=config)


# drives that nobody has asked for at this moment
AUTOMATIC = {
    reasons.SCHEDULE, reasons.LIGHT_SENSOR, reasons.LATE_CLOSING, reasons.CATCH_UP, reasons.PAUSE_END,
    reasons.SLEEP_END, reasons.LOCK_END, reasons.MANUAL_END, reasons.WINDOW_CLOSED, reasons.ALARM_END,
}  # fmt: skip
WAITING = {reasons.WINDOW_CLOSED, reasons.ALARM_END}


@pytest.mark.parametrize("seed", range(120))
def test_no_automatic_closes_while_it_is_locked(seed: int) -> None:
    result = lock_day(seed, entity="b.lock", moving=True)
    history = History(result)
    # a button is the decision of a person, also when it had to wait for the window or the end of an alarm
    pressed = [ms for name in ("closeAll", "closeLiving") for ms, on in history.values.get(f"control.{name}", []) if on]
    for ms, name, level, reason in result.world.reasons:
        closes = level <= float(result.row(name)["heightDown"]) and level < history.at(f"dev.{name}.real", ms)
        if closes and reason in AUTOMATIC and history.at("b.lock", ms) == "on":
            assert reason in WAITING and any(moment < ms for moment in pressed), (result.time(ms), name, level, reason)
    assert not violations(result)


@pytest.mark.parametrize("seed", range(40))
def test_an_entity_that_never_locks_changes_nothing(seed: int) -> None:
    assert lock_day(seed, entity="b.lock", moving=False).drives == lock_day(seed, entity="", moving=False).drives
