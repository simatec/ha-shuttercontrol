"""A drive that was decided earlier must not override what happened in the meantime, alarms and lock-out come first."""

from __future__ import annotations

from typing import Any

import pytest

from .virtual import day, move, press, put, restart, shutter, switch, window

ALARMS = {
    "alarmFire": "b.fire", "alarmFireLevel": 100, "alarmWind1": "b.wind", "alarmWind1Level": 60,
    "alarmRain": "b.rain", "alarmRainLevel": 60, "alarmFrost": "b.frost", "alarmFrostLevel": 15,
}  # fmt: skip
ENABLED = {f"enableAlarm{name}": True for name in ("Fire", "Wind1", "Rain", "Frost")}
QUIET = {"b.fire": False, "b.wind": False, "b.rain": False, "b.frost": False}
CLOSED = {"win.A": "0", **QUIET}
OPEN = {"win.A": "2", **QUIET}
TILTED = {"win.A": "1", **QUIET}


# ---- ventilation height ----------------------------------------------------------------------------------


def ventilated(**settings: Any) -> dict[str, Any]:
    """Closes with a tilted window and goes to 20 afterwards."""
    return window(**{"useOpenWindowLevel": True, "triggerDriveTildet": "20", "typeUp": "off", **ENABLED, **settings})


def test_ventilation_height_after_closing() -> None:
    result = day(ventilated(), begin="2:00", states=TILTED, config=ALARMS)
    assert result.drives == [("21:00", 0, "schedule"), ("21:01", 20, "ventilation")]


@pytest.mark.parametrize(
    ("event", "expected"),
    [
        (put("b.fire", True), ("21:00", 100, "alarm_fire")),
        (put("b.wind", True), ("21:00", 60, "alarm_wind")),
        (put("b.rain", True), ("21:00", 60, "alarm_rain")),
        (press("openAll"), ("21:00", 100, "button")),
    ],
)
def test_the_wait_for_the_ventilation_height_is_void_after_a_newer_drive(event: Any, expected: Any) -> None:
    result = day(ventilated(), ("21:00:15", event), begin="2:00", states=TILTED, config=ALARMS)
    assert result.drives == [("21:00", 0, "schedule"), expected]


def test_the_wait_for_the_ventilation_height_is_void_after_a_manual_drive() -> None:
    # a drive in the middle of the travel and one after it
    for time in ("21:00:15", "21:00:35"):
        result = day(
            ventilated(), (time, move("A", 70)), begin="2:00", states=TILTED, config=ALARMS
        )  # fmt: skip
        assert result.drives == [("21:00", 0, "schedule")]
        assert result.level() == 70


def test_the_wait_for_the_ventilation_height_is_void_in_a_pause() -> None:
    result = day(
        ventilated(), ("21:00:10", switch("control.pause", True)), begin="2:00", states=TILTED, config=ALARMS
    )
    assert result.drives == [("21:00", 0, "schedule")]


# ---- pause between the shutters --------------------------------------------------------------------------


def many(**settings: Any) -> list[dict[str, Any]]:
    return [shutter(name, **ENABLED, **settings) for name in "ABC"]


@pytest.mark.parametrize("button", ["openAll", "openLiving"])
def test_a_button_ends_a_running_closing(button: str) -> None:
    result = day(many(), ("21:00:05", press(button)), begin="2:00", states=QUIET, config=ALARMS)
    assert [entry[:3] for entry in result.drives if entry[1] != "07:00" and entry[2] == 0] == [("A", "21:00", 0)]
    assert [result.level(name) for name in "ABC"] == [100, 100, 100]


def test_a_manual_drive_ends_only_the_drive_of_its_own_shutter() -> None:
    result = day(many(), ("21:00:05", move("B", 50)), begin="2:00", states=QUIET, config=ALARMS)
    assert [result.level(name) for name in "ABC"] == [0, 50, 0]


