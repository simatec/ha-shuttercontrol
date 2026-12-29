"""Drives that were missed while the integration was not running."""

from __future__ import annotations

from typing import Any

import pytest

from .test_pause_sleep import GO_ON, NIGHT, PAUSE, SUN
from .test_waiting_drives import ALARMS, ENABLED, QUIET
from .virtual import Day, World, day, move, press, put, restart, shutter, window

DOWN = ("20:59", restart(down=240))


def run(rows: Any, *events: Any, config: dict[str, Any] | None = None, **more: Any) -> Day:
    return day(rows, *events, **{"begin": "2:00", "config": {"catchUp": True, **(config or {})}, **more})


def test_a_missed_closing() -> None:
    row = shutter(typeUp="off")
    assert run(row, DOWN).drives == [("21:03", 0, "catch_up")]
    assert run(row, DOWN, config={"catchUp": False}).drives == []


@pytest.mark.parametrize(
    ("types", "event", "level"),
    [
        ({"typeUp": "living"}, ("6:59", restart(down=120)), 100),
        ({"typeUp": "sunrise"}, ("4:00", restart(down=7200)), 100),
        ({"typeUp": "goldenhour End"}, ("4:00", restart(down=14400)), 100),
        ({"typeDown": "sunset"}, ("21:00", restart(down=3600)), 0),
        ({"typeDown": "goldenhour"}, ("20:00", restart(down=7200)), 0),
        ({"typeDown": "children"}, DOWN, 0),
    ],
)
def test_all_schedules(types: dict[str, Any], event: Any, level: int) -> None:
    result = run(shutter(**{"typeUp": "off", "typeDown": "off", **types}), event, states={"dev.A": 100 - level})
    assert [entry[1:] for entry in result.drives] == [(level, "catch_up")]


def test_only_the_last_one_counts() -> None:
    result = run(shutter(), ("6:30", restart(down=15 * 3600)), states={"dev.A": 40})
    assert result.drives == [("21:30", 0, "catch_up")]


def test_the_closing_of_yesterday() -> None:
    result = run(shutter(typeUp="off"), ("20:30", restart(down=4 * 3600)), end="1 2:00")
    assert result.drives == [("00:30", 0, "catch_up")]


def test_late_closing_and_intermediate_position() -> None:
    late = {"LateAllDown": True, "LateAllDownTime": "22:00"}
    result = run(shutter(typeUp="off", typeDown="off", LateDown=True), ("21:59", restart(down=120)), config=late)
    assert result.drives == [("22:01", 0, "catch_up")]
    row = shutter(typeUp="off", betweenPosition=True, betweenPositionLevel="40")
    config = {"betweenPositionTime": "22:00"}
    assert run(row, DOWN, config=config).drives == [("21:03", 40, "catch_up"), ("22:00", 0, "intermediate_position")]
    result = run(row, ("21:59", restart(down=120)), config=config)
    assert result.drives == [("21:00", 40, "schedule"), ("22:01", 0, "catch_up")]
    assert run(row, ("20:59", restart(down=2 * 3600)), config=config).drives == [("22:59", 0, "catch_up")]


def test_the_latest_time_of_the_light_sensor() -> None:
    config = {"lightsensorUpDown": "lux", "lightsensorUpMax": "08:30"}
    result = run(
        shutter(typeUp="lightsensor"), ("1 8:29", restart(down=120)), end="1 9:00", states={"lux": 0}, config=config
    )
    assert result.drives[-1] == ("08:31", 100, "catch_up")


@pytest.mark.parametrize("catch_up", [False, True])
def test_nothing_missed_nothing_sent(catch_up: bool) -> None:
    result = run(
        [shutter("A"), shutter("B")], *[(time, restart()) for time in ("6:00", "7:30", "12:00", "20:00", "21:30")],
        config={"catchUp": catch_up}, states=NIGHT | {"dev.B": 0},
    )  # fmt: skip
    assert [entry[1:] for entry in result.drives] == [("07:00", 100, "schedule")] * 2 + [("21:00", 0, "schedule")] * 2


