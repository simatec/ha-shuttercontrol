"""Functions together: awnings, the reasons of the drives, persons and everything switched on at once."""

from __future__ import annotations

from typing import Any

import pytest

from custom_components.shuttercontrol.core import reasons
from custom_components.shuttercontrol.core.adapter import RUNTIME_FIELDS

from .test_pause_sleep import CATCH_UP, GO_ON, NIGHT, PAUSE, SUN
from .test_waiting_drives import ALARMS, ENABLED, QUIET
from .virtual import World, day, move, press, put, restart, shutter, switch, window

# ---- awnings ---------------------------------------------------------------------------------------------


def awning(**settings: Any) -> dict[str, Any]:
    """0 = retracted, 100 = extended. The sun shines from 11:05 to 15:10."""
    return shutter(**{
        "typeUp": "off", "typeDown": "off", **SUN, "deviceType": "awning", "heightUp": "0", "heightDown": "0",
        "heightDownSun": "100", "awningAlarmHold": "15", **ENABLED, **settings,
    })  # fmt: skip


RETRACTED = QUIET | {"dev.A": 0}
EXTENDED = ("11:05", 100, reasons.SUN_START)


def test_awning_without_the_settings() -> None:
    result = day(awning(), begin="2:00", states=RETRACTED, config=ALARMS)
    assert result.drives == [EXTENDED, ("15:10", 0, reasons.SUN_END)]


def test_awning_condition_elevation_and_delay() -> None:
    result = day(awning(sunConditionEntity="b.c"), ("13:02", put("b.c", "off")), begin="2:00",
                 states=RETRACTED | {"b.c": "on"}, config=ALARMS)  # fmt: skip
    assert result.drives == [EXTENDED, ("13:02", 0, reasons.SUN_END)]
    result = day(awning(sunElevationMax="58"), begin="2:00", end="13:00", states=RETRACTED, config=ALARMS)
    assert result.drives == [EXTENDED, ("12:05", 0, reasons.SUN_END)]
    result = day(awning(sunProtectStartDely="30"), begin="2:00", end="13:00", states=RETRACTED, config=ALARMS)
    assert result.drives == [("11:35", 100, reasons.SUN_START)]


@pytest.mark.parametrize("alarm", ["b.wind", "b.rain", "b.fire", "b.frost"])
@pytest.mark.parametrize("paused", [False, True])
def test_awning_retracts_with_every_alarm(alarm: str, paused: bool) -> None:
    result = day(
        awning(manualHoldsUp=True, sleepEntity="b.s"), ("12:00", switch("control.pause", paused)),
        ("12:10", put(alarm, True)), begin="2:00", states=RETRACTED | {"b.s": "on"}, config=ALARMS,
    )  # fmt: skip
    assert [entry[:2] for entry in result.drives] == [("11:05", 100), ("12:10", 0)]


def test_awning_and_sleep() -> None:
    """The end of the sun protection retracts the awning, that is the safe position."""
    result = day(awning(sleepEntity="b.s"), begin="2:00", states=RETRACTED | {"b.s": "on"}, config=ALARMS)
    assert result.drives == [EXTENDED, ("15:10", 0, reasons.SUN_END)]


def test_awning_and_pause() -> None:
    result = day(awning(), ("12:00", PAUSE), ("16:00", GO_ON), begin="2:00", states=RETRACTED, config=ALARMS)
    assert result.drives == [EXTENDED, ("16:00", 0, reasons.SUN_END)]


def test_awning_after_an_alarm_is_not_extended_by_a_catch_up() -> None:
    row = awning(typeUp="living", typeDown="living")
    result = day(
        row, ("12:00", put("b.wind", True)), ("12:01", PAUSE), ("13:00", put("b.wind", False)), ("13:01", GO_ON),
        begin="2:00", end="13:10", states=RETRACTED, config=ALARMS | CATCH_UP,
    )  # fmt: skip
    assert result.drives[-1][1] == 0