def test_a_newer_button_ends_an_older_one() -> None:
    result = day(many(), ("12:00", press("closeAll")), ("12:00:05", press("openAll")), begin="2:00", end="13:00")
    assert [result.level(name) for name in "ABC"] == [100, 100, 100]
    assert [entry[0] for entry in result.drives if entry[2] == 0] == ["A"]


# ---- delay after a window was opened or closed -----------------------------------------------------------


def delayed(**settings: Any) -> dict[str, Any]:
    settings = {"trigDelyUp": "60", "trigDelyDown": "60", "typeUp": "off", "typeDown": "off", **ENABLED, **settings}
    return window(**settings)


OPENED = ("12:00", put("win.A", "2"))


def test_the_window_moves_after_its_delay() -> None:
    result = day(delayed(), OPENED, begin="2:00", end="13:00", states=CLOSED | {"dev.A": 0}, config=ALARMS)
    assert result.drives == [("12:01", 100, "window_open")]


@pytest.mark.parametrize(
    ("event", "level"),
    [(put("b.wind", True), 60), (move("A", 30), 30), (press("sunProtect"), 30), (switch("control.pause", True), 0)],
)
def test_the_delay_of_the_window_is_void_after_something_newer(event: Any, level: int) -> None:
    result = day(
        delayed(autoDrive="upDown", heightDownSun="30"), OPENED, ("12:00:10", event),
        begin="2:00", end="13:00", states=CLOSED | {"dev.A": 0}, config=ALARMS,
    )  # fmt: skip
    assert "window_open" not in [entry[2] for entry in result.drives]
    assert result.level() == level


def test_window_closed_again_during_the_delay() -> None:
    result = day(
        delayed(), OPENED, ("12:00:30", put("win.A", "0")),
        begin="2:00", end="13:00", states=CLOSED | {"dev.A": 0},
    )  # fmt: skip
    assert result.level() == 0


# ---- window during an alarm ------------------------------------------------------------------------------


@pytest.mark.parametrize("alarm", ["b.wind", "b.rain", "b.fire"])
def test_the_window_does_not_move_the_shutter_during_an_alarm(alarm: str) -> None:
    result = day(
        window(typeUp="off", typeDown="off", triggerDrive="50", **ENABLED),
        ("12:00", put(alarm, True)), ("12:10", put("win.A", "2")), ("12:20", put("win.A", "0")),
        begin="2:00", end="13:00", states=CLOSED | {"dev.A": 0}, config=ALARMS,
    )  # fmt: skip
    assert len(result.drives) == 1


def test_the_end_of_the_alarm_looks_at_the_window() -> None:
    events = [("12:00", put("b.wind", True)), ("12:10", put("win.A", "2")), ("12:20", put("b.wind", False))]
    row = window(typeUp="off", typeDown="off", triggerDrive="50", **ENABLED)
    common: dict[str, Any] = {"begin": "2:00", "states": CLOSED | {"dev.A": 0}, "config": ALARMS}
    result = day(row, *events, end="13:00", **common)
    assert result.drives == [("12:00", 60, "alarm_wind"), ("12:20", 50, "alarm_end")]
    # and back when the window is closed
    result = day(row, *events, ("13:00", put("win.A", "0")), end="14:00", **common)
    assert result.drives[-1] == ("13:00", 0, "window_closed")


def test_window_closed_during_the_alarm() -> None:
    result = day(
        window(typeUp="off", typeDown="off", triggerDrive="50", **ENABLED),
        ("11:00", put("win.A", "2")), ("12:00", put("b.wind", True)), ("12:10", put("win.A", "0")),
        ("12:20", put("b.wind", False)), begin="2:00", end="13:00", states=CLOSED | {"dev.A": 0}, config=ALARMS,
    )  # fmt: skip
    assert result.drives == [("11:00", 50, "window_open"), ("12:00", 60, "alarm_wind"), ("12:20", 0, "alarm_end")]


# ---- lock-out and alarms with the buttons ----------------------------------------------------------------


