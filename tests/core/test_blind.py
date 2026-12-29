"""Venetian blinds: a shutter with slats. Two situations can have the same position and other slats."""

from __future__ import annotations

from collections.abc import Generator
from datetime import datetime
from typing import Any
from unittest.mock import patch

import pytest

from custom_components.shuttercontrol.core.blind import (
    action_at,
    blind_number,
    is_blind,
    slats,
    travel_wait,
    ventilates,
)
from custom_components.shuttercontrol.core.level import level_tolerance
from custom_components.shuttercontrol.core.types import ShutterSettings

from .test_rules import random_day, violations
from .test_waiting_drives import ALARMS, ENABLED, QUIET
from .virtual import TIMES, TZ, Day, VirtualHost, day, move, press, put, restart, shutter, switch


class BlindHost(VirtualHost):
    """Notes the slats. A travel leaves them as requested, like the driver does it."""

    @property
    def tilts(self) -> dict[str, float]:
        return self.world.__dict__.setdefault("tilts", {})

    def _turn(self, row: ShutterSettings, level: Any, tilt: float | None) -> None:
        self.world.__dict__.setdefault("commands", []).append((self.world.now, row["shutterName"], level, tilt))
        if tilt is not None:
            self.tilts[row["name"]] = tilt

    async def drive_blind(self, row: ShutterSettings, level: Any, tilt: float | None) -> None:
        self._turn(row, level, tilt)
        await self.set_foreign_state(row["name"], level, False)

    async def tilt_blind(self, row: ShutterSettings, tilt: float | None) -> bool:
        if tilt is None or self.tilts.get(row["name"]) == tilt:
            return False
        self._turn(row, None, tilt)
        return True

    def blind_tilt(self, row: ShutterSettings) -> float | None:
        return self.tilts.get(row["name"])


@pytest.fixture(autouse=True)
def blind_host() -> Generator[None]:
    with patch("virtual_host.VirtualHost", BlindHost):
        yield


SUN = {
    "type": "only outside temperature", "outsideTempSensor": "t.o", "tempOutside": "23", "hysteresisOutside": "5",
    "heightDownSun": "0",
}  # fmt: skip
HOT, COLD = put("t.o", 30), put("t.o", 10)
CLOSED = {"dev.A": 0}
WINDOW = {
    "triggerID": "win.A", "triggerState": "0", "triggerStateTilted": "1", "triggerChange": "upDown",
    "triggerDrive": "100", "triggerDriveTildet": "0", "autoDrive": "onlyUp", "driveAfterClose": True,
}  # fmt: skip
# the slats do everything, the blind always is down
SLATS = {"heightUp": "0", "blindTiltUp": "100"}


def blind(**settings: Any) -> dict[str, Any]:
    """Closed and sun protection have the same position, the panel suggests it."""
    return shutter(**{"deviceType": "blind", **SUN, **settings})


def run(row: dict[str, Any], *events: Any, **more: Any) -> Day:
    states = {**QUIET, **CLOSED, "t.o": 10, "win.A": "0", "b.pause": "off", "b.sleep": "off", **more.pop("states", {})}
    config = {**ALARMS, "pauseEntity": "b.pause", **more.pop("config", {})}
    return day(row, *events, **{"begin": "2:00", "states": states, "config": config, **more})


def commands(result: Day) -> list[tuple[str, Any, Any]]:
    """Commands as "HH:MM", position (None: only the slats) and tilt."""
    return [
        (datetime.fromtimestamp(ms / 1000, TZ).strftime("%H:%M"), level, tilt)
        for ms, _, level, tilt in result.world.__dict__.get("commands", [])
    ]


def state(result: Day) -> tuple[Any, Any, Any]:
    """Action, position, tilt at the end."""
    return result.row()["currentAction"], result.level(), result.world.__dict__.get("tilts", {}).get("dev.A")


# ---- values ----------------------------------------------------------------------------------------------


def settings(**values: Any) -> ShutterSettings:
    return ShutterSettings({
        "deviceType": "blind", "heightUp": "100", "heightDown": "0", "heightDownSun": "30", "blindTiltUp": "90",
        "blindTiltVent": "70", **values,
    })  # fmt: skip


