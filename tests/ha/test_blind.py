"""Venetian blinds with the real core: driven like a shutter, the slats are turned when the travel is over."""

from __future__ import annotations

from collections.abc import AsyncGenerator, Callable
from datetime import datetime
import logging
from typing import Any

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
    async_fire_time_changed,
)
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.shuttercontrol.const import EVENT_MOVED
from homeassistant.const import EVENT_LOGBOOK_ENTRY
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util

from .conftest import make_entry, settle, setup, shutter

BLIND = "cover.office"
TILT = "cover.office_slats"
WIND = "binary_sensor.wind"
WINDOW = "binary_sensor.window"
WARM = "sensor.outside"


class SimulatedBlind:
    """A blind that travels 20 % and turns 25 % in a second. A travel closes or opens its slats."""

    def __init__(self, hass: HomeAssistant, position: int = 100, tilt: int | None = 100, features: int = 255) -> None:
        """Register the services and report the position."""
        self.hass = hass
        self.position = self.target = position
        self.tilt = self.tilt_target = tilt
        self.features = features
        # entity of the slats, its value is the tilt
        self.tilt_entity: str | None = None
        # behaviour
        self.available = True
        self.reports_position = True
        self.reports_tilt = True
        self.reports_moving = True
        self.assumed_state = False
        self.slow = 20
        # turning the slats changes the position, and tells that the blind moves
        self.shift = 0
        self.moves_while_tilting = False
        # number of the next commands that are lost / raise an error
        self.lost_tilts = 0
        self.travel_errors = 0
        self.log: list[tuple[str, Any]] = []
        self.violations: list[str] = []
        for service, key in (
            ("set_cover_position", "position"),
            ("set_cover_tilt_position", "tilt_position"),
            ("open_cover", None),
            ("close_cover", None),
            ("stop_cover", None),
        ):
            hass.services.async_register("cover", service, self._handler(service, key))
        for domain in ("number", "input_number"):
            hass.services.async_register(domain, "set_value", self._handler("number", "value"))
        self.report()

    def _handler(self, service: str, key: str | None) -> Callable[[ServiceCall], None]:
        @callback
        def handle(call: ServiceCall) -> None:
            if service == "stop_cover":
                self.log.append(("stop", None))
                self.stop()
            elif service in ("set_cover_tilt_position", "number") or call.data["entity_id"] == self.tilt_entity:
                self.on_tilt(call.data[key or ""])
            else:
                self.on_drive({"open_cover": 100, "close_cover": 0}.get(service, call.data.get("position")))

        return handle

    @property
    def moving(self) -> bool:
        """The blind travels."""
        return self.position != self.target

    def stop(self) -> None:
        """Stop where it is."""
        self.target = self.position
        self.report()

    def on_tilt(self, value: Any) -> None:
        """Command for the slats."""
        self.log.append(("tilt", value))
        if self.moving:
            self.violations.append(f"tilt {value} while travelling")
        if self.lost_tilts:
            self.lost_tilts -= 1
            return
        self.turn(value)

    def turn(self, value: Any) -> None:
        """Turn the slats, also by the remote control."""
        if self.shift and value != self.tilt:
            moved = self.position + (self.shift if value > self.tilt else -self.shift)
            self.position = self.target = max(0, min(100, moved))
        self.tilt_target = value

    def on_drive(self, value: Any) -> None:
        """Command for the position."""
        self.log.append(("drive", value))
        if self.travel_errors:
            self.travel_errors -= 1
            raise HomeAssistantError("bus is busy")
        self.go(value)

    def go(self, value: Any) -> None:
        """Travel, also by the remote control."""
        self.target = value
        self.report()

    def step(self) -> None:
        """One second."""
        before = self.position, self.tilt, self.moving
        if self.moving:
            if self.tilt is not None:
                self.tilt = self.tilt_target = 0 if self.target < self.position else 100
            self.position += max(-self.slow, min(self.slow, self.target - self.position))
        elif self.tilt is not None:
            self.tilt += max(-25, min(25, self.tilt_target - self.tilt))
        if before != (self.position, self.tilt, self.moving):
            self.report()

    def report(self) -> None:
        """Write the states."""
        if not self.available:
            self.hass.states.async_set(BLIND, "unavailable")
            return
        attributes: dict[str, Any] = {"supported_features": self.features, "device_class": "blind"}
        if self.reports_position:
            attributes["current_position"] = self.position
        if self.reports_tilt and self.tilt is not None and self.tilt_entity is None:
            attributes["current_tilt_position"] = self.tilt
        if self.assumed_state:
            attributes["assumed_state"] = True
        state = "open" if self.position else "closed"
        if self.moving and self.reports_moving:
            state = "opening" if self.target > self.position else "closing"
        elif self.moves_while_tilting and self.tilt != self.tilt_target:
            state = "opening" if self.tilt_target > self.tilt else "closing"
        self.hass.states.async_set(BLIND, state, attributes)
        if self.tilt_entity and self.tilt_entity.startswith("cover."):
            self.hass.states.async_set(
                self.tilt_entity, "open", {"supported_features": 15, "current_position": self.tilt}
            )
        elif self.tilt_entity:
            self.hass.states.async_set(self.tilt_entity, str(self.tilt_target), {"min": -90, "max": 90})

    def take(self) -> list[tuple[str, Any]]:
        """Commands since the last call."""
        log, self.log = self.log, []
        return log


