"""The position to return to: whatever was decided last applies after an alarm, a window or a restart."""

from __future__ import annotations

import random
import sys
from typing import Any

import pytest

from custom_components.shuttercontrol.core.after_alarm import (
    BUTTON,
    SCHEDULE,
    decide,
    may_start_sun_protection,
    save_position,
    wanted_position,
)  # fmt: skip
from custom_components.shuttercontrol.core.types import ShutterSettings

from .test_waiting_drives import ALARMS, CLOSED, ENABLED, QUIET
from .virtual import Day, World, day, move, press, put, restart, shutter, switch, window

WIND, CALM = put("b.wind", True), put("b.wind", False)
FROST, THAW = put("b.frost", True), put("b.frost", False)
FIRE, SAFE = put("b.fire", True), put("b.fire", False)
OPEN, TILTED, SHUT = (put("win.A", value) for value in ("2", "1", "0"))
SUN = {"type": "only outside temperature", "outsideTempSensor": "t.o", "tempOutside": "23", "heightDownSun": "30"}
HOT, COLD = put("t.o", 30), put("t.o", 10)


def run(row: dict[str, Any] | list[dict[str, Any]], *events: Any, **more: Any) -> Day:
    states = {**CLOSED, "t.o": 10, "b.pause": "off", "b.sleep": "off", **more.pop("states", {})}
    config = {**ALARMS, "driveDelayUpLiving": 0, **more.pop("config", {})}
    return day(row, *events, begin=more.pop("begin", "6:00"), states=states, config=config, **more)


def plain(name: str = "A", **settings: Any) -> dict[str, Any]:
    return shutter(name, **{**ENABLED, **settings})


def contact(**settings: Any) -> dict[str, Any]:
    return window(**{**ENABLED, **settings})


# ---- the rule itself ---------------------------------------------------------------------------------------


def state(**values: Any) -> ShutterSettings:
    fields = {
        "currentHeight": 100, "currentAction": "up", "triggerHeight": 100, "triggerAction": "up",
        "heightUp": "100", "alarmTriggerLevel": None, "alarmTriggerAction": None,
    }  # fmt: skip
    return ShutterSettings({**shutter(), **fields, **values})


def test_the_first_alarm_saves_and_the_second_does_not() -> None:
    row = state(currentHeight=0, currentAction="down")
    save_position(row, 0, after_close=False, fire=False)
    row.update(currentHeight=60, currentAction="wind1", triggerHeight=60, triggerAction="wind1")
    save_position(row, 60, after_close=False, fire=False)
    assert wanted_position(row) == (0, "down")


@pytest.mark.parametrize("height", [None, "", float("nan")])
@pytest.mark.parametrize("level", [0, 100, 45])
def test_a_new_shutter_that_was_never_moved_returns_to_where_it_was(height: Any, level: int) -> None:
    row = state(currentHeight=height, currentAction="", triggerHeight=None, triggerAction="")
    save_position(row, level, after_close=False, fire=False)
    assert wanted_position(row) == (level, "")
    assert (row["alarmTriggerLevel"], row["alarmTriggerAction"]) == (level, "")


def test_a_decision_before_the_turn_of_the_shutter_stays() -> None:
    row = state()
    decide(row, 0, "down", BUTTON)
    save_position(row, 100, after_close=False, fire=False)
    assert wanted_position(row) == (0, "down")
    assert row.after_alarm == BUTTON


def test_after_a_fire_the_shutter_stays_where_it_is() -> None:
    row = state(currentAction="fire", triggerAction="fire", alarmTriggerLevel=0, alarmTriggerAction="down")
    save_position(row, 100, after_close=False, fire=False)
    assert (row["alarmTriggerLevel"], row["alarmTriggerAction"]) == (100, "fire")


@pytest.mark.parametrize(
    ("action", "level", "expected"),
    [("up", 100, True), ("sunProtect", 30, True), ("down", 0, False), ("Manu_Mode", 100, False), ("up", 50, False)],
)
def test_sun_protection_during_an_alarm(action: str, level: int, expected: bool) -> None:
    row = state(currentAction="wind1")
    decide(row, level, action, SCHEDULE)
    assert may_start_sun_protection(row) is expected