@pytest.mark.parametrize(
    ("action", "level", "tilt"),
    [
        ("up", 100, 90), ("up", 0, 90), ("down", 0, 0), ("middle", 50, 0), ("Xmas", 20, 0), ("frost", 80, 0),
        ("sunProtect", 30, 50), ("manu_sunProtect", 0, 50), ("sunProtect", 0, 50), ("triggered", 0, 70),
        ("triggered_Tilted", 50, 70), ("wind1", 100, 90), ("wind2", 60, 90), ("rain", 0, 0), ("fire", 100, 90),
        ("Manu_Mode", 0, None), ("none", 0, 0), ("none", 100, 90), ("none", 30, 50), ("none", 45, None),
        (None, 100, 90), ("OpenInSunProtect", 100, 90),
    ],
)  # fmt: skip
def test_slats(action: Any, level: int, tilt: int | None) -> None:
    assert slats(settings(), action, level) == tilt


def test_defaults() -> None:
    """A row without the settings, e.g. changed to a blind by an import."""
    row = ShutterSettings({"deviceType": "blind", "heightUp": "100", "heightDown": "0", "heightDownSun": "30"})
    assert is_blind(row)
    assert [slats(row, action, 0) for action in ("up", "down", "sunProtect", "triggered")] == [None, 0, 50, None]
    assert (travel_wait(row), level_tolerance(row)) == (60, 3)
    assert level_tolerance(ShutterSettings({"deviceType": "shutter"})) == 2
    assert level_tolerance(ShutterSettings({"deviceType": "blind", "tolerance": "1"})) == 1
    assert travel_wait(ShutterSettings({"blindTiltWait": "x"})) == 60
    assert not is_blind(ShutterSettings({}))
    assert blind_number(ShutterSettings({"blindTiltDown": ""}), "blindTiltDown") is None


def test_alarm_level_of_a_blind_that_is_always_down() -> None:
    assert slats(settings(heightUp="0"), "wind1", 0) == 90


def test_action_at() -> None:
    row = settings(heightDownSun="0", currentAction="down")
    assert action_at(row, 0, 48) == "sunProtect"
    assert action_at(row, 0, 3) == "down"
    assert action_at(row, 0, None) == "down"
    assert action_at(row, 100, 3) == "up"
    assert action_at(row, 60, 3) is None
    assert action_at(settings(heightDownSun="0", currentAction="manu_sunProtect"), 0, 0, keep=True) == "sunProtect"


def test_ventilates() -> None:
    row = settings()
    assert ventilates(row, 0, "down")
    assert ventilates(row, 30, "sunProtect")
    assert not ventilates(row, 100, "up")
    assert not ventilates(row, 0, "triggered")
    assert not ventilates(row, 0, "Manu_Mode")
    assert not ventilates(settings(blindTiltVent=""), 0, "down")
    assert not ventilates(settings(deviceType="shutter"), 0, "down")


# ---- same position, other slats --------------------------------------------------------------------------


def test_day() -> None:
    """Opened, sun protection until the evening, closed: the last step only turns the slats."""
    result = run(blind(KeepSunProtect=True), ("12:00", HOT))
    assert commands(result) == [("07:00", 100, None), ("12:00", 0, 50), ("21:00", None, 0)]
    assert result.drives == [("07:00", 100, "schedule"), ("12:00", 0, "sun_protection_start"), ("21:00", 0, "schedule")]
    assert state(result) == ("down", 0, 0)
    assert result.row()["lastAutoAction"] == "Down_LivingTime"


def test_sun_protection_ends() -> None:
    result = run(blind(), ("12:00", HOT), ("14:00", COLD), end="16:00")
    assert commands(result) == [("07:00", 100, None), ("12:00", 0, 50), ("14:00", 100, None)]


def test_blind_that_is_always_down() -> None:
    """Sun protection starts and ends without any travel."""
    result = run(blind(**SLATS), ("12:00", HOT), ("14:00", COLD))
    assert commands(result) == [("07:00", None, 100), ("12:00", None, 50), ("14:00", None, 100), ("21:00", None, 0)]
    reasons = [entry[2] for entry in result.drives]
    assert reasons == ["schedule", "sun_protection_start", "sun_protection_end", "schedule"]
    assert state(result) == ("down", 0, 0)


def test_blind_that_is_always_down_is_not_opened_by_the_sun_at_night() -> None:
    result = run(blind(**SLATS), ("1 1:00", HOT), ("1 4:00", COLD), end="1 6:30")
    assert commands(result) == [("07:00", None, 100), ("21:00", None, 0)]