@pytest.mark.parametrize("button", ["closeAll", "closeLiving", "sunProtect", "sunProtectLiving"])
@pytest.mark.parametrize("auto_drive", ["off", "onlyUp"])
def test_no_button_locks_somebody_out(button: str, auto_drive: str) -> None:
    row = window(autoDrive=auto_drive, typeUp="living", heightDownSun="30")
    target = 30 if button.startswith("sun") else 0
    events = [("12:00", press(button)), ("13:00", put("win.A", "0"))]
    result = day(row, *events, begin="2:00", end="14:00", states=OPEN)
    assert result.drives == [("13:00", target, "window_closed")]
    # without driveAfterClose the button has no effect
    result = day({**row, "driveAfterClose": False}, *events, begin="2:00", end="14:00", states=OPEN)
    assert result.drives == []
    assert any("window" in text for text in result.messages("info") if "A" in text)


@pytest.mark.parametrize(("auto_drive", "state"), [("upDown", "2"), ("onlyDown", "2"), ("off", "1"), ("off", "0")])
def test_a_button_closes_when_the_window_allows_it(auto_drive: str, state: str) -> None:
    result = day(
        window(autoDrive=auto_drive), ("12:00", press("closeAll")), begin="2:00", end="13:00", states={"win.A": state}
    )
    assert result.drives == [("12:00", 0, "button")]


def test_a_button_opens_with_an_open_window() -> None:
    result = day(
        window(autoDrive="off", typeUp="off"), ("12:00", press("openAll")),
        begin="2:00", end="13:00", states=OPEN | {"dev.A": 0},
    )  # fmt: skip
    assert result.drives == [("12:00", 100, "button")]


@pytest.mark.parametrize("alarm", ["b.wind", "b.rain"])
@pytest.mark.parametrize(("button", "level"), [("closeAll", 0), ("sunProtect", 30), ("openAll", 100)])
def test_a_button_waits_for_the_end_of_the_alarm(alarm: str, button: str, level: int) -> None:
    result = day(
        shutter(typeUp="off", typeDown="off", heightDownSun="30", **ENABLED),
        ("12:00", put(alarm, True)), ("12:10", press(button)), ("12:30", put(alarm, False)),
        begin="2:00", end="13:00", states=QUIET | {"dev.A": 50}, config=ALARMS,
    )  # fmt: skip
    assert [entry[:2] for entry in result.drives] == [("12:00", 60), ("12:30", level)]


def test_a_button_ignores_an_alarm_that_is_not_enabled() -> None:
    result = day(
        shutter(typeUp="off", typeDown="off"), ("12:10", press("closeAll")),
        begin="2:00", end="13:00", states=QUIET | {"b.wind": True}, config=ALARMS,
    )  # fmt: skip
    assert result.drives == [("12:10", 0, "button")]


# ---- drives that waited for the window -------------------------------------------------------------------


def test_a_blocked_opening_is_made_up_for() -> None:
    """W1: closed at night, window opened early, closed after the opening time."""
    result = day(
        window(triggerChange="off", autoDrive="off"), ("5:00", put("win.A", "2")), ("8:00", put("win.A", "0")),
        begin="2:00", end="9:00", states={"win.A": "0", "dev.A": 0},
    )  # fmt: skip
    assert result.drives == [("08:00", 100, "window_closed")]


@pytest.mark.parametrize("auto_drive", ["off", "onlyUp"])
@pytest.mark.parametrize("morning", ["bright", "latest time", "schedule", "night"])
def test_a_closing_of_the_evening_is_void_in_the_morning(auto_drive: str, morning: str) -> None:
    """The window was open all night, the shutter as well. It does not close when the window is closed in the day."""
    config = {"lightsensorUpDown": "lux", "lightsensorDownTime": "16:00", "lightsensorUpTime": "05:00"}
    config["lightsensorUpMax"] = "06:30" if morning == "latest time" else ""
    up = {"schedule": "living", "night": "off"}.get(morning, "lightsensor")
    result = day(
        window(typeUp=up, triggerChange="upDown", autoDrive=auto_drive, lightValueUp="500", lightValueDown="5"),
        ("22:00", put("lux", 0)), ("1 6:00", put("lux", 1000 if morning == "bright" else 100)),
        ("1 8:00", put("win.A", "0")), begin="20:00", end="1 9:00", config=config,
        states={"win.A": "2", "dev.A": 100, "lux": 100},
    )  # fmt: skip
    # nobody opens this shutter: the closing still waits
    assert result.drives == ([("08:00", 0, "window_closed")] if morning == "night" else [])