def test_awning_and_manual_mode() -> None:
    row = awning(typeDown="living", manualHoldsDown=True, manualEnd="60")
    result = day(row, ("20:30", move("A", 60)), begin="16:00", states=RETRACTED, config=ALARMS)
    assert result.drives == [("21:30", 0, reasons.MANUAL_END)]
    result = day(row, ("20:30", move("A", 60)), ("20:40", put("b.wind", True)), begin="16:00", end="20:50",
                 states=RETRACTED, config=ALARMS)  # fmt: skip
    assert [entry[:2] for entry in result.drives] == [("20:40", 0)]


def test_awning_ignores_never_raise() -> None:
    row = awning(typeDown="living", neverRaiseOnClose=True)
    result = day(row, begin="12:00", states=QUIET | {"dev.A": 100}, config=ALARMS)
    assert result.drives[-1][1] == 0


# ---- persons ---------------------------------------------------------------------------------------------


class Panel(World):
    """The runtime tells the core about a drive in the panel."""

    def external(self, event: dict[str, Any]) -> None:
        if "move" in event:
            self.adapter.on_person_drive(event["move"][0])
        super().external(event)


def test_a_drive_in_the_panel_counts_at_once(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("tests.core.virtual.World", Panel)
    rows = [shutter(name, typeUp="off") for name in "AB"]
    # in the direction of the closing: only the panel can tell that this was a person
    result = day(rows, ("21:00:05", move("B", 70)), begin="2:00")
    assert result.level("B") == 70


def test_a_slow_shutter_is_no_person() -> None:
    device = {"*": {"run": 60, "steps": 5}}
    row = shutter(manualHoldsDown=True, manualHoldsUp=True)
    result = day(row, begin="2:00", states=NIGHT, device=device)
    assert [entry[1] for entry in result.drives] == [100, 0]


# ---- reasons ---------------------------------------------------------------------------------------------


def test_the_host_is_told_before_the_state_is_written() -> None:
    order: list[str] = []

    class Recorder(World):
        def write(self, state_id: str, val: Any, ack: bool, from_: str) -> None:
            if state_id.endswith("shutters.autoState.A") and self.reasons:
                order.append(f"{len(self.reasons)} {val}")
            super().write(state_id, val, ack, from_)

    from .virtual import MONDAY, TIMES, scenario

    Recorder(scenario("order", MONDAY, "2:00", "21:01", [shutter()], [], dict(TIMES), NIGHT)).run()
    assert order == ["1 up", "2 down"]


def test_all_reasons_have_a_name() -> None:
    assert len(set(reasons.REASONS)) == len(reasons.REASONS)
    assert set(reasons.ALARM_REASONS.values()) <= set(reasons.REASONS)


# ---- several functions -----------------------------------------------------------------------------------


EVERYTHING = {
    "manualHoldsUp": True, "manualHoldsDown": True, "manualEnd": "60", "sleepEntity": "b.s", "pauseEntity": "b.p",
    "neverRaiseOnClose": True, "sunProtectStartDely": "10", "sunConditionEntity": "b.c", "sunElevationMin": "10",
    "sunElevationMax": "80", "tolerance": "2",
}  # fmt: skip
OFF = QUIET | NIGHT | {"b.s": "off", "b.p": "off", "b.c": "on", "win.A": "0"}


def test_everything_switched_on_without_an_event() -> None:
    row = window(**EVERYTHING, **SUN, **ENABLED)
    result = day(row, begin="2:00", states=OFF, config=ALARMS | CATCH_UP | {"catchUp": True})
    assert result.drives == [
        ("07:00", 100, "schedule"), ("11:15", 30, "sun_protection_start"), ("15:10", 100, "sun_protection_end"),
        ("21:00", 0, "schedule"),
    ]  # fmt: skip


def test_manual_mode_ends_in_a_pause_while_somebody_sleeps_during_a_storm() -> None:
    """Each function only gives the drive on to the next one, it is done when the last one has ended."""
    row = shutter(**EVERYTHING, **ENABLED)
    ends = {
        "alarm": put("b.wind", False), "pause": put("b.p", "off"), "sleep": put("b.s", "off")
    }  # fmt: skip
    for order in (("alarm", "pause", "sleep"), ("pause", "sleep", "alarm"), ("sleep", "alarm", "pause")):
        result = day(
            row, ("6:30", move("A", 20)), ("6:40", put("b.s", "on")), ("6:45", put("b.p", "on")),
            ("6:50", put("b.wind", True)),
            *[(f"{hour}:00", ends[name]) for hour, name in zip((8, 9, 10), order, strict=True)],
            begin="2:00", end="11:00", states=OFF, config=ALARMS | CATCH_UP,
        )  # fmt: skip
        assert result.level() == 100, order
        assert [entry[1] for entry in result.drives if entry[0] < "10:00"] in ([60], [60, 20]), order


def test_a_storm_during_sleep_returns_to_the_closed_position() -> None:
    result = day(
        shutter(sleepEntity="b.s", **ENABLED), ("6:30", put("b.wind", True)), ("8:00", put("b.wind", False)),
        ("9:00", put("b.s", "off")), begin="2:00", end="10:00", states=OFF | {"b.s": "on"}, config=ALARMS,
    )  # fmt: skip
    assert result.drives == [("06:30", 60, "alarm_wind"), ("08:00", 0, "alarm_end"), ("09:00", 100, "sleep_end")]


def test_restart_keeps_what_the_functions_need() -> None:
    assert {"dueAction", "dueLevel", "dueTime", "dueMissed", "manualSince"} <= set(RUNTIME_FIELDS)
    result = day(
        shutter(sleepEntity="b.s"), ("8:00", restart()), ("8:30", restart()), ("9:00", put("b.s", "off")),
        begin="2:00", end="10:00", states=NIGHT | {"b.s": "on"},
    )  # fmt: skip
    assert result.drives == [("09:00", 100, "sleep_end")]


def test_a_button_in_a_pause_wins_over_the_missed_drive() -> None:
    result = day(
        shutter(typeUp="off"), ("20:00", PAUSE), ("21:30", press("openAll")), ("22:00", GO_ON),
        begin="2:00", states={"dev.A": 50}, config=CATCH_UP,
    )  # fmt: skip
    assert result.drives == [("21:30", 100, "button")]


def test_without_the_functions_nothing_new_is_written() -> None:
    result = day(window(**ENABLED), ("12:00", put("win.A", "2")), begin="2:00", states=OFF, config=ALARMS)
    text = str(result.world.states["shuttercontrol.0.shutters.currentStates"].val)
    assert "due" not in text
    assert "manualSince" not in text


# ---- heights the other way round, unloading --------------------------------------------------------------


def inverted(**settings: Any) -> dict[str, Any]:
    """0 = open, 100 = closed."""
    return shutter(**{"heightUp": "0", "heightDown": "100", "heightDownSun": "70", **settings})


@pytest.mark.parametrize(
    ("row", "events", "states", "expected"),
    [
        (inverted(sleepEntity="b.s"), [("9:00", put("b.s", "off"))], {"b.s": "on"}, ("09:00", 0, "sleep_end")),
        (inverted(), [("6:00", PAUSE), ("9:00", GO_ON)], {}, ("09:00", 0, "pause_end")),
        (inverted(manualHoldsUp=True, manualEnd="180"), [("6:30", move("A", 80))], {}, ("09:30", 0, "manual_end")),
        (inverted(), [("6:30", restart(down=5400))], {}, ("08:00", 0, "catch_up")),
    ],
    ids=["sleep", "pause", "manual", "catch up"],
)
def test_inverted_heights(row: Any, events: list[Any], states: dict[str, Any], expected: Any) -> None:
    result = day(row, *events, begin="2:00", end="12:00", states={"dev.A": 100, **states},
                 config=CATCH_UP | {"catchUp": True})  # fmt: skip
    assert result.drives == [expected]


def test_no_drive_after_unloading() -> None:
    rows = [
        shutter("A", manualHoldsUp=True, manualEnd="60"),
        shutter("B", typeUp="off", typeDown="off", **SUN, sunProtectStartDely="60"),
    ]
    # the integration is stopped while both timers run and starts again after the end of the test
    result = day(
        rows, ("11:00", move("A", 20)), ("11:30", restart(down=36000)), begin="2:00", end="20:00", states={"dev.A": 0}
    )  # fmt: skip
    assert [entry for entry in result.drives if entry[1] > "11:00"] == []