@pytest.mark.parametrize("area", ["sunset", "goldenhour", "lightsensor", "elevation", "sleep"])
@pytest.mark.parametrize("never", [False, True])
def test_every_closing(area: str, never: bool) -> None:
    row = blind(typeDown=area, elevation="5", neverRaiseOnClose=never, KeepSunProtect=True)
    result = run(
        row, ("12:00", HOT), ("21:30", put("lux", 0)), end="23:00",
        config={"lightsensorUpDown": "lux", "driveDelayUpAstro": 0}, states={"lux": 1000},
    )  # fmt: skip
    assert [entry[1:] for entry in commands(result)] == [(100, None), (0, 50), (None, 0)]
    assert state(result) == ("down", 0, 0)


@pytest.mark.parametrize("area", ["sunrise", "goldenhour End", "lightsensor", "sleep"])
def test_every_opening(area: str) -> None:
    result = run(
        blind(typeUp=area, **SLATS), ("6:50", put("lux", 1000)), end="12:00",
        config={"lightsensorUpDown": "lux", "driveDelayUpAstro": 0}, states={"lux": 0},
    )  # fmt: skip
    assert [entry[1:] for entry in commands(result)] == [(None, 100)]
    assert state(result) == ("up", 0, 100)


def test_late_closing() -> None:
    config = {"LateAllDown": True, "LateAllDownTime": "22:00"}
    row = blind(typeDown="off", LateDown=True, KeepSunProtect=True)
    result = run(row, ("12:00", HOT), config=config)
    assert commands(result)[2:] == [("22:00", None, 0)]
    assert result.drives[-1][2] == "late_closing"
    # closed already: nothing happens, also when a person has turned the slats
    assert commands(run(blind(LateDown=True), config=config)) == [("07:00", 100, None), ("21:00", 0, 0)]


@pytest.mark.parametrize(("closed", "tilt"), [(True, 0), (False, 100)])
def test_alarm_in_the_night_of_a_blind_that_is_always_down(closed: bool, tilt: int) -> None:
    """After the reset at 02:30 it is still known whether the slats were closed."""
    row = blind(**SLATS, **ENABLED, **({} if closed else {"typeDown": "off"}))
    result = run(row, ("1 4:00", put("b.wind", True)), ("1 4:10", put("b.wind", False)), end="1 6:00")
    assert commands(result)[-2:] == [("04:00", 60, 100), ("04:10", 0, tilt)]


def test_window_over_the_reset() -> None:
    row = blind(**WINDOW, blindTiltVent="60")
    result = run(row, ("23:00", put("win.A", "1")), ("1 4:00", put("win.A", "0")), end="1 5:00")
    assert commands(result)[-2:] == [("23:00", None, 60), ("04:00", None, 0)]


def test_buttons() -> None:
    result = run(
        blind(typeUp="off", typeDown="off"), ("10:00", press("sunProtect")), ("11:00", press("closeAll")),
        ("12:00", press("sunProtect")), ("13:00", press("openAll")), ("14:00", press("closeAll")),
        ("15:00", press("closeAll")), states={"dev.A": 100},
    )  # fmt: skip
    assert commands(result) == [
        ("10:00", 0, 50), ("11:00", None, 0), ("12:00", None, 50), ("13:00", 100, None), ("14:00", 0, 0),
    ]  # fmt: skip


@pytest.mark.parametrize(("never", "reported", "drives"), [(False, 5, 1), (True, 5, 1), (False, 15, 1), (True, 15, 0)])
def test_moved_a_little_by_a_person(never: bool, reported: int, drives: int) -> None:
    """The runtime tells that the closed blind is not where it was sent. neverRaiseOnClose does not open it for that."""
    heights = {"heightUp": "0", "heightDown": "10"} if reported == 5 else {"heightUp": "100", "heightDown": "20"}
    row = blind(typeUp="off", LateDown=False, neverRaiseOnClose=never, **heights)
    with patch.object(BlindHost, "blind_displaced", lambda host, row, level, tilt: reported):
        result = run(row, states={"dev.A": int(row["heightDown"])})
    sent = [entry for entry in commands(result) if entry[1] is not None]
    assert len(sent) == drives


# ---- alarms ----------------------------------------------------------------------------------------------


@pytest.mark.parametrize("sun", [True, False])
def test_alarm(sun: bool) -> None:
    """Back to the slats of the situation before."""
    row = blind(**ENABLED, blindTiltUp="80")
    begin, end = ("12:00", "12:30") if sun else ("22:00", "22:30")
    events = (("9:00", HOT if sun else COLD), (begin, put("b.wind", True)), (end, put("b.wind", False)))
    result = run(row, *events, end="14:00" if sun else "23:00")
    assert commands(result)[-2:] == [(begin, 60, 80), (end, 0, 50 if sun else 0)]