def test_only_an_opening_is_restored_after_a_restart() -> None:
    result = day(
        window(typeUp="off", typeDown="off", autoDrive="off"), ("13:00", restart()), ("14:00", put("win.A", "0")),
        begin="12:00", end="15:00", states={"win.A": "2", "dev.A": 50},
    )  # fmt: skip
    assert result.drives == []


def test_a_blocked_opening_survives_a_restart() -> None:
    result = day(
        window(triggerChange="off", autoDrive="off"), ("5:00", put("win.A", "2")), ("7:30", restart()),
        ("8:00", put("win.A", "0")), begin="2:00", end="9:00", states={"win.A": "0", "dev.A": 0},
    )  # fmt: skip
    assert result.drives == [("08:00", 100, "window_closed")]


def test_a_blocked_opening_is_made_up_for_without_auto_down() -> None:
    """W7: it is an opening, so the switch for closing does not matter."""
    result = day(
        window(triggerChange="off", autoDrive="off"), ("5:00", put("win.A", "2")), ("8:00", put("win.A", "0")),
        begin="2:00", end="9:00", states={"win.A": "0", "dev.A": 0, "shutters.autoDown.A": False},
    )  # fmt: skip
    assert result.drives == [("08:00", 100, "window_closed")]


@pytest.mark.parametrize("change", ["upDown", "onlyDown"])
def test_closing_the_window_in_the_morning_does_not_close_the_shutter(change: str) -> None:
    """W4: the opening is blocked and not made up for, but the night is over."""
    result = day(
        window(triggerChange=change, autoDrive="off", driveAfterClose=False, triggerDrive="40"),
        ("5:00", put("win.A", "2")), ("8:00", put("win.A", "0")),
        begin="2:00", end="9:00", states={"win.A": "0", "dev.A": 0},
    )  # fmt: skip
    assert 0 not in [entry[1] for entry in result.drives]


@pytest.mark.parametrize("change", ["off", "onlyDown", "upDown"])
def test_open_tilted_closed_keeps_the_closing(change: str) -> None:
    """W2: the closing is stored while the window is open, tilting it must not lose it."""
    result = day(
        window(triggerChange=change, autoDrive="off", triggerStateTilted="none", triggerState="0"),
        ("20:00", put("win.A", "2")), ("21:30", put("win.A", "1")), ("22:00", put("win.A", "0")),
        begin="6:00", end="23:00", states={"win.A": "0", "dev.A": 0},
    )  # fmt: skip
    assert result.level() == 0
    assert result.drives[-1] == ("22:00", 0, "window_closed")


@pytest.mark.parametrize("change", ["off", "onlyDown", "upDown"])
def test_open_tilted_closed_with_a_tilted_state(change: str) -> None:
    result = day(
        window(triggerChange=change, autoDrive="off"),
        ("20:00", put("win.A", "2")), ("21:30", put("win.A", "1")), ("22:00", put("win.A", "0")),
        begin="6:00", end="23:00", states={"win.A": "0", "dev.A": 0},
    )  # fmt: skip
    assert result.level() == 0


# ---- rounding of the position ----------------------------------------------------------------------------


@pytest.mark.parametrize("level", ["33", "47"])
def test_a_target_between_the_rounding_steps_is_no_manual_drive(level: str) -> None:
    result = day(shutter(typeUp="off", heightDown=level), begin="2:00", config={"shutterStateRound": 5})
    assert result.drives == [("21:00", int(level), "schedule")]
    assert result.row()["currentAction"] == "down"
    assert result.row()["currentHeight"] == int(level)
