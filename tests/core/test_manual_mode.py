"""Settings of the manual mode: manualHoldsUp, manualHoldsDown and manualEnd."""

from __future__ import annotations

from typing import Any

import pytest

from .test_pause_sleep import CATCH_UP, GO_ON, NIGHT, PAUSE, SUN
from .test_waiting_drives import ALARMS, ENABLED, QUIET
from .virtual import day, move, press, put, restart, shutter, switch, window

LIGHT = {"lightsensorUpDown": "lux", "lightsensorUpMax": "08:30"}


@pytest.mark.parametrize(
    ("up", "config"), [("living", {}), ("sunrise", {}), ("goldenhour End", {}), ("lightsensor", LIGHT)]
)
def test_hold_up(up: str, config: dict[str, Any]) -> None:
    events = [("4:00", move("A", 20))]
    common: dict[str, Any] = {"begin": "2:00", "end": "12:00", "states": NIGHT | {"lux": 0}, "config": config}
    assert day(shutter(typeUp=up, manualHoldsUp=True), *events, **common).drives == []
    # the other setting does not matter, and without a manual drive nothing is held
    if up != "lightsensor":
        assert len(day(shutter(typeUp=up, manualHoldsDown=True), *events, **common).drives) == 1
    assert len(day(shutter(typeUp=up, manualHoldsUp=True), **common).drives) == 1


@pytest.mark.parametrize("down", ["living", "sunset", "goldenhour", "elevation"])
def test_hold_down(down: str) -> None:
    row = shutter(typeUp="off", typeDown=down, elevation="5")
    event = ("12:00", move("A", 50))
    assert day({**row, "manualHoldsDown": True}, event, begin="2:00").drives == []
    assert len(day({**row, "manualHoldsUp": True}, event, begin="2:00").drives) == 1
    assert len(day({**row, "manualHoldsDown": True}, begin="2:00").drives) == 1


def test_hold_and_intermediate_position() -> None:
    row = shutter(typeUp="off", betweenPosition=True, betweenPositionLevel="40", manualHoldsDown=True)
    result = day(row, ("21:10", move("A", 60)), begin="2:00", config={"betweenPositionTime": "22:00"})
    assert result.drives == [("21:00", 40, "schedule")]


def test_a_manual_drive_right_before_the_schedule() -> None:
    """The check that sets the manual mode waits for the shutter, the schedule must not be faster."""
    result = day(shutter(typeUp="off", manualHoldsDown=True), ("20:59:55", move("A", 50)), begin="2:00")
    assert result.drives == []


def test_the_reset_of_the_night_ends_the_hold() -> None:
    result = day(
        shutter(manualHoldsUp=True, manualHoldsDown=True), ("12:00", move("A", 50)), begin="2:00", end="1 9:00"
    )
    assert result.drives == [("07:00", 100, "schedule")]


def test_late_closing_and_alarms_do_not_care_about_the_hold() -> None:
    row = shutter(typeUp="off", manualHoldsDown=True, LateDown=True, **ENABLED)
    config = ALARMS | {"LateAllDown": True, "LateAllDownTime": "22:00"}
    result = day(row, ("12:00", move("A", 50)), begin="2:00", config=config, states=QUIET)
    assert result.drives == [("22:00", 0, "late_closing")]
    result = day(
        row, ("12:00", move("A", 50)), ("20:00", put("b.wind", True)), ("21:30", put("b.wind", False)),
        begin="2:00", end="21:50", config=config, states=QUIET,
    )  # fmt: skip
    # the closing at 21:00 is held, also while the alarm has moved the shutter
    assert [entry[:2] for entry in result.drives] == [("20:00", 60), ("21:30", 50)]


def test_hold_while_a_window_has_moved_the_shutter() -> None:
    row = window(typeUp="off", manualHoldsDown=True, autoDrive="upDown", triggerDrive="80")
    result = day(
        row, ("12:00", move("A", 50)), ("20:00", put("win.A", "2")), begin="2:00", end="22:00", states={"win.A": "0"}
    )
    assert result.drives == [("20:00", 80, "window_open")]


def test_buttons_end_the_hold() -> None:
    result = day(
        shutter(typeUp="off", manualHoldsDown=True), ("12:00", move("A", 50)), ("13:00", press("openAll")), begin="2:00"
    )
    assert result.drives == [("13:00", 100, "button"), ("21:00", 0, "schedule")]


# ---- end of the manual mode ------------------------------------------------------------------------------


def timed(**settings: Any) -> dict[str, Any]:
    return shutter(manualEnd="60", **settings)


def test_the_manual_mode_ends() -> None:
    result = day(timed(), ("12:00", move("A", 50)), begin="2:00", end="14:00", states=NIGHT)
    assert result.drives[1:] == [("13:00", 100, "manual_end")]
    assert result.row()["currentAction"] == "up"
    assert result.row()["manualSince"] is None