def test_alarm_at_the_closed_position() -> None:
    row = blind(**ENABLED, blindTiltUp="80", KeepSunProtect=True)
    events = (("12:00", HOT), ("13:00", put("b.wind", True)), ("14:00", put("b.wind", False)))
    result = run(row, *events, config={"alarmWind1Level": 0}, end="15:00")
    assert commands(result)[1:] == [("12:00", 0, 50), ("13:00", None, 0), ("14:00", None, 50)]
    assert state(result) == ("sunProtect", 0, 50)


def test_closing_during_an_alarm() -> None:
    """The sun protection was interrupted, meanwhile it became night."""
    row = blind(**ENABLED, KeepSunProtect=True)
    result = run(row, ("12:00", HOT), ("20:30", put("b.wind", True)), ("21:30", put("b.wind", False)))
    assert commands(result)[-1] == ("21:30", 0, 0)
    assert state(result) == ("down", 0, 0)


# ---- window ----------------------------------------------------------------------------------------------


def test_window_ventilates_with_the_slats() -> None:
    row = blind(**WINDOW, blindTiltVent="60")
    result = run(row, ("22:00", put("win.A", "1")), ("22:20", put("win.A", "0")))
    assert commands(result)[-2:] == [("22:00", None, 60), ("22:20", None, 0)]
    assert [entry[2] for entry in result.drives[-2:]] == ["window_open", "window_closed"]
    assert state(result) == ("down", 0, 0)


def test_window_without_slats_changes_nothing() -> None:
    result = run(blind(**WINDOW), ("22:00", put("win.A", "1")), ("22:20", put("win.A", "0")))
    assert commands(result) == [("07:00", 100, None), ("21:00", 0, 0)]


def test_window_during_the_sun_protection() -> None:
    row = blind(**WINDOW, blindTiltVent="80", KeepSunProtect=True)
    result = run(row, ("12:00", HOT), ("13:00", put("win.A", "1")), ("13:20", put("win.A", "0")), end="14:00")
    assert commands(result)[1:] == [("12:00", 0, 50), ("13:00", None, 80), ("13:20", None, 50)]
    assert state(result) == ("sunProtect", 0, 50)


def test_window_open_in_the_evening() -> None:
    """The closing only turns the slats, it is blocked and made up for like the one of a shutter."""
    row = blind(**{**WINDOW, "triggerChange": "off", "autoDrive": "off"}, KeepSunProtect=True)
    events = (("12:00", HOT), ("20:00", put("win.A", "2")), ("22:00", put("win.A", "0")))
    result = run(row, *events)
    assert commands(result)[2:] == [("22:00", None, 0)]
    assert state(result) == ("down", 0, 0)
    result = run({**row, "driveAfterClose": False}, *events)
    assert commands(result)[2:] == []


def test_closing_with_a_ventilated_room() -> None:
    row = blind(**WINDOW, useOpenWindowLevel=True, blindTiltVent="60")
    result = run(row, ("20:00", put("win.A", "1")), ("22:00", put("win.A", "0")))
    assert commands(result)[1:] == [("21:00", 0, 0), ("21:01", None, 60), ("22:00", None, 0)]
    assert state(result) == ("down", 0, 0)


# ---- pause, sleep, manual mode ---------------------------------------------------------------------------


@pytest.mark.parametrize("catch_up", [True, False])
def test_pause(catch_up: bool) -> None:
    events = (("12:00", HOT), ("20:00", put("b.pause", "on")), ("22:00", put("b.pause", "off")))
    result = run(blind(KeepSunProtect=True), *events, config={"pauseCatchUp": catch_up})
    assert commands(result)[2:] == ([("22:00", None, 0)] if catch_up else [])


def test_sleep_blocks_opened_slats() -> None:
    row = blind(**SLATS, sleepEntity="b.sleep")
    result = run(row, ("9:00", put("b.sleep", "off")), states={"b.sleep": "on"}, end="10:00")
    assert commands(result) == [("09:00", None, 100)]
    assert result.drives == [("09:00", 0, "sleep_end")]


def test_catch_up_after_a_restart() -> None:
    result = run(blind(KeepSunProtect=True), ("12:00", HOT), ("20:50", restart(down=1800)), config={"catchUp": True})
    assert commands(result)[2:] == [("21:20", None, 0)]
    assert result.drives[-1][2] == "catch_up"


def test_manual_mode_and_its_end() -> None:
    row = blind(manualEnd="60", KeepSunProtect=True)
    result = run(row, ("12:00", HOT), ("13:00", move("A", 60)), end="15:00")
    assert commands(result)[1:] == [("12:00", 0, 50), ("14:00", 0, 50)]
    assert state(result) == ("sunProtect", 0, 50)