def test_restart_while_the_shutters_close_one_after_the_other() -> None:
    result = run([shutter(name, typeUp="off") for name in "ABC"], ("21:00:01", restart()))
    assert [entry[1] for entry in result.drives] == ["21:00"] * 3
    assert [(entry[0], *entry[2:]) for entry in result.drives] == [
        ("A", 0, "schedule"), ("B", 0, "catch_up"), ("C", 0, "catch_up")
    ]  # fmt: skip


@pytest.mark.parametrize("change", ["off", "onlyDown", "upDown"])
def test_open_window(change: str) -> None:
    row = window(typeUp="off", triggerChange=change)
    events = [("20:00", put("win.A", "2")), DOWN, ("22:00", put("win.A", "0"))]
    assert run(row, *events, states={"win.A": "0"}).drives == [("22:00", 0, "window_closed")]
    # nothing is made up for without driveAfterClose
    result = run({**row, "driveAfterClose": False, "triggerChange": "off"}, *events, states={"win.A": "0"})
    assert result.drives == []


def test_moved_by_somebody_else_in_the_meantime() -> None:
    result = run(shutter(typeUp="off"), DOWN, ("21:01", move("A", 50)))
    assert result.drives == []
    assert result.row()["currentAction"] == "Manu_Mode"


@pytest.mark.parametrize(("moved", "drives"), [(None, 1), (48, 1), (45, 0)])
def test_a_shutter_the_integration_has_never_moved(moved: int | None, drives: int) -> None:
    """Its position is not known to the core, only the one at the end of the last run."""
    events = [] if moved is None else [("21:01", put("dev.A", moved))]
    result = run(shutter(typeUp="off"), DOWN, *events, begin="12:00", states={"dev.A": 50})
    assert len(result.drives) == drives
    # another tolerance
    result = run(shutter(typeUp="off", tolerance="5"), DOWN, *events, begin="12:00", states={"dev.A": 50})
    assert len(result.drives) == 1


def test_a_button_before_the_restart() -> None:
    result = run(shutter(typeUp="off"), ("12:00", press("sunProtect")), DOWN)
    assert result.drives[0] == ("12:00", 30, "button")
    assert result.drives[-1] == ("21:03", 0, "catch_up")


def test_alarm() -> None:
    result = run(
        shutter(typeUp="off", **ENABLED), DOWN, ("21:01", put("b.wind", True)), ("22:00", put("b.wind", False)),
        config=ALARMS, states=QUIET,
    )  # fmt: skip
    assert 0 not in [entry[1] for entry in result.drives if entry[0] < "22:00"]
    assert result.drives[-1] == ("22:00", 0, "alarm_end")


def test_pause_and_sleep() -> None:
    result = run(shutter(typeUp="off"), ("20:50", PAUSE), DOWN, ("22:00", GO_ON), config={"pauseCatchUp": True})
    assert result.drives == [("22:00", 0, "pause_end")]
    assert run(shutter(typeUp="off"), ("20:50", PAUSE), DOWN, ("22:00", GO_ON)).drives == []
    result = run(
        shutter(sleepEntity="b.s"), ("6:59", restart(down=120)), ("8:00", put("b.s", "off")),
        end="9:00", states=NIGHT | {"b.s": "on"},
    )  # fmt: skip
    assert result.drives == [("08:00", 100, "sleep_end")]


def test_pause_that_ended_while_the_integration_was_not_running() -> None:
    row = shutter(pauseEntity="b.p", typeUp="off")
    events = [("21:30", restart(down=600)), ("21:35", put("b.p", "off"))]
    result = run(row, *events, states={"b.p": "on"}, config={"pauseCatchUp": True})
    assert result.drives == [("21:40", 0, "catch_up")]
    assert run(row, *events, states={"b.p": "on"}).drives == []


def test_somebody_who_got_up_while_the_integration_was_not_running() -> None:
    result = run(
        shutter(sleepEntity="b.s"), ("8:00", restart(down=600)), ("8:05", put("b.s", "off")),
        end="9:00", states=NIGHT | {"b.s": "on"}, config={"catchUp": False},
    )  # fmt: skip
    assert result.drives == [("08:10", 100, "catch_up")]