class Office:
    """A running integration with one blind."""

    def __init__(self, hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
        """Nothing is set up yet."""
        self.hass = hass
        self.freezer = freezer
        self.entry: MockConfigEntry | None = None
        self.blind: SimulatedBlind | None = None

    async def start(self, blind: SimulatedBlind, config: dict[str, Any] | None = None, **row: Any) -> SimulatedBlind:
        """Set up the integration."""
        self.blind = blind
        self.hass.states.async_set(WIND, "off")
        self.entry = await setup(self.hass, make_entry(office(**row), **{"alarmWind1": WIND, **(config or {})}))
        await self.run(12)
        blind.take()
        return blind

    async def run(self, seconds: int) -> None:
        """Let the time pass, second by second."""
        for _ in range(seconds):
            self.freezer.tick(1)
            self.blind.step()
            async_fire_time_changed(self.hass)
            await settle(self.hass)

    def press(self, button: str) -> None:
        """Press a button of the integration."""
        self.entry.runtime_data.async_user_command(f"control.{button}", True)

    @property
    def row(self) -> dict[str, Any]:
        """Settings with the runtime values."""
        return self.entry.runtime_data.adapter.shutter_settings[0]

    @property
    def shown(self) -> tuple[Any, Any]:
        """Action and level as the entities show it."""
        states = self.entry.runtime_data.states
        return states["shutters.autoState.Office"].val, states["shutters.autoLevel.Office"].val


def office(**values: Any) -> dict[str, Any]:
    """Return a blind as the panel suggests it: closed and sun protection are the same position."""
    return shutter(
        "Office",
        BLIND,
        **{
            "deviceType": "blind",
            "heightDownSun": "0",
            "tolerance": "3",
            "KeepSunProtect": False,
            "enableAlarmWind1": True,
            **values,
        },
    )


@pytest.fixture
async def site(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> AsyncGenerator[Office]:
    """Wednesday, 01.07.2026 12:00 in Berlin. At the end no rule may have been broken."""
    await hass.config.async_set_time_zone("Europe/Berlin")
    hass.config.latitude, hass.config.longitude = 52.5, 13.4
    freezer.move_to(datetime(2026, 7, 1, 12, 0, tzinfo=dt_util.get_default_time_zone()))
    office_ = Office(hass, freezer)
    yield office_
    if office_.entry is not None:
        await hass.config_entries.async_unload(office_.entry.entry_id)
    if office_.blind is not None:
        assert office_.blind.violations == []


async def test_travel_then_tilt(hass: HomeAssistant, site: Office) -> None:
    """The slats are turned after the standstill, and nothing of it is a manual drive."""
    blind = await site.start(SimulatedBlind(hass))
    site.press("sunProtect")
    await site.run(5)
    assert blind.log == [("drive", 0)]
    await site.run(4)
    assert blind.log == [("drive", 0), ("tilt", 50)]
    await site.run(150)
    assert blind.take() == [("drive", 0), ("tilt", 50)]
    assert (blind.position, blind.tilt, site.shown) == (0, 50, ("manu_sunProtect", 0))


async def test_same_position(hass: HomeAssistant, site: Office) -> None:
    """Sun protection -> closed -> sun protection only turn the slats."""
    blind = await site.start(SimulatedBlind(hass, position=0, tilt=0), typeUp="off")
    for button, tilt, action in (
        ("sunProtect", 50, "manu_sunProtect"), ("closeAll", 0, "down"), ("sunProtect", 50, "manu_sunProtect"),
    ):  # fmt: skip
        site.press(button)
        await site.run(30)
        assert blind.take() == [("tilt", tilt)]
        assert site.shown == (action, 0)
        site.press(button)
        await site.run(30)
        assert blind.take() == []


async def test_day_with_sun_protection(hass: HomeAssistant, site: Office) -> None:
    """The automatic closes in the evening although the blind is down already. One event for each step."""
    events = async_capture_events(hass, EVENT_MOVED)
    logbook = async_capture_events(hass, EVENT_LOGBOOK_ENTRY)
    hass.states.async_set(WARM, "15")
    blind = await site.start(
        SimulatedBlind(hass),
        {"livingAutomatic": "livingTime", "W_shutterDownLiving": "12:10", "logbook": True},
        typeDown="living", type="only outside temperature", outsideTempSensor=WARM, tempOutside="20",
        hysteresisOutside="5", KeepSunProtect=True,
    )  # fmt: skip
    site.press("openAll")
    await site.run(30)
    events.clear()
    logbook.clear()
    hass.states.async_set(WARM, "28")
    await site.run(120)
    assert blind.take() == [("drive", 0), ("tilt", 50)]
    assert site.shown == ("sunProtect", 0)
    await site.run(600)
    assert blind.take() == [("tilt", 0)]
    assert site.shown == ("down", 0)
    data = [(event.data["position"], event.data["tilt"], event.data["action"]) for event in events]
    assert data == [(0, 50, "sunProtect"), (0, 0, "down")]
    assert len(logbook) == 2
    assert "slats 0 %" in logbook[1].data["message"]


@pytest.mark.parametrize("moves", [False, True])
@pytest.mark.parametrize("shift", [2, 5, 9])
async def test_position_changes_with_the_slats(hass: HomeAssistant, site: Office, shift: int, moves: bool) -> None:
    """It is still the closed position, and no manual mode."""
    blind = SimulatedBlind(hass)
    blind.shift, blind.moves_while_tilting = shift, moves
    await site.start(blind)
    site.press("sunProtect")
    await site.run(200)
    assert blind.take() == [("drive", 0), ("tilt", 50)]
    assert (blind.position, site.shown) == (shift, ("manu_sunProtect", 0))
    # the same slats again: it is where they have moved it
    site.press("sunProtect")
    await site.run(60)
    assert blind.take() == []
    # more than the tolerance is closed by a travel, that closes the slats as well
    site.press("closeAll")
    await site.run(200)
    assert blind.take() == [("tilt" if shift <= 3 else "drive", 0)]
    assert (blind.position, blind.tilt, site.shown) == (0, 0, ("down", 0))


async def test_person_turns_the_slats(hass: HomeAssistant, site: Office) -> None:
    """No manual mode. The tilt stays until the next drive of the automatic."""
    blind = SimulatedBlind(hass)
    blind.shift = 4
    await site.start(blind)
    site.press("sunProtect")
    await site.run(60)
    blind.take()
    blind.turn(90)
    blind.report()
    await site.run(200)
    assert (blind.take(), blind.tilt, site.shown) == ([], 90, ("manu_sunProtect", 0))
    # it is 8 % open now
    site.press("closeAll")
    await site.run(60)
    assert (blind.take(), blind.tilt, site.shown) == ([("drive", 0)], 0, ("down", 0))


async def test_person_drives(hass: HomeAssistant, site: Office) -> None:
    """A real travel by the remote control is the manual mode, also directly after the slats were turned."""
    blind = await site.start(SimulatedBlind(hass))
    site.press("sunProtect")
    await site.run(9)
    assert blind.take()[-1] == ("tilt", 50)
    blind.go(60)
    await site.run(200)
    assert blind.take() == []
    assert (blind.position, site.shown) == (60, ("Manu_Mode", 60))


async def test_person_stops_the_travel(hass: HomeAssistant, site: Office) -> None:
    """Stopped on the way: the slats are not turned."""
    blind = await site.start(SimulatedBlind(hass))
    site.press("closeAll")
    await site.run(2)
    blind.stop()
    await site.run(200)
    assert blind.take() == [("drive", 0)]
    assert (blind.position, site.shown) == (80, ("Manu_Mode", 80))


async def test_person_turns_round(hass: HomeAssistant, site: Office) -> None:
    """Sent up again on the way."""
    blind = await site.start(SimulatedBlind(hass))
    site.press("sunProtect")
    await site.run(2)
    blind.go(100)
    await site.run(200)
    assert blind.take() == [("drive", 0)]
    assert blind.position == 100


async def test_new_command_during_the_travel(hass: HomeAssistant, site: Office) -> None:
    """The old tilt is never sent: other position, or the same one with other slats."""
    events = async_capture_events(hass, EVENT_MOVED)
    blind = await site.start(SimulatedBlind(hass))
    site.press("sunProtect")
    await site.run(2)
    site.press("openAll")
    await site.run(100)
    assert blind.take() == [("drive", 0), ("drive", 100)]
    site.press("sunProtect")
    await site.run(2)
    site.press("closeAll")
    await site.run(100)
    # the travel has closed the slats already
    assert blind.take() == [("drive", 0)]
    data = [(event.data["position"], event.data["tilt"], event.data["action"]) for event in events[-2:]]
    assert data == [(0, 50, "manu_sunProtect"), (0, 0, "down")]
    assert (blind.tilt, site.shown) == (0, ("down", 0))


async def test_new_command_before_the_tilt(hass: HomeAssistant, site: Office) -> None:
    """Arrived, but not settled yet."""
    blind = await site.start(SimulatedBlind(hass))
    site.press("sunProtect")
    await site.run(6)
    assert not blind.moving
    site.press("openAll")
    await site.run(100)
    assert blind.take() == [("drive", 0), ("drive", 100)]


async def test_new_command_while_the_slats_turn(hass: HomeAssistant, site: Office) -> None:
    """The last one counts."""
    blind = await site.start(SimulatedBlind(hass, position=0, tilt=0))
    site.press("sunProtect")
    await site.run(1)
    site.press("closeAll")
    await site.run(60)
    assert blind.take() == [("tilt", 50), ("tilt", 0)]
    assert (blind.tilt, site.shown) == (0, ("down", 0))


async def test_wind(hass: HomeAssistant, site: Office) -> None:
    """Opened by the alarm, afterwards the slats are like before."""
    blind = await site.start(SimulatedBlind(hass, position=0, tilt=0), blindTiltUp="100")
    site.press("sunProtect")
    await site.run(30)
    blind.take()
    hass.states.async_set(WIND, "on")
    await site.run(60)
    # the travel has opened the slats
    assert blind.take() == [("drive", 100)]
    hass.states.async_set(WIND, "off")
    await site.run(60)
    assert blind.take() == [("drive", 0), ("tilt", 50)]


@pytest.mark.parametrize("moment", ["travel", "tilt"])
async def test_wind_during_a_sequence(hass: HomeAssistant, site: Office, moment: str) -> None:
    """An alarm replaces what is left of it."""
    blind = await site.start(SimulatedBlind(hass))
    site.press("sunProtect")
    await site.run(2 if moment == "travel" else 9)
    hass.states.async_set(WIND, "on")
    await site.run(100)
    assert blind.take() == [("drive", 0), *([("tilt", 50)] if moment == "tilt" else []), ("drive", 100)]


async def test_window_ventilates_with_the_slats(hass: HomeAssistant, site: Office) -> None:
    """The closed blind stays where it is."""
    hass.states.async_set(WINDOW, "off")
    blind = await site.start(
        SimulatedBlind(hass, position=0, tilt=0), blindTiltVent="70", triggerID=WINDOW, triggerState="off",
        triggerChange="upDown", triggerDrive="0", autoDrive="upDown",
    )  # fmt: skip
    site.press("closeAll")
    await site.run(30)
    blind.take()
    hass.states.async_set(WINDOW, "on")
    await site.run(30)
    assert (blind.take(), site.shown[1]) == ([("tilt", 70)], 0)
    hass.states.async_set(WINDOW, "off")
    await site.run(30)
    assert (blind.take(), site.shown) == ([("tilt", 0)], ("down", 0))


@pytest.mark.parametrize("entity", [TILT, "number.slats", "input_number.slats"])
async def test_own_entity_of_the_slats(hass: HomeAssistant, site: Office, entity: str) -> None:
    """The position of a second cover, or a number with its own range."""
    blind = SimulatedBlind(hass, features=15)
    blind.tilt_entity = entity
    blind.report()
    sun = 50 if entity == TILT else -45
    await site.start(blind, blindTiltEntity=entity, blindTiltSun=str(sun))
    site.press("sunProtect")
    await site.run(60)
    assert blind.take() == [("drive", 0), ("tilt", sun)]
    site.press("closeAll")
    await site.run(60)
    assert (blind.take(), site.shown) == ([("tilt", 0)], ("down", 0))


@pytest.mark.parametrize("entity", ["", "cover.missing"])
async def test_no_tilt(hass: HomeAssistant, site: Office, caplog: pytest.LogCaptureFixture, entity: str) -> None:
    """Works like a shutter, with one warning."""
    blind = await site.start(SimulatedBlind(hass, tilt=None, features=15), blindTiltEntity=entity)
    for button in ("sunProtect", "closeAll", "openAll", "closeAll"):
        site.press(button)
        await site.run(60)
    assert blind.take() == [("drive", 0), ("drive", 100), ("drive", 0)]
    assert site.shown == ("down", 0)
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING and "only the position" in r.getMessage()]
    assert len(warnings) == 1


async def test_unavailable(hass: HomeAssistant, site: Office) -> None:
    """Lost on the way: the slats are turned when it is back at its target."""
    blind = await site.start(SimulatedBlind(hass))
    site.press("sunProtect")
    await site.run(2)
    blind.available = False
    blind.report()
    await site.run(20)
    assert blind.log == [("drive", 0)]
    blind.available = True
    blind.report()
    await site.run(20)
    assert blind.take() == [("drive", 0), ("tilt", 50)]


async def test_travel_fails(hass: HomeAssistant, site: Office) -> None:
    """The slats of a blind that did not travel are not turned. The late closing drives it again."""
    blind = await site.start(
        SimulatedBlind(hass), {"LateAllDown": True, "LateAllDownTime": "12:05"}, LateDown=True, blindTiltDown="20"
    )
    blind.travel_errors = 1
    site.press("sunProtect")
    await site.run(200)
    assert blind.take() == [("drive", 0)]
    await site.run(200)
    assert blind.take() == [("drive", 0), ("tilt", 20)]


async def test_lost_tilt(hass: HomeAssistant, site: Office) -> None:
    """A motor that is still busy ignores the command, it is repeated once."""
    blind = await site.start(SimulatedBlind(hass))
    blind.lost_tilts = 1
    site.press("sunProtect")
    await site.run(60)
    assert blind.take() == [("drive", 0), ("tilt", 50), ("tilt", 50)]
    blind.lost_tilts = 5
    site.press("closeAll")
    await site.run(200)
    assert blind.take() == [("tilt", 0), ("tilt", 0)]
    assert site.shown == ("down", 0)


async def test_longest_wait(hass: HomeAssistant, site: Office) -> None:
    """A blind without a report of its position or its movement is tilted after `blindTiltWait`."""
    blind = SimulatedBlind(hass)
    blind.assumed_state, blind.reports_moving, blind.reports_position = True, False, False
    await site.start(blind, blindTiltWait="30")
    site.press("sunProtect")
    await site.run(28)
    assert blind.log == [("drive", 0)]
    await site.run(5)
    assert blind.take() == [("drive", 0), ("tilt", 50)]


async def test_slow_blind(hass: HomeAssistant, site: Office) -> None:
    """It does not tell that it moves: only a position that does not change any more is the end."""
    blind = SimulatedBlind(hass)
    blind.reports_moving, blind.slow = False, 5
    await site.start(blind)
    site.press("sunProtect")
    await site.run(60)
    assert blind.take() == [("drive", 0), ("tilt", 50)]


@pytest.mark.parametrize(("seconds", "commands"), [(2, [("tilt", 50)]), (9, []), (60, [])])
async def test_reload(hass: HomeAssistant, site: Office, seconds: int, commands: list[Any]) -> None:
    """Nothing is sent after the unload. A tilt that was not sent yet follows after the restart."""
    blind = await site.start(SimulatedBlind(hass))
    site.press("sunProtect")
    await site.run(seconds)
    blind.take()
    assert await hass.config_entries.async_unload(site.entry.entry_id)
    await site.run(30)
    assert blind.take() == []
    assert await hass.config_entries.async_setup(site.entry.entry_id)
    await site.run(60)
    assert blind.take() == commands
    assert (blind.tilt, site.shown) == (50, ("manu_sunProtect", 0))


async def test_reload_much_later(hass: HomeAssistant, site: Office) -> None:
    """The room was used without the integration, nobody expects the tilt any more."""
    blind = await site.start(SimulatedBlind(hass))
    site.press("sunProtect")
    await site.run(2)
    assert await hass.config_entries.async_unload(site.entry.entry_id)
    await site.run(20)
    site.freezer.tick(3600)
    blind.take()
    assert await hass.config_entries.async_setup(site.entry.entry_id)
    await site.run(60)
    assert blind.take() == []


async def test_blind_that_reports_its_movement_is_waited_for(hass: HomeAssistant, site: Office) -> None:
    """The travel takes longer than `blindTiltWait`: the tilt would stop it."""
    blind = SimulatedBlind(hass)
    blind.slow = 1
    await site.start(blind)
    site.press("sunProtect")
    await site.run(99)
    assert blind.log == [("drive", 0)]
    await site.run(100)
    assert blind.take() == [("drive", 0), ("tilt", 50)]
    assert (blind.tilt, site.shown) == (50, ("manu_sunProtect", 0))


@pytest.mark.parametrize("reports", [True, False])
async def test_slow_blind_with_a_short_wait(hass: HomeAssistant, site: Office, reports: bool) -> None:
    """Also if only the position tells that it moves. The end of the 5th wait is the limit."""
    blind = SimulatedBlind(hass)
    blind.slow, blind.reports_moving = 1, reports
    await site.start(blind, blindTiltWait="30")
    site.press("sunProtect")
    await site.run(160)
    assert blind.take() == [("drive", 0), ("tilt", 50)]


@pytest.mark.parametrize("way", ["button", "schedule", "late"])
@pytest.mark.parametrize("position", [4, 5, 8])
async def test_opened_a_little_is_closed_again(hass: HomeAssistant, site: Office, way: str, position: int) -> None:
    """The remembered position is not enough, the reported one counts."""
    config = {
        "schedule": {"livingAutomatic": "livingTime", "W_shutterDownLiving": "12:05"},
        "late": {"LateAllDown": True, "LateAllDownTime": "12:05"},
    }.get(way, {})
    row = {"typeDown": "living"} if way == "schedule" else {"LateDown": True}
    blind = await site.start(SimulatedBlind(hass, position=0, tilt=0), config, **row)
    site.press("closeAll")
    await site.run(20)
    blind.go(position)
    await site.run(60)
    assert blind.take() == []
    if way == "button":
        site.press("closeAll")
    await site.run(300)
    assert blind.take() == [("drive", 0)]
    assert (blind.position, blind.tilt, site.shown) == (0, 0, ("down", 0))


async def test_small_drive_without_turning_the_slats(hass: HomeAssistant, site: Office) -> None:
    """The slats keep their tilt, so 6 % are a drive of a person like for a shutter."""
    blind = await site.start(SimulatedBlind(hass, position=50, tilt=0), heightDown="50")
    site.press("closeAll")
    await site.run(20)
    blind.target = 44
    await site.run(60)
    assert site.shown == ("Manu_Mode", 44)


@pytest.mark.parametrize("moves", [False, True])
@pytest.mark.parametrize(("shift", "tilts"), [(2, (25, 50, 75, 100)), (4, (30, 60, 90)), (9, (90,)), (9, (45, 90, 20))])
async def test_person_turns_the_slats_in_steps(
    hass: HomeAssistant, site: Office, shift: int, tilts: tuple[int, ...], moves: bool
) -> None:
    """Every turn is compared with the position before it. The closing closes the blind completely."""
    blind = SimulatedBlind(hass, position=0, tilt=0)
    blind.shift, blind.moves_while_tilting = shift, moves
    await site.start(blind)
    site.press("closeAll")
    await site.run(20)
    for tilt in tilts:
        blind.turn(tilt)
        blind.report()
        await site.run(20)
        assert site.shown == ("down", 0)
    assert blind.take() == []
    site.press("closeAll")
    await site.run(60)
    assert blind.take() == [("drive", 0)]
    assert (blind.position, blind.tilt) == (0, 0)


async def test_drive_after_turning_the_slats(hass: HomeAssistant, site: Office) -> None:
    """The reference moves with the slats, but a drive still is a drive."""
    blind = SimulatedBlind(hass, position=0, tilt=0)
    blind.shift = 4
    await site.start(blind)
    site.press("closeAll")
    await site.run(20)
    blind.turn(50)
    await site.run(20)
    blind.go(40)
    await site.run(60)
    assert site.shown == ("Manu_Mode", 40)


@pytest.mark.parametrize("target", [40, 100])
async def test_tilt_in_the_panel_during_a_drive_of_the_remote(hass: HomeAssistant, site: Office, target: int) -> None:
    """It follows wherever the blind stops."""
    blind = await site.start(SimulatedBlind(hass, position=0, tilt=0))
    blind.slow = 5
    blind.go(target)
    await site.run(3)
    host = site.entry.runtime_data
    host.async_user_tilt(host.blind(BLIND), 30)
    await site.run(60)
    assert blind.take() == [("tilt", 30)]
    assert (blind.position, blind.tilt, site.shown[1]) == (target, 30, target)


@pytest.mark.parametrize("by_panel", [True, False])
@pytest.mark.parametrize("drive", ["button", "panel"])
@pytest.mark.parametrize("seconds", [0, 1, 3, 7])
async def test_tilt_in_the_panel_after_a_stop(
    hass: HomeAssistant, site: Office, seconds: int, drive: str, by_panel: bool
) -> None:
    """The stop has ended the drive, its target does not matter any more."""
    blind = await site.start(SimulatedBlind(hass))
    blind.slow = 10
    host = site.entry.runtime_data
    if drive == "button":
        site.press("closeAll")
    else:
        host.async_user_drive(BLIND, 0)
    await site.run(4)
    blind.take()
    if by_panel:
        host.async_user_stop(BLIND)
    else:
        blind.stop()
    await site.run(seconds)
    host.async_user_tilt(host.blind(BLIND), 30)
    await site.run(100)
    assert blind.take() == [*([("stop", None)] if by_panel else []), ("tilt", 30)]
    assert (blind.tilt, site.shown) == (30, ("Manu_Mode", blind.position))
    assert 0 < blind.position < 100


async def test_tilt_in_the_panel_then_stop_by_the_remote(hass: HomeAssistant, site: Office) -> None:
    """Requested during the drive of the automatic: the blind does not arrive, a person still wants the slats."""
    blind = await site.start(SimulatedBlind(hass))
    blind.slow = 10
    site.press("closeAll")
    await site.run(3)
    host = site.entry.runtime_data
    host.async_user_tilt(host.blind(BLIND), 30)
    await site.run(1)
    blind.stop()
    await site.run(100)
    assert blind.take() == [("drive", 0), ("tilt", 30)]
    assert site.shown == ("Manu_Mode", blind.position)


@pytest.mark.parametrize("by_panel", [True, False])
async def test_close_directly_after_a_stop(hass: HomeAssistant, site: Office, by_panel: bool) -> None:
    """The old drive does not count as being on the way."""
    blind = await site.start(SimulatedBlind(hass))
    blind.slow = 10
    site.press("closeAll")
    await site.run(4)
    if by_panel:
        site.entry.runtime_data.async_user_stop(BLIND)
    else:
        blind.stop()
    await site.run(1)
    blind.take()
    site.press("closeAll")
    await site.run(60)
    assert blind.take()[0] == ("drive", 0)
    assert (blind.position, site.shown) == (0, ("down", 0))


async def test_blind_without_a_position(hass: HomeAssistant, site: Office) -> None:
    """It is "open" as soon as the slats are not closed. That is no drive."""
    blind = SimulatedBlind(hass, position=0, tilt=0)
    blind.reports_position, blind.shift = False, 3
    await site.start(blind)
    site.press("closeAll")
    await site.run(20)
    site.press("sunProtect")
    await site.run(200)
    assert blind.take() == [("tilt", 50)]
    assert hass.states.get(BLIND).state == "open"
    assert site.shown == ("manu_sunProtect", 0)
    site.press("closeAll")
    await site.run(200)
    assert blind.take() == [("drive", 0)]
    assert (blind.position, blind.tilt, site.shown) == (0, 0, ("down", 0))


async def test_websocket(
    hass: HomeAssistant, site: Office, hass_ws_client: WebSocketGenerator, freezer: FrozenDateTimeFactory
) -> None:
    """A person may always tilt and stop, that is no manual mode as long as the blind does not travel."""
    blind = await site.start(SimulatedBlind(hass, position=0, tilt=0))
    site.press("closeAll")
    await site.run(10)
    blind.take()
    client = await hass_ws_client(hass)

    async def send(kind: str, **data: Any) -> dict[str, Any]:
        await client.send_json_auto_id({"type": f"shuttercontrol/{kind}", "name": BLIND, **data})
        return await client.receive_json()

    assert (await send("tilt", tilt=30))["success"]
    await site.run(30)
    assert blind.take() == [("tilt", 30)]
    assert (await send("stop"))["success"]
    await site.run(30)
    assert (blind.take(), site.shown) == ([("stop", None)], ("down", 0))
    hass.states.async_set(WIND, "on")
    await site.run(30)
    blind.take()
    assert (await send("tilt", tilt=80))["success"]
    await site.run(30)
    assert blind.take() == [("tilt", 80)]
    # during a travel the tilt follows at the end
    hass.states.async_set(WIND, "off")
    await site.run(2)
    assert blind.take() == [("drive", 0)]
    assert (await send("tilt", tilt=20))["success"]
    await site.run(30)
    assert blind.take() == [("tilt", 20)]
    site.press("openAll")
    await site.run(2)
    assert (await send("stop"))["success"]
    await site.run(200)
    assert blind.take() == [("drive", 100), ("stop", None)]
    assert site.shown == ("Manu_Mode", blind.position)


async def test_tolerance_of_the_position(hass: HomeAssistant, site: Office) -> None:
    """A motor that stops 3 % before its target is at the target."""
    blind = await site.start(SimulatedBlind(hass))
    site.press("sunProtect")
    await site.run(1)
    blind.target = 3
    await site.run(120)
    assert blind.take() == [("drive", 0), ("tilt", 50)]
    assert site.shown == ("manu_sunProtect", 0)


async def test_device(hass: HomeAssistant, site: Office) -> None:
    """The device tells what it is."""
    await site.start(SimulatedBlind(hass))
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), site.entry.entry_id)
    assert {device.model for device in devices if device.name == "Office"} == {"Venetian blind"}


async def test_shutter_with_tilt_is_unchanged(hass: HomeAssistant, site: Office) -> None:
    """A cover with slats that is configured as a shutter: they are never touched."""
    blind = await site.start(SimulatedBlind(hass), deviceType="shutter")
    for button in ("sunProtect", "closeAll", "openAll"):
        site.press(button)
        await site.run(60)
    assert [entry for entry in blind.take() if entry[0] == "tilt"] == []