# ---- decisions during an alarm -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("events", "level"),
    [
        ([("12:10", press("closeAll"))], 0),
        ([("12:10", press("sunProtect"))], 30),
        # closed before the alarm by a button
        ([("11:00", press("closeAll"))], 0),
        ([("11:00", move("A", 45))], 45),
        # right before the alarm
        ([("11:59:59", move("A", 45))], 45),
        ([("11:59:57", move("A", 45))], 45),
    ],
)
def test_the_sun_does_not_replace_the_decision_of_a_person(events: list[Any], level: int) -> None:
    result = run(plain(**SUN), *events, ("12:00", WIND), ("12:20", HOT), ("13:00", CALM), end="14:00")
    assert result.level() == level
    # and the end of the sun protection does not open the shutter
    result = run(
        plain(**SUN), ("10:00", HOT), *events, ("12:00", WIND), ("12:40", COLD), ("13:00", CALM), end="14:00"
    )
    assert result.level() == level


def test_the_sun_protection_still_starts_and_ends_during_an_alarm() -> None:
    result = run(plain(**SUN), ("12:00", WIND), ("12:20", HOT), ("13:00", CALM), end="14:00")
    assert result.drives[-1] == ("13:00", 30, "alarm_end")
    result = run(plain(**SUN), ("10:00", HOT), ("12:00", WIND), ("12:20", COLD), ("13:00", CALM), end="14:00")
    assert result.drives[-1] == ("13:00", 100, "alarm_end")


def test_the_closing_of_the_evening_wins_over_the_sun() -> None:
    row = plain(**SUN)
    result = run(row, ("20:50", WIND), ("21:10", HOT), ("21:30", CALM))
    assert result.drives[-1] == ("21:30", 0, "alarm_end")


@pytest.mark.parametrize(("button", "level"), [("closeAll", 0), ("sunProtect", 30)])
def test_a_button_before_the_other_shutters_had_their_turn(button: str, level: int) -> None:
    rows = [plain(name) for name in "ABC"]
    result = run(
        rows, ("12:00", WIND), ("12:00:05", press(button)), ("13:00", CALM), end="14:00",
        config={"driveDelayUpAstro": 10},
    )  # fmt: skip
    assert [result.level(name) for name in "ABC"] == [level] * 3


@pytest.mark.parametrize(("alarm", "end", "level"), [(WIND, CALM, 0), (FROST, THAW, 0)])
def test_a_closing_while_the_alarm_moves_one_after_the_other(alarm: Any, end: Any, level: int) -> None:
    rows = [plain(name) for name in "ABC"]
    result = run(rows, ("20:59:55", alarm), ("21:30", end), config={"driveDelayUpAstro": 10})
    assert [result.level(name) for name in "ABC"] == [level] * 3


def test_a_gust() -> None:
    rows = [plain(name) for name in "ABC"]
    events = ("21:10", WIND), ("21:20", CALM), ("21:20:15", WIND), ("21:30", CALM), ("22:00", WIND), ("22:00:08", CALM)
    result = run(rows, *events, config={"driveDelayUpAstro": 10})
    assert [result.level(name) for name in "ABC"] == [0] * 3
    # a shutter that was not moved by the alarm is not moved by its end
    assert [entry for entry in result.drives if entry[1] >= "22:00"] == [
        ("A", "22:00", 60, "alarm_wind"), ("A", "22:00", 0, "alarm_end")
    ]  # fmt: skip


def test_two_alarms_with_the_same_level() -> None:
    config = {"alarmWind2": "b.wind2", "alarmWind2Level": 60}
    result = run(
        plain(enableAlarmWind2=True), ("11:00", press("closeAll")), ("12:00", WIND), ("12:10", put("b.wind2", True)),
        ("12:20", CALM), ("12:30", put("b.wind2", False)), end="13:00", config=config, states={"b.wind2": False},
    )  # fmt: skip
    assert result.level() == 0


def test_a_slow_shutter_returns_after_the_alarm() -> None:
    """The positions on the way to the level of the alarm are no drives of a person."""
    result = run(
        plain(), ("11:00", press("closeAll")), ("12:00", WIND), ("13:00", CALM), end="14:00",
        device={"*": {"run": 30, "steps": 6}},
    )  # fmt: skip
    assert result.drives[-1] == ("13:00", 0, "alarm_end")