def test_waits_for_the_values() -> None:
    row = shutter(typeUp="off")
    result = run(row, DOWN, ("21:01", put("dev.A", None)), ("21:05", put("dev.A", 100)))
    assert result.drives == [("21:05", 0, "catch_up")]
    result = run(row, DOWN, ("21:01", put("dev.A", None)), ("21:20", put("dev.A", 100)))
    assert result.drives == []
    assert any("not made up for" in text for text in result.messages("info"))


def test_switches_and_holds() -> None:
    assert run(shutter(typeUp="off"), DOWN, states={"shutters.autoDown.A": False}).drives == []
    row = shutter(typeUp="off", manualHoldsDown=True)
    assert run(row, ("20:00", move("A", 40)), DOWN).drives == []


def test_time_without_an_opening_after_a_drive() -> None:
    events = [("6:40", move("A", 20)), ("6:59", restart(down=120))]
    assert run(shutter(), *events, end="9:00", states=NIGHT, config={"noGoTime": 60}).drives == []
    assert run(shutter(), *events, end="9:00", states=NIGHT).drives == [("07:01", 100, "catch_up")]


def test_the_sun_protection_applies() -> None:
    result = run(shutter(**SUN), ("6:59", restart(down=5 * 3600)), end="16:00", states=NIGHT)
    assert result.drives == [("11:59", 30, "catch_up"), ("15:10", 100, "sun_protection_end")]


def test_ventilation_height_after_the_catch_up() -> None:
    row = window(typeUp="off", useOpenWindowLevel=True, triggerDriveTildet="20")
    result = run(row, DOWN, states={"win.A": "1"})
    assert [entry[1:] for entry in result.drives] == [(0, "catch_up"), (20, "ventilation")]


# ---- moved by a person ---------------------------------------------------------------------------------------


@pytest.mark.parametrize("time", ["20:59:30", "21:01"])
@pytest.mark.parametrize("before", [[], [("12:00", press("closeAll")), ("13:00", press("openAll"))]])
@pytest.mark.parametrize("level", [0, 40])
def test_moved_before_or_after_the_missed_time(level: int, before: list[Any], time: str) -> None:
    result = run(shutter(typeUp="off"), *before, DOWN, (time, put("dev.A", level)))
    assert len(result.drives) == len(before)
    assert result.level() == level
    assert result.row()["currentAction"] == "Manu_Mode"


@pytest.mark.parametrize("time", ["21:03:00", "21:03:01", "21:03:02", "21:03:04"])
@pytest.mark.parametrize("alarm", ["21:03:02", "21:03:20", "21:07"])
def test_movement_that_is_noticed_before_the_catch_up(time: str, alarm: str) -> None:
    """The new position is already the known one when all values are there."""
    result = run(
        shutter(typeUp="off", **ENABLED), ("12:00", press("closeAll")), ("13:00", press("openAll")), DOWN,
        ("21:01", put("b.wind", None)), (time, put("dev.A", 40)), (alarm, put("b.wind", False)),
        config=ALARMS, states=QUIET,
    )  # fmt: skip
    if time == "21:03:04" and alarm == "21:03:02":
        # the shutter was closing already
        return
    assert len(result.drives) == 2
    assert result.level() == 40
    assert result.row()["currentAction"] == "Manu_Mode"
    assert result.row()["dueAction"] == "down"


def test_a_person_replaces_the_drive_that_waits_for_the_window() -> None:
    row = window(typeUp="off", triggerChange="off", LateDown=True)
    result = run(
        row, ("20:00", put("win.A", "2")), ("21:29", restart(down=120)), ("21:30", put("dev.A", 40)),
        ("22:00", put("win.A", "0")), states={"win.A": "0"},
        config={"LateAllDown": True, "LateAllDownTime": "21:30"},
    )  # fmt: skip
    assert result.drives == []
    assert result.level() == 40