@pytest.mark.parametrize("kind", ["off", "only outside temperature"])
def test_automatic_button_with_half_open_slats_in_the_evening(kind: str) -> None:
    """Closed, slats at 50 by a person: no sun protection, so the schedule still opens in the morning."""
    row = blind(type=kind, typeUp="sunrise", typeDown="off")
    slats = {"begin": "1:00", "states": {"t.o": 10}}
    events = [("1:10", press("sunProtect")), ("3:01", press("autoAll"))]
    # the reset of the night in between forgets the action
    assert state(run(row, *events, end="4:00", **slats))[:2] == ("down", 0)
    assert run(row, *events, end="12:00", **slats).level() == 100


def test_action_at_without_sun_protection() -> None:
    assert action_at(settings(type="off", heightDownSun="0", currentAction="none"), 0, 50) == "down"
    # opened and closed are the same position, the sun protection has another one
    always_down = settings(type="off", heightUp="0", heightDownSun="30", currentAction="none")
    assert action_at(always_down, 0, 50) in ("up", "down")


def test_block_manu_mode_knows_the_slats() -> None:
    """Driven to the closed position by a person: the tilt tells whether it is the night or the sun protection."""
    result = run(blind(), ("12:00", move("A", 0)), config={"blockManuMode": True}, end="13:00")
    assert result.row()["currentAction"] == "down"


def test_switch_of_the_pause_of_one_blind() -> None:
    events = (("12:00", HOT), ("20:00", switch("shutters.pause.A", True)))
    assert commands(run(blind(KeepSunProtect=True), *events))[2:] == []


def test_intermediate_and_heat_protection() -> None:
    row = blind(betweenPosition=True, betweenPositionLevel="40")
    result = run(row, config={"betweenPositionTime": "22:00"})
    assert commands(result)[1:] == [("21:00", 40, 0), ("22:00", 0, 0)]


# ---- blinds and shutters ---------------------------------------------------------------------------------


def positions(result: Day, name: str) -> list[tuple[int, Any]]:
    """Real positions without repetitions."""
    found: list[tuple[int, Any]] = []
    for ms, value in result.world.history.get(f"dev.{name}.real", []):
        if not found or found[-1][1] != value:
            found.append((ms, value))
    return found


@pytest.mark.parametrize("seed", range(60))
def test_position_like_a_shutter(seed: int) -> None:
    """With an own position for every situation a blind travels exactly like a shutter."""
    rows, config, events, states = random_day(seed)
    common: dict[str, Any] = {"begin": "2:00", "end": "1 23:30", "states": states, "config": config}
    expected = day([{**row, "tolerance": "2"} for row in rows], *events, **common)
    result = day([{**row, "tolerance": "2", "deviceType": "blind"} for row in rows], *events, **common)
    for name in "AB":
        real, wanted = positions(result, name), positions(expected, name)
        assert [value for _, value in real] == [value for _, value in wanted]
        # a shutter gets the same position twice, that restarts the simulated travel of 20 seconds
        assert all(abs(left[0] - right[0]) <= 20_200 for left, right in zip(real, wanted, strict=True))
        assert result.row(name)["currentAction"] == expected.row(name)["currentAction"]


@pytest.mark.parametrize("seed", range(120))
def test_rules_of_blinds(seed: int) -> None:
    """Everything at one position: no rule is broken, and the slats belong to the action."""
    rows, config, events, states = random_day(seed)
    config = TIMES | config
    for row in rows:
        row.update(deviceType="blind", blindTiltUp="100", blindTiltVent="70", heightDown="0", heightDownSun="0")
        if seed % 3 == 0:
            row.update(SLATS)
    # a person moves the blind but not its slats
    events = [event for event in events if "move" not in event[1]]
    result = day(rows, *events, begin="2:00", end="1 23:30", states=states, config=config)
    assert not [text for text in violations(result) if "locked out" not in text or seed % 3]
    for name in "AB":
        row = result.row(name)
        wanted = slats(row, row["currentAction"], row["currentHeight"])
        tilt = result.world.__dict__.get("tilts", {}).get(f"dev.{name}")
        # a blocked opening is known as "up" already
        known = row["currentAction"] != "none" and row.stored_drive is None and wanted is not None
        if known and any(entry[1] == name for entry in result.world.__dict__.get("commands", [])):
            assert tilt == wanted, (name, row["currentAction"], commands(result)[-4:])