@pytest.mark.parametrize(("alarm", "end"), [(FIRE, SAFE), (WIND, CALM)])
@pytest.mark.parametrize("again", [False, True])
def test_a_button_during_an_alarm_survives_a_restart(alarm: Any, end: Any, again: bool) -> None:
    events = [("12:15", restart(down=5))] if again else []
    result = run(plain(), ("12:00", alarm), ("12:05", press("closeAll")), *events, ("13:00", end), end="14:00")
    assert result.drives[-1] == ("13:00", 0, "alarm_end")


def test_an_alarm_over_the_reset_of_the_night() -> None:
    result = run(plain(), ("23:00", WIND), ("1 3:00", CALM), begin="12:00", end="1 4:00")
    assert result.drives[-1] == ("03:00", 0, "alarm_end")


# ---- window -----------------------------------------------------------------------------------------------


def test_the_end_of_an_alarm_does_not_close_against_the_window() -> None:
    row = contact(typeDown="off", triggerDrive="50")
    result = run(row, ("11:00", press("openAll")), ("11:30", OPEN), ("12:00", WIND), ("13:00", CALM), end="14:00")
    assert result.drives == [("12:00", 60, "alarm_wind"), ("13:00", 100, "alarm_end")]


@pytest.mark.parametrize("change", ["off", "onlyUp", "onlyDown", "upDown"])
@pytest.mark.parametrize("value", [OPEN, TILTED])
@pytest.mark.parametrize("wind", ["20:50", "21:10"])
def test_a_closing_that_waits_for_the_window_survives_a_storm(change: str, value: Any, wind: str) -> None:
    result = run(
        contact(triggerChange=change), ("20:30", value), (wind, WIND), ("21:30", CALM), ("22:00", SHUT)
    )  # fmt: skip
    assert result.level() == 0
    if value is OPEN:
        # and not before the window is closed
        assert result.drives[-1] == ("22:00", 0, "window_closed")


def test_the_drive_back_waits_for_the_window() -> None:
    """The window is opened during the alarm, the shutter was closed before."""
    row = contact(triggerChange="off", driveAfterClose=False)
    result = run(row, ("21:30", WIND), ("21:40", OPEN), ("22:00", CALM), ("22:30", SHUT))
    assert result.drives[-1] == ("22:30", 0, "window_closed")
    # that is no closing of the automatic: also in a pause
    row = contact(triggerChange="upDown", autoDrive="off")
    pause = ("21:35", switch("control.pause", True))
    result = run(row, ("21:30", WIND), pause, ("21:40", OPEN), ("22:00", CALM), ("22:30", SHUT))
    assert result.drives[-1] == ("22:30", 0, "window_closed")
    assert ("22:00", 100, "alarm_end") not in result.drives


@pytest.mark.parametrize("action", ["closeAll", None])
def test_frost_while_the_window_is_open(action: str | None) -> None:
    """The level of the frost does not stay behind the window."""
    events = [("21:58", press(action))] if action else []
    for change in ("off", "onlyUp", "onlyDown", "upDown"):
        result = run(
            contact(triggerChange=change, typeDown="off" if action else "living", autoDrive="off"),
            ("20:52", OPEN), ("20:55", FROST), *events, ("22:05", THAW), ("22:08", SHUT),
        )  # fmt: skip
        assert result.drives[-1] == ("22:08", 0, "window_closed")


def test_the_end_of_the_frost_does_not_move_an_open_shutter() -> None:
    row = contact(typeUp="off", typeDown="off", triggerDrive="80")
    result = run(row, ("12:00", OPEN), ("12:10", FROST), ("12:30", THAW), end="14:00")
    assert result.drives == []


def test_a_button_behind_the_window_during_frost() -> None:
    row = contact(typeDown="off", autoDrive="off", triggerChange="off")
    result = run(
        row, ("12:00", OPEN), ("12:05", FROST), ("12:10", press("closeAll")), ("12:20", SHUT), ("13:00", THAW),
        end="14:00",
    )  # fmt: skip
    assert result.drives == [("12:20", 15, "window_closed"), ("13:00", 0, "alarm_end")]