@pytest.mark.parametrize(
    ("moved", "drives"),
    [
        ([], [(40, "schedule"), (0, "catch_up")]),
        ([("21:30", move("A", 70))], [(40, "schedule")]),
        ([("21:30", press("openAll"))], [(40, "schedule"), (100, "button")]),
        ([("22:00:30", put("dev.A", 70))], [(40, "schedule")]),
    ],
)
def test_the_end_of_the_intermediate_position_only_for_a_shutter_that_is_there(moved: list[Any], drives: Any) -> None:
    row = shutter(typeUp="off", betweenPosition=True, betweenPositionLevel="40")
    result = run(row, *moved, ("21:59", restart(down=120)), config={"betweenPositionTime": "22:00"})
    assert [entry[1:] for entry in result.drives] == drives


@pytest.mark.parametrize("kind", ["window", "alarm"])
def test_the_end_of_an_intermediate_position_that_waits(kind: str) -> None:
    row = window(typeUp="off", betweenPosition=True, betweenPositionLevel="40", triggerChange="off", **ENABLED)
    begin, end = {
        "window": (put("win.A", "2"), put("win.A", "0")),
        "alarm": (put("b.wind", True), put("b.wind", False)),
    }[kind]
    result = run(
        row, ("20:30", begin), ("21:59", restart(down=120)), ("22:30", end),
        states={**QUIET, "win.A": "0"}, config={**ALARMS, "betweenPositionTime": "22:00"},
    )  # fmt: skip
    assert result.drives[-1][:2] == ("22:30", 0)
    assert 40 not in [entry[1] for entry in result.drives]


# ---- noGoTime ------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("closed", ["schedule", "button"])
@pytest.mark.parametrize("time", ["7:10", "12:00", "21:30"])
def test_an_opening_that_was_skipped_after_a_drive_stays_skipped(closed: str, time: str) -> None:
    events = [("6:50", move("A", 20)), (time, restart(down=240))]
    if closed == "button":
        events.insert(1, ("20:00", press("closeAll")))
    result = run(shutter(), *events, states=NIGHT, config={"noGoTime": "30"})
    assert 100 not in [entry[1] for entry in result.drives]
    assert result.level() == 0


@pytest.mark.parametrize(("no_go", "drives"), [("30", 1), ("15", 2)])
def test_a_missed_opening_shortly_after_the_closing(no_go: str, drives: int) -> None:
    """Some devices report again after the start, then the time of the last movement is not known any more."""
    times = {f"{week}_shutterDownLiving": "20:35" for week in ("W", "WE")}
    times |= {f"{week}_shutterUpSleepMax": "20:55" for week in ("W", "WE")}
    result = run(
        shutter(typeUp="sleep"), ("20:52", restart(down=1200)), ("21:00", put("dev.A", None)),
        ("21:12:10", put("dev.A", 0)), begin="20:00", config={"noGoTime": no_go, **times},
    )  # fmt: skip
    assert len(result.drives) == drives


# ---- the end of an alarm ---------------------------------------------------------------------------------------

WIND, CALM = put("b.wind", True), put("b.wind", False)
AN_HOUR = ("20:00", restart(down=3600))


def alarm(row: Any, *events: Any, config: dict[str, Any] | None = None, **more: Any) -> Day:
    return run(
        row, *events, config={**ALARMS, "alarmWind1Level": 60, **(config or {})}, states={**QUIET, "win.A": "0"}, **more
    )


def held(**settings: Any) -> dict[str, Any]:
    return shutter(**{"typeUp": "off", "typeDown": "off", **ENABLED, **settings})


@pytest.mark.parametrize(("button", "level"), [("openAll", 100), ("closeAll", 0)])
@pytest.mark.parametrize("ended", ["20:00:30", "20:30"])
def test_an_alarm_that_ended(button: str, level: int, ended: str) -> None:
    events = [("19:00", press(button)), ("19:50", WIND), AN_HOUR, (ended, CALM)]
    result = alarm(held(), *events)
    assert result.drives[-1] == ("21:00", level, "alarm_end")
    assert result.row()["currentAction"] == result.row()["triggerAction"] == ("up" if level else "down")
    result = alarm(held(), *events, config={"catchUp": False})
    assert result.drives[-1] == ("19:50", 60, "alarm_wind")
    assert result.row()["currentAction"] == "wind1"