def test_the_last_manual_drive_counts() -> None:
    result = day(
        timed(), ("12:00", move("A", 50)), ("12:40", move("A", 20)), begin="2:00", end="14:00", states=NIGHT
    )
    assert result.drives[1:] == [("13:40", 100, "manual_end")]


def test_a_drive_that_was_held_is_made_up_for() -> None:
    result = day(timed(typeUp="off", manualHoldsDown=True), ("20:30", move("A", 50)), begin="2:00")
    assert result.drives == [("21:30", 0, "manual_end")]


def test_with_an_unknown_target_the_shutter_stays() -> None:
    result = day(timed(typeUp="off", typeDown="off"), ("12:00", move("A", 50)), begin="2:00")
    assert result.drives == []
    assert result.row()["currentAction"] == "none"


def test_a_schedule_or_button_ends_the_manual_mode_before() -> None:
    result = day(timed(typeUp="off"), ("20:30", move("A", 50)), begin="2:00")
    assert result.drives == [("21:00", 0, "schedule")]
    result = day(timed(typeUp="off"), ("12:30", move("A", 50)), ("13:00", press("closeAll")), begin="2:00", end="15:00")
    assert result.drives == [("13:00", 0, "button")]


def test_the_end_survives_a_restart() -> None:
    common: dict[str, Any] = {"begin": "2:00", "end": "15:00", "states": NIGHT}
    result = day(timed(), ("12:00", move("A", 50)), ("12:30", restart()), **common)
    assert result.drives[1:] == [("13:00", 100, "manual_end")]
    # it was over during the restart
    result = day(timed(), ("12:00", move("A", 50)), ("12:30", restart(down=3600)), **common)
    assert result.drives[1:] == [("13:30", 100, "manual_end")]


def test_the_time_goes_on_over_the_reset_of_the_night() -> None:
    result = day(timed(), ("1 2:10", move("A", 50)), begin="12:00", end="1 6:00")
    assert result.drives == [("21:00", 0, "schedule"), ("03:10", 0, "manual_end")]
    # unless something else has moved the shutter
    result = day(shutter(manualEnd="600"), ("23:00", move("A", 50)), begin="12:00", end="1 12:00")
    assert result.drives == [("21:00", 0, "schedule"), ("07:00", 100, "schedule")]


def test_the_sun_protection_applies_at_the_end() -> None:
    result = day(timed(**SUN), ("11:30", move("A", 80)), begin="2:00", end="16:00", states=NIGHT)
    assert result.drives[1:] == [
        ("11:05", 30, "sun_protection_start"), ("12:30", 30, "manual_end"), ("15:10", 100, "sun_protection_end")
    ]  # fmt: skip


def test_the_end_during_a_pause_or_an_alarm() -> None:
    result = day(
        timed(), ("12:00", move("A", 50)), ("12:30", PAUSE), ("14:00", GO_ON),
        begin="2:00", end="15:00", states=NIGHT, config=CATCH_UP,
    )  # fmt: skip
    assert result.drives[1:] == [("14:00", 100, "pause_end")]
    result = day(
        timed(**ENABLED), ("12:00", move("A", 50)), ("12:30", put("b.wind", True)), ("14:00", put("b.wind", False)),
        begin="2:00", end="15:00", states=NIGHT | QUIET, config=ALARMS,
    )  # fmt: skip
    assert result.drives[1:] == [("12:30", 60, "alarm_wind"), ("14:00", 100, "alarm_end")]


def test_the_end_while_somebody_sleeps() -> None:
    result = day(
        timed(sleepEntity="b.s"), ("8:00", move("A", 10)), ("11:00", put("b.s", "off")),
        begin="2:00", end="12:00", states=NIGHT | {"b.s": "on"},
    )  # fmt: skip
    assert result.drives == [("11:00", 100, "sleep_end")]


def test_the_end_with_an_open_window() -> None:
    row = window(manualEnd="60", triggerChange="off", autoDrive="off")
    result = day(
        row, ("20:00", put("win.A", "2")), ("20:59:30", switch("shutters.autoSun.A", False)),
        ("21:10", move("A", 50)), ("22:30", put("win.A", "0")), begin="2:00", states={"win.A": "0"},
    )  # fmt: skip
    assert result.drives == [("22:30", 0, "window_closed")]


def test_without_the_settings_nothing_is_stored() -> None:
    result = day(shutter(), ("12:00", move("A", 50)), begin="2:00", states=NIGHT)
    assert result.drives == [("07:00", 100, "schedule"), ("21:00", 0, "schedule")]
    assert [result.row()[key] for key in ("dueAction", "dueLevel", "dueTime", "dueMissed", "manualSince")] == [None] * 5