@pytest.mark.parametrize(("first", "second", "level"), [(TILTED, OPEN, 100), (OPEN, TILTED, 50)])
def test_the_window_is_moved_again_during_the_delay(first: Any, second: Any, level: int) -> None:
    row = contact(trigDelyUp="60", typeUp="off")
    result = run(row, ("22:00", first), ("22:00:20", second), ("22:30", SHUT))
    assert result.drives == [
        ("21:00", 0, "schedule"), ("22:01", level, "window_open"), ("22:30", 0, "window_closed")
    ]  # fmt: skip


def test_opened_further_during_the_wait_for_the_ventilation_height() -> None:
    row = contact(triggerChange="off", useOpenWindowLevel=True, triggerDriveTildet="20")
    result = run(row, ("20:30", TILTED), ("21:00:20", OPEN))
    assert result.drives[-2:] == [("21:00", 0, "schedule"), ("21:01", 100, "ventilation")]


@pytest.mark.parametrize("night", ["22:00", "1 5:00"])
def test_a_blocked_opening_is_no_closing(night: str) -> None:
    """The window is closed after the opening time, the closed position of the night is over."""
    row = contact(driveAfterClose=False, autoDrive="off")
    result = run(row, (night, OPEN), ("1 8:00", SHUT), begin="12:00", end="1 10:00")
    assert result.level() == 100


@pytest.mark.parametrize("night", ["22:00", "1 5:00"])
def test_a_blocked_opening_by_the_light_sensor(night: str) -> None:
    row = contact(typeUp="lightsensor", autoDrive="off")
    result = run(
        row, (night, OPEN), ("1 7:00", put("lux", 9000)), ("1 8:00", SHUT), begin="12:00", end="1 10:00",
        states={"lux": 0}, config={"lightsensorUpDown": "lux", "lightsensorUp": 100, "lightsensorUpTime": "05:00"},
    )  # fmt: skip
    assert result.level() == 100


def test_an_opening_skipped_by_the_time_without_drives() -> None:
    row = contact(noGoTime="60")
    result = run(row, ("1 6:40", OPEN), ("1 7:20", SHUT), begin="12:00", end="1 10:00")
    assert result.level() == 100


@pytest.mark.parametrize(("extra", "level"), [({"betweenPosition": True, "betweenPositionLevel": "40"}, 40), ({}, 0)])
@pytest.mark.parametrize("change", ["off", "upDown"])
def test_the_sun_does_not_replace_a_closing_behind_the_window(extra: dict[str, Any], level: int, change: str) -> None:
    row = contact(**SUN, **extra, triggerChange=change)
    result = run(
        row, ("20:30", OPEN), ("21:05", HOT), ("21:30", SHUT), end="21:50", config={"betweenPositionTime": "22:00"}
    )
    assert result.drives[-1] == ("21:30", level, "window_closed")


@pytest.mark.parametrize("change", ["off", "onlyUp", "onlyDown", "upDown"])
@pytest.mark.parametrize("catch_up", [False, True])
@pytest.mark.parametrize("button", [False, True])
def test_a_closing_behind_the_window_survives_a_restart(change: str, catch_up: bool, button: bool) -> None:
    result = run(
        contact(triggerChange=change, typeDown="off" if button else "living"), ("20:30", OPEN),
        ("21:00", press("closeAll")), ("21:30", restart(down=5)), ("22:00", SHUT), config={"catchUp": catch_up},
    )  # fmt: skip
    assert result.drives[-1] == ("22:00", 0, "window_closed")


def test_a_shutter_that_was_never_moved() -> None:
    row = contact(triggerChange="onlyDown", typeUp="off", autoDrive="off")
    result = run(row, ("20:52", OPEN), ("21:08", SHUT), begin="12:00")
    assert result.drives == [("21:08", 0, "window_closed")]


def test_a_pause_that_begins_during_the_delay_of_the_window() -> None:
    row = contact(trigDelyDown="60", typeUp="off")
    result = run(
        row, ("21:15", OPEN), ("21:30:30", SHUT), ("21:31", switch("control.pause", True)),
        ("21:40", switch("control.pause", False)), config={"pauseCatchUp": True},
    )  # fmt: skip
    assert result.drives[-1] == ("21:40", 0, "pause_end")


@pytest.mark.parametrize("time", ["13:00:01", "13:00:05"])
def test_a_window_that_is_closed_right_after_a_drive_of_a_person(time: str) -> None:
    result = run(contact(autoDrive="off"), ("12:00", TILTED), ("13:00", move("A", 45)), (time, SHUT), end="14:00")
    assert result.level() == 45