def test_an_alarm_that_goes_on_ends_as_always() -> None:
    result = alarm(held(), ("19:50", WIND), AN_HOUR, ("22:00", CALM))
    assert result.drives == [("19:50", 60, "alarm_wind"), ("22:00", 100, "alarm_end")]


def test_an_alarm_without_a_value() -> None:
    for time in ("21:02", "21:20"):
        result = alarm(held(), ("19:50", WIND), AN_HOUR, ("20:30", put("b.wind", None)), (time, CALM))
        assert result.drives == [("19:50", 60, "alarm_wind"), (time, 100, "alarm_end")]
    result = alarm(held(), ("19:50", WIND), AN_HOUR, ("20:30", put("b.wind", None)))
    assert result.drives == [("19:50", 60, "alarm_wind")]
    assert not result.messages("warn")


def test_a_schedule_missed_in_the_alarm_wins() -> None:
    row = held(typeDown="living")
    result = alarm(row, ("20:50", WIND), ("20:59", restart(down=600)), ("21:05", CALM))
    assert result.drives == [("20:50", 60, "alarm_wind"), ("21:09", 0, "catch_up")]
    # it came due before the end of the last run
    result = alarm(row, ("20:50", WIND), ("21:10", restart(down=600)), ("21:15", CALM))
    assert result.drives == [("20:50", 60, "alarm_wind"), ("21:20", 0, "alarm_end")]


def test_a_missed_schedule_that_is_blocked() -> None:
    events = [("20:40", PAUSE), ("20:50", WIND), ("20:59", restart(down=600)), ("21:05", CALM), ("22:00", GO_ON)]
    result = alarm(held(typeDown="living"), *events, config={"pauseCatchUp": True})
    assert result.drives == [("20:50", 60, "alarm_wind"), ("21:09", 100, "alarm_end"), ("22:00", 0, "pause_end")]


@pytest.mark.parametrize("time", ["20:40", "21:00:01"])
def test_moved_by_a_person_after_the_alarm(time: str) -> None:
    result = alarm(held(), ("19:50", WIND), AN_HOUR, ("20:30", CALM), (time, put("dev.A", 20)))
    assert result.drives == [("19:50", 60, "alarm_wind")]
    assert result.row()["currentAction"] == "Manu_Mode"


def test_another_alarm_is_active() -> None:
    events = [("19:00", press("closeAll")), ("19:50", WIND), AN_HOUR, ("20:30", CALM)]
    result = alarm(held(), *events, ("20:30", put("b.frost", True)))
    assert result.drives[-1][2] == "alarm_frost"
    result = alarm(held(), *events, ("20:30", put("b.rain", True)))
    assert result.drives[-1][2] == "alarm_rain"


@pytest.mark.parametrize(("button", "back"), [(False, False), (True, True)])
def test_a_fire_alarm_only_ends_with_a_button(button: bool, back: bool) -> None:
    pressed = [("19:55", press("closeAll"))] if button else []
    fire = [("19:50", put("b.fire", True)), *pressed, AN_HOUR, ("20:30", put("b.fire", False))]
    result = alarm(held(), ("19:00", press("closeAll")), *fire)
    assert (result.drives[-1] == ("21:00", 0, "alarm_end")) is back
    assert result.level() == (0 if back else 100)


@pytest.mark.parametrize(
    ("settings", "drives", "level"),
    [
        ({}, [("22:00", 0, "window_closed")], 0),
        ({"triggerChange": "off"}, [("22:00", 0, "window_closed")], 0),
        ({"triggerChange": "off", "driveAfterClose": False}, [], 60),
    ],
)
def test_open_window_after_the_alarm(settings: dict[str, Any], drives: Any, level: int) -> None:
    row = window(**{**ENABLED, "typeUp": "off", **settings})
    result = alarm(
        row, ("20:40", put("win.A", "2")), ("20:50", WIND), ("20:59", restart(down=600)), ("21:05", CALM),
        ("22:00", put("win.A", "0")),
    )  # fmt: skip
    assert [entry for entry in result.drives if entry[0] >= "22:00"] == drives
    assert result.level() == level