def test_a_window_that_is_closed_in_a_pause() -> None:
    """The way back to the position of a person comes after the pause, if drives are made up for."""
    for catch_up, level in ((True, 0), (False, 100)):
        result = run(
            contact(), ("11:00", press("closeAll")), ("12:00", OPEN), ("12:10", switch("control.pause", True)),
            ("12:20", SHUT), ("12:30", switch("control.pause", False)), end="14:00", config={"pauseCatchUp": catch_up},
        )  # fmt: skip
        assert result.level() == level


@pytest.mark.parametrize("closed", ["21:30:01", "21:29:50"])
def test_a_window_that_is_closed_while_the_integration_is_down(closed: str) -> None:
    row = contact(trigDelyDown="45")
    result = run(row, ("20:30", OPEN), ("21:30", restart(down=5)), (closed, SHUT))
    assert result.drives[-1][1:] == (0, "window_closed")


# ---- intermediate position ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("row", "begin", "end"),
    [
        (plain(), ("21:30", WIND), ("22:30", CALM)), (plain(), ("20:30", WIND), ("22:30", CALM)),
        (plain(), ("20:30", FROST), ("22:30", THAW)), (plain(), ("21:35", FROST), ("22:30", THAW)),
        (contact(), ("21:30", OPEN), ("22:30", SHUT)), (contact(), ("20:30", OPEN), ("22:30", SHUT)),
    ],
)  # fmt: skip
def test_the_intermediate_position_is_over(row: Any, begin: Any, end: Any) -> None:
    row = {**row, "betweenPosition": True, "betweenPositionLevel": "40"}
    assert run(row, begin, end, config={"betweenPositionTime": "22:00"}).level() == 0


# ---- manual mode, pause, disabled ----------------------------------------------------------------------------


@pytest.mark.parametrize("type_up", ["off", "manual-only"])
def test_the_end_of_the_manual_mode_with_one_direction(type_up: str) -> None:
    row = plain(typeUp=type_up, manualEnd="60")
    result = run(row, ("1 8:00", move("A", 50)), begin="12:00", end="1 14:00")
    assert result.drives == [("21:00", 0, "schedule")]
    assert result.row()["currentAction"] == "none"


def test_a_disabled_shutter_is_not_moved() -> None:
    result = run(plain(enabled=False, manualEnd="60"), ("12:00", move("A", 50)))
    assert result.drives == []


@pytest.mark.parametrize("catch_up", [False, True])
def test_moved_in_a_pause_before_the_closing(catch_up: bool) -> None:
    rows = [plain(name, pauseEntity="b.pause") for name in "AB"]
    result = run(
        rows, ("20:00", put("b.pause", "on")), ("20:30", move("B", 50)), ("21:30", put("b.pause", "off")),
        config={"pauseCatchUp": True, "catchUp": catch_up, "driveDelayUpLiving": 10},
    )  # fmt: skip
    assert [result.level(name) for name in "AB"] == [0, 50]


def test_the_manual_mode_of_a_drive_during_the_restart_ends() -> None:
    row = plain(manualEnd="60", typeUp="living")
    result = run(
        row, ("20:30", restart(down=2400)), ("20:40", put("dev.A", 50)), config={"catchUp": True}
    )
    assert result.drives[-1] == ("22:10", 0, "manual_end")


@pytest.mark.parametrize("beside", [-4, -1, 4])
def test_a_shutter_that_stops_beside_its_target_does_not_drive_for_ever(beside: int) -> None:
    row = plain(manualEnd="30", manualHoldsDown=True, heightUp="80", heightDown="10")
    result = run(row, begin="6:00", device={"*": {"off": beside}})
    assert result.drives == [("07:00", 80, "schedule"), ("21:00", 10, "schedule")]


@pytest.mark.parametrize("beside", [-15, 12])
def test_a_shutter_that_always_misses_its_target(beside: int) -> None:
    row = plain(manualEnd="30", heightUp="80", heightDown="20")
    result = run(row, begin="6:00", device={"*": {"off": beside}})
    # tried again, but not every half an hour
    assert len(result.drives) <= 6


@pytest.mark.parametrize("wait", [10, 25, 70, 110])
def test_a_person_shortly_after_a_drive(wait: int) -> None:
    """Recognised at once, not only when the shutter could not travel any more."""
    minute, second = divmod(wait, 60)
    row = plain(manualHoldsDown=True, typeDown="sleep")
    result = run(row, ("12:00", press("openAll")), ("20:59", press("sunProtect")),
                 (f"20:59:{second:02d}" if not minute else f"21:00:{second:02d}", move("A", 60)),
                 config={"W_shutterDownSleep": "21:05"})  # fmt: skip
    assert result.level() == 60


# ---- random disturbances -------------------------------------------------------------------------------------


def disturbances(rng: random.Random, first: int, last: int) -> list[Any]:
    """Alarms, pauses and the window begin at any time and are over at the end."""
    kinds = {
        "wind": (WIND, CALM), "frost": (FROST, THAW), "rain": (put("b.rain", True), put("b.rain", False)),
        "tilted": (TILTED, SHUT), "open": (OPEN, SHUT),
        "pause": (put("b.pause", "on"), put("b.pause", "off")),
    }  # fmt: skip
    chosen = rng.sample(sorted(kinds), rng.choice([1, 2, 3]))
    if "open" in chosen and "tilted" in chosen:
        chosen.remove("open")
    events = []
    for kind in chosen:
        begin = rng.randrange(first, last - 60)
        end = rng.randrange(begin + 20, last)
        for second, event in zip((begin, end), kinds[kind], strict=True):
            events.append((f"{second // 3600}:{second % 3600 // 60:02d}:{second % 60:02d}", event))
    if rng.random() < 0.3:
        second = rng.randrange(first, last)
        events.append((f"{second // 3600}:{second % 3600 // 60:02d}:{second % 60:02d}", restart(down=2)))
    return events


def random_contact(rng: random.Random) -> dict[str, Any]:
    return contact(
        triggerChange=rng.choice(["off", "onlyDown", "upDown"]), autoDrive=rng.choice(["off", "onlyUp", "upDown"]),
        triggerDrive=rng.choice(["50", "100"]), useOpenWindowLevel=rng.random() < 0.4,
        trigDelyUp=rng.choice(["0", "45"]), trigDelyDown=rng.choice(["0", "45"]), pauseEntity="b.pause",
        neverRaiseOnClose=rng.random() < 0.3, **(SUN if rng.random() < 0.4 else {}),
    )  # fmt: skip


@pytest.mark.parametrize("seed", range(60))
def test_a_closing_is_never_lost(seed: int) -> None:
    rng = random.Random(seed)
    row, events = random_contact(rng), disturbances(rng, 20 * 3600 + 1800, 22 * 3600)
    result = run(row, *events, begin="12:00", config={"pauseCatchUp": True, "catchUp": rng.random() < 0.5})
    assert result.level() == 0, (row, events, result.drives)


@pytest.mark.parametrize("seed", range(60))
def test_the_decision_of_a_person_is_never_lost(seed: int) -> None:
    rng = random.Random(seed)
    row = random_contact(rng)
    events = [("12:00", press("openAll"))]
    decided = rng.choice([("closeAll", 0), ("sunProtect", 30), None])
    # moved by hand: the pause is left out, nothing returns the shutter after a pause unless the schedule wants to
    disturbing = disturbances(rng, 13 * 3600 - 900, 15 * 3600)
    if decided is None:
        disturbing = [(time, event) for time, event in disturbing if "b.pause" not in str(event)]
    expected = decided[1] if decided else 45
    result = run(row, *events, ("13:00", press(decided[0]) if decided else move("A", 45)), *disturbing, begin="8:00",
                 end="16:00", config={"pauseCatchUp": True})  # fmt: skip
    assert result.level() == expected, (row, disturbing, result.drives)


def test_nothing_happens_without_a_cause() -> None:
    row = plain(manualEnd="30", manualHoldsUp=True, manualHoldsDown=True)
    result = run(row, states=QUIET)
    assert result.drives == [("21:00", 0, "schedule")]


# ---- who has moved the shutter --------------------------------------------------------------------------------