@pytest.mark.parametrize("time", ["21:09:01", "21:09:04", "21:10:02"])
def test_the_alarm_gets_its_value_after_the_start(time: str) -> None:
    """Many entities report later than the start: the missed closing still replaces the way back."""
    events = [("20:50", WIND), ("20:59", restart(down=600)), ("21:05", put("b.wind", None)), (time, CALM)]
    result = alarm(held(typeDown="living"), *events)
    assert [entry[1:] for entry in result.drives] == [(60, "alarm_wind"), (0, "catch_up")]
    result = alarm(held(), *events)
    assert [entry[1:] for entry in result.drives] == [(60, "alarm_wind"), (100, "alarm_end")]
    result = alarm(held(typeDown="living"), *events, config={"catchUp": False})
    assert [entry[1:] for entry in result.drives] == [(60, "alarm_wind"), (100, "alarm_end")]


def test_an_alarm_that_begins_and_ends_directly_after_the_start() -> None:
    result = alarm(held(), AN_HOUR, ("21:00:01", WIND), ("21:00:20", CALM))
    assert [entry[1:] for entry in result.drives] == [(60, "alarm_wind"), (100, "alarm_end")]


def test_an_alarm_that_has_ended_while_the_window_has_no_value() -> None:
    row = window(**{**ENABLED, "typeUp": "off", "typeDown": "off", "triggerChange": "off"})
    result = alarm(row, ("19:50", WIND), AN_HOUR, ("20:20", put("win.A", None)), ("20:30", CALM))
    assert result.drives == [("19:50", 60, "alarm_wind"), ("21:05", 100, "alarm_end")]


@pytest.mark.parametrize("catch_up", [True, False])
def test_a_closing_in_an_alarm_before_a_crash(monkeypatch: pytest.MonkeyPatch, catch_up: bool) -> None:
    def crash(self: World) -> None:
        self.host.stopping = True
        self.host.kill()
        self.loop.run_ready()

    monkeypatch.setattr(World, "stop_instance", crash)
    for time in ("21:01", "21:07", "22:03"):
        result = alarm(
            held(typeDown="living"), ("20:50", WIND), (time, restart(down=600)), ("22:14", CALM),
            config={"catchUp": catch_up},
        )  # fmt: skip
        if catch_up:
            assert result.drives[-1] == ("22:14", 0, "alarm_end")


@pytest.mark.parametrize("time", ["21:01", "21:03:01", "21:03:02"])
@pytest.mark.parametrize("value", ["21:03", "21:03:20"])
@pytest.mark.parametrize(
    ("tolerance", "level", "moved"),
    [("2", 99, False), ("2", 98, False), ("2", 97, True), ("0", 99, True), ("5", 95, False), ("5", 94, True)],
)
def test_another_position_within_the_tolerance_after_the_start(
    tolerance: str, level: int, moved: bool, value: str, time: str
) -> None:
    result = run(
        shutter(typeUp="off", tolerance=tolerance, **ENABLED), ("12:00", press("closeAll")),
        ("13:00", press("openAll")), DOWN, ("21:01", put("b.wind", None)), (time, put("dev.A", level)),
        (value, put("b.wind", False)), config=ALARMS, states=QUIET,
    )  # fmt: skip
    assert [entry[1:] for entry in result.drives[2:]] == ([] if moved else [(0, "catch_up")])
    assert result.row()["currentAction"] == ("Manu_Mode" if moved else "down")


def test_the_tolerance_after_an_alarm_and_not_while_running() -> None:
    result = alarm(held(), ("19:50", WIND), AN_HOUR, ("20:30", CALM), ("20:40", put("dev.A", 61)))
    assert result.drives[-1] == ("21:00", 100, "alarm_end")
    result = run(shutter(typeUp="off", typeDown="off"), ("12:00", press("closeAll")), ("15:00", move("A", 1)))
    assert result.row()["currentAction"] == "Manu_Mode"