@pytest.fixture
def told(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """Movements by a person the host is told about. ("panel", level) as a move is a command of the panel."""
    calls: list[int] = []
    external = World.external

    def with_panel(self: World, event: dict[str, Any]) -> None:
        if "panel" in event:
            level = event["panel"]
            self.adapter.on_person_drive("dev.A", level)
            event = move("A", level)
        elif "stop" in event:
            self.adapter.on_person_drive("dev.A")
            event = put("dev.A", event["stop"])
        external(self, event)

    monkeypatch.setattr(World, "external", with_panel)
    host = sys.modules[World.__module__].VirtualHost
    monkeypatch.setattr(host, "on_person_moved", lambda self, row: calls.append(self.now_ms()))
    return calls


def test_the_host_is_told_once(told: list[int]) -> None:
    device = {"*": {"run": 30, "steps": 6}}
    run(plain(), ("12:00", move("A", 40)), end="13:00", device=device)
    assert len(told) == 1
    # neither about drives of the automatic nor about commands in the panel
    told.clear()
    run(plain(), ("12:00", {"panel": 40}), ("14:00", press("closeAll")), device=device)
    run(plain(), ("12:00", press("closeAll")), ("12:00:10", {"stop": 60}), end="13:00",
        device={"*": {"run": 30}})  # fmt: skip
    assert told == []


@pytest.mark.parametrize("gap", [10, 40, 90, 130])
def test_the_host_is_told_about_a_remote_control_after_the_panel(told: list[int], gap: int) -> None:
    time = f"12:{gap // 60:02d}:{gap % 60:02d}"
    run(plain(), ("12:00", {"panel": 50}), (time, move("A", 20)), end="13:00", device={"*": {"run": 5}})
    assert len(told) == 1


@pytest.mark.parametrize("event", [move("A", 50), {"panel": 50}, {"stop": 70}])
@pytest.mark.parametrize("second", [8, 30, 90])
def test_the_manual_mode_holds_right_after_a_drive(told: list[int], event: Any, second: int) -> None:
    """Holds against the closing two minutes later and ends after the time that is set."""
    row = plain(manualHoldsDown=True, manualEnd="60", typeDown="sleep")
    start = 21 * 3600 + second
    time = f"{start // 3600}:{start % 3600 // 60:02d}:{start % 60:02d}"
    result = run(
        row, ("20:00", press("closeAll")), ("21:00", press("openAll")), (time, event), end="23:00",
        device={"*": {"run": 4}}, config={"W_shutterDownSleep": "21:03", "WE_shutterDownSleep": "21:03"},
    )  # fmt: skip
    drives = [entry for entry in result.drives if entry[0] > "21:00"]
    assert len(drives) == 1
    assert drives[0][1:] == (0, "manual_end")
    assert "22:00" <= drives[0][0] <= "22:02"


# ---- fire alarm that is not enabled for the shutter -------------------------------------------------------------

RAIN, DRY = put("b.rain", True), put("b.rain", False)
OWN_ALARMS = {
    "wind1": (WIND, CALM, 60, "alarm_wind"),
    "wind2": (put("b.wind2", True), put("b.wind2", False), 70, "alarm_wind"),
    "rain": (RAIN, DRY, 50, "alarm_rain"),
    "frost": (FROST, THAW, 15, "alarm_frost"),
}
LEVELS = {"alarmWind1Level": 60, "alarmWind2": "b.wind2", "alarmWind2Level": 70, "alarmRainLevel": 50}
OPENED = ("10:00", press("openAll"))
# begin and end of the own alarm, begin and end of the fire alarm
ORDERS = [
    ("12:00", "13:00", "14:00", "15:00"),
    ("12:00", "14:00", "13:00", "15:00"),
    ("12:00", "15:00", "13:00", "14:00"),
    ("13:00", "14:00", "12:00", "15:00"),
    ("13:00", "15:00", "12:00", "14:00"),
    ("14:00", "15:00", "12:00", "13:00"),
    ("12:00", "14:00", "12:00", "14:00"),
]


def foreign(own: str, **settings: Any) -> dict[str, Any]:
    none = {key: False for key in ENABLED}
    names = {"wind1": "Wind1", "wind2": "Wind2", "rain": "Rain", "frost": "Frost"}
    return plain(**{**none, "typeUp": "off", "typeDown": "off", f"enableAlarm{names[own]}": True, **settings})


@pytest.mark.parametrize("order", ORDERS)
@pytest.mark.parametrize("own", OWN_ALARMS)
@pytest.mark.parametrize("before", [0, 100, 45])
def test_a_foreign_fire_alarm_does_not_change_the_own_alarm(own: str, order: Any, before: int) -> None:
    on, off, level, reason = OWN_ALARMS[own]
    begin, end, fire, safe = order
    events = [("10:00", press("closeAll" if before == 0 else "openAll"))]
    if before == 45:
        events.append(("10:30", move("A", 45)))
    own_only = [*events, (begin, on), (end, off)]
    expected = run(foreign(own), *own_only, end="18:00", config=LEVELS, states={"b.wind2": False})
    result = run(foreign(own), *own_only, (fire, FIRE), (safe, SAFE), end="18:00", config=LEVELS,
                 states={"b.wind2": False})  # fmt: skip
    assert result.drives == expected.drives
    assert result.level() == before
    if own != "frost" or before == 0:
        assert (begin, level, reason) in result.drives
        assert result.drives[-1] == (end, before, "alarm_end")


@pytest.mark.parametrize("order", ORDERS)
@pytest.mark.parametrize("own", ["wind1", "wind2", "rain"])
def test_nothing_is_lost_in_the_own_and_a_foreign_fire_alarm(own: str, order: Any) -> None:
    """A closing of the schedule and the sun protection come due in every phase."""
    on, off, _, _ = OWN_ALARMS[own]
    begin, end, fire, safe = order
    for closing in ("12:30", "13:30", "14:30"):
        times = {f"{week}_shutterDownLiving": closing for week in ("W", "WE")}
        result = run(foreign(own, typeDown="living"), OPENED, (begin, on), (end, off), (fire, FIRE), (safe, SAFE),
                     end="18:00", config={**LEVELS, **times}, states={"b.wind2": False})  # fmt: skip
        assert result.drives[-1] == ((closing, 0, "schedule") if closing > end else (end, 0, "alarm_end"))
        assert result.level() == 0
    for hot in ("12:30", "13:30", "14:30"):
        result = run(foreign(own, **SUN), OPENED, (begin, on), (end, off), (fire, FIRE), (safe, SAFE), (hot, HOT),
                     end="17:00", config=LEVELS, states={"b.wind2": False})  # fmt: skip
        assert result.level() == 30


@pytest.mark.parametrize("order", ORDERS)
@pytest.mark.parametrize("button", ["closeAll", "sunProtect"])
def test_a_closing_button_stays_blocked_in_a_foreign_fire_alarm(order: Any, button: str) -> None:
    begin, end, fire, safe = order
    result = run(
        foreign("wind1"), OPENED, (begin, WIND), (end, CALM), (fire, FIRE), (safe, SAFE), (f"{fire}:30", press(button)),
        end="18:00", config=LEVELS,
    )  # fmt: skip
    assert result.level() == 100
    assert [entry[2] for entry in result.drives] == ["alarm_wind", "alarm_end"]


@pytest.mark.parametrize("order", ORDERS)
def test_an_enabled_fire_alarm_still_comes_first(order: Any) -> None:
    begin, end, fire, safe = order
    row = foreign("wind1", enableAlarmFire=True)
    result = run(row, OPENED, (begin, WIND), (end, CALM), (fire, FIRE), (safe, SAFE), end="18:00", config=LEVELS)
    during = [entry for entry in result.drives if fire < entry[0] < safe]
    assert during == []


def test_two_own_alarms_and_a_foreign_fire_alarm() -> None:
    row = foreign("wind1", enableAlarmRain=True, enableAlarmFrost=True)
    result = run(
        row, ("10:00", press("closeAll")), ("12:00", FIRE), ("12:10", WIND), ("12:20", RAIN), ("12:30", DRY),
        ("12:40", FROST), ("12:50", CALM), ("13:00", THAW), ("14:00", SAFE), end="18:00", config=LEVELS,
    )  # fmt: skip
    assert result.drives == [
        ("10:00", 0, "button"), ("12:10", 60, "alarm_wind"), ("12:20", 50, "alarm_rain"), ("12:30", 60, "alarm_wind"),
        ("12:50", 15, "alarm_frost"), ("13:00", 0, "alarm_end"),
    ]  # fmt: skip
