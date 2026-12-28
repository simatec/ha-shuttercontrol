"""Awnings with the real core: the tilt is in the middle whenever the awning travels."""

from __future__ import annotations

from collections.abc import AsyncGenerator, Callable
from datetime import datetime
import random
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

AWNING = "cover.terrace"
WIND = "binary_sensor.wind"
RAIN = "binary_sensor.rain"
FROST = "binary_sensor.frost"
FIRE = "binary_sensor.fire"
WARM = "sensor.outside"
WINDOW = "binary_sensor.window"

MIDDLE, SUN = 50, 80


class SimulatedAwning:
    """An awning that needs seconds to travel and to tilt. It notes every command and every broken rule."""

    def __init__(self, hass: HomeAssistant, position: int = 0, tilt: int | None = MIDDLE, features: int = 255) -> None:
        """Register the services and report the position."""
        self.hass = hass
        self.position = self.target = position
        self.tilt = self.tilt_target = tilt
        self.features = features
        self.tilt_entity: str | None = None
        # behaviour
        self.reports_tilt = True
        self.reports_position = True
        self.tilt_blocked = False
        self.tilt_error = False
        self.available = True
        self.travel_blocked = False
        # the next travels raise an error
        self.travel_errors = 0
        # tells that it opens or closes
        self.reports_moving = True
        # reports the requested tilt at once
        self.optimistic_tilt = False
        self.assumed_state = False
        self.speed = 20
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
        hass.services.async_register("number", "set_value", self._handler("number", "value"))
        self.report()

    def _handler(self, service: str, key: str | None) -> Callable[[ServiceCall], None]:
        @callback
        def handle(call: ServiceCall) -> None:
            if service == "stop_cover":
                self.log.append(("stop", None))
                self.target = self.position
                self.report()
            elif service in ("set_cover_tilt_position", "number") or call.data["entity_id"] == self.tilt_entity:
                self.on_tilt(call.data[key or ""])
            else:
                self.on_drive({"open_cover": 100, "close_cover": 0}.get(service, call.data.get("position")))

        return handle

    @property
    def moving(self) -> bool:
        """The awning travels."""
        return self.position != self.target

    def on_tilt(self, value: Any) -> None:
        """Command for the tilt."""
        self.log.append(("tilt", value))
        if self.tilt_error:
            raise HomeAssistantError("tilt is broken")
        if self.moving and value != MIDDLE:
            self.violations.append(f"tilt {value} while travelling")
        if not self.tilt_blocked:
            self.tilt_target = value
        if self.optimistic_tilt:
            self.report()

    def on_drive(self, value: Any) -> None:
        """Command for the position."""
        self.log.append(("drive", value))
        if self.tilt is not None and (self.tilt != MIDDLE or self.tilt_target != MIDDLE):
            self.violations.append(f"drive {value} with tilt {self.tilt} -> {self.tilt_target}")
        if self.travel_errors:
            self.travel_errors -= 1
            raise HomeAssistantError("bus is busy")
        if not self.travel_blocked:
            self.target = value
            self.report()

    def step(self) -> None:
        """One second: 20 % of the travel, 10 % of the tilt."""
        before = self.position, self.tilt
        self.position += max(-self.speed, min(self.speed, self.target - self.position))
        if self.tilt is not None:
            self.tilt += max(-10, min(10, self.tilt_target - self.tilt))
        if before != (self.position, self.tilt):
            self.report()

    def report(self) -> None:
        """Write the states."""
        if not self.available:
            self.hass.states.async_set(AWNING, "unavailable")
            return
        attributes: dict[str, Any] = {"supported_features": self.features, "device_class": "awning"}
        if self.reports_position:
            attributes["current_position"] = self.position
        if self.reports_tilt and self.tilt is not None and self.tilt_entity is None:
            attributes["current_tilt_position"] = self.tilt_target if self.optimistic_tilt else self.tilt
        if self.assumed_state:
            attributes["assumed_state"] = True
        state = "open" if self.position else "closed"
        if self.moving and self.reports_moving:
            state = "opening" if self.target > self.position else "closing"
        self.hass.states.async_set(AWNING, state, attributes)
        if self.tilt_entity and self.tilt_entity.startswith("cover."):
            self.hass.states.async_set(
                self.tilt_entity, "open", {"supported_features": 15, "current_position": self.tilt}
            )
        elif self.tilt_entity:
            self.hass.states.async_set(self.tilt_entity, str(self.tilt_target), {"min": 0, "max": 100})

    def take(self) -> list[tuple[str, Any]]:
        """Commands since the last call."""
        log, self.log = self.log, []
        return log


class Terrace:
    """A running integration with one awning."""

    def __init__(self, hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
        """Nothing is set up yet."""
        self.hass = hass
        self.freezer = freezer
        self.entry: MockConfigEntry | None = None
        self.awning: SimulatedAwning | None = None

    async def start(self, awning: SimulatedAwning, config: dict[str, Any] | None = None, **row: Any) -> SimulatedAwning:
        """Set up the integration. The tilt of the sun protection is 80 %, all others are the middle."""
        self.awning = awning
        for entity in (WIND, RAIN, FROST, FIRE):
            self.hass.states.async_set(entity, "off")
        self.entry = await setup(self.hass, make_entry(terrace(**row), **{**ALARMS, **(config or {})}))
        await self.run(12)
        awning.take()
        return awning

    async def run(self, seconds: int) -> None:
        """Let the time pass, second by second."""
        for _ in range(seconds):
            self.freezer.tick(1)
            self.awning.step()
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
    def action(self) -> Any:
        """Last action as the entities show it."""
        return self.entry.runtime_data.states["shutters.autoState.Terrace"].val

    @property
    def level(self) -> Any:
        """Last level as the entities show it."""
        return self.entry.runtime_data.states["shutters.autoLevel.Terrace"].val


ALARMS = {"alarmWind1": WIND, "alarmRain": RAIN, "alarmFrost": FROST, "alarmFire": FIRE}


def terrace(**values: Any) -> dict[str, Any]:
    """Return an awning with the defaults of the panel."""
    return shutter(
        "Terrace",
        AWNING,
        **{
            "deviceType": "awning",
            "typeUp": "living",
            "typeDown": "living",
            "heightUp": "0",
            "heightDown": "0",
            "heightDownSun": "100",
            "awningTiltSun": str(SUN),
            "KeepSunProtect": False,
            "enableAlarmWind1": True,
            "enableAlarmWind2": True,
            "enableAlarmRain": True,
            "enableAlarmFrost": True,
            "enableAlarmFire": True,
            **values,
        },
    )


@pytest.fixture
async def site(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> AsyncGenerator[Terrace]:
    """Wednesday, 01.07.2026 12:00 in Berlin. At the end no rule may have been broken."""
    await hass.config.async_set_time_zone("Europe/Berlin")
    hass.config.latitude, hass.config.longitude = 52.5, 13.4
    freezer.move_to(datetime(2026, 7, 1, 12, 0, tzinfo=dt_util.get_default_time_zone()))
    terrace_ = Terrace(hass, freezer)
    yield terrace_
    if terrace_.entry is not None:
        await hass.config_entries.async_unload(terrace_.entry.entry_id)
    if terrace_.awning is not None:
        assert terrace_.awning.violations == []


EXTEND = [("tilt", MIDDLE), ("drive", 100), ("tilt", SUN)]


async def test_sequence(hass: HomeAssistant, site: Terrace) -> None:
    """Middle, wait, drive, wait, target - and nothing of it is a manual drive."""
    awning = await site.start(SimulatedAwning(hass, tilt=20))
    site.press("sunProtect")
    await site.run(1)
    assert awning.log == [("tilt", MIDDLE)]
    await site.run(1)
    assert awning.log == [("tilt", MIDDLE)]  # the tilt is at 40 %
    await site.run(2)
    assert awning.log == EXTEND[:2]
    await site.run(5)
    assert awning.log == EXTEND[:2]
    await site.run(6)
    assert awning.take() == EXTEND
    await site.run(30)
    assert (awning.position, awning.tilt, site.action, site.level) == (100, SUN, "manu_sunProtect", 100)

    site.press("closeAll")
    await site.run(40)
    assert awning.take() == [("tilt", MIDDLE), ("drive", 0)]
    assert (awning.position, awning.tilt, site.action) == (0, MIDDLE, "down")


async def test_no_needless_waiting(hass: HomeAssistant, site: Terrace) -> None:
    """The middle is reported already: the travel starts at once."""
    awning = await site.start(SimulatedAwning(hass))
    site.press("sunProtect")
    await site.run(1)
    assert awning.take() == [("drive", 100)]
    await site.run(20)
    assert awning.take() == [("tilt", SUN)]


async def test_only_tilt(hass: HomeAssistant, site: Terrace) -> None:
    """Already at the position: no travel, only another tilt."""
    awning = await site.start(SimulatedAwning(hass, position=100), heightUp="0")
    site.press("sunProtect")
    await site.run(20)
    assert awning.take() == [("tilt", SUN)]
    assert site.action == "manu_sunProtect"


@pytest.mark.parametrize("trigger", ["living", "late"])
async def test_schedule(hass: HomeAssistant, site: Terrace, trigger: str) -> None:
    """The awning is retracted in the evening."""
    config = (
        {"livingAutomatic": "livingTime", "W_shutterDownLiving": "12:02"}
        if trigger == "living"
        else {"LateAllDown": True, "LateAllDownTime": "12:02"}
    )
    awning = SimulatedAwning(hass, position=100, tilt=SUN)
    await site.start(awning, config, **({} if trigger == "living" else {"typeDown": "off", "LateDown": True}))
    await site.run(180)
    assert awning.take() == [("tilt", MIDDLE), ("drive", 0)]


async def test_sun_protection(hass: HomeAssistant, site: Terrace) -> None:
    """Extended when it is warm, retracted when it is cold. A tilt of the user stays."""
    hass.states.async_set(WARM, "15")
    awning = await site.start(
        SimulatedAwning(hass, tilt=20),
        type="only outside temperature",
        outsideTempSensor=WARM,
        tempOutside="20",
        hysteresisOutside="5",
        # ignored: a retracted awning keeps no heat out
        heatProtection=True,
        tempHeatProtection="22",
    )
    site.press("openAll")
    await site.run(30)
    awning.take()
    hass.states.async_set(WARM, "28")
    await site.run(60)
    assert awning.take()[-2:] == EXTEND[-2:]
    assert site.action == "sunProtect"
    # the user tilts it, by the device or in the panel
    awning.tilt_target = 30
    await site.run(360)
    assert awning.take() == []
    assert (site.action, awning.tilt) == ("sunProtect", 30)
    hass.states.async_set(WARM, "10")
    await site.run(360)
    assert awning.take() == [("tilt", MIDDLE), ("drive", 0)]
    assert site.action == "up"


async def test_window(hass: HomeAssistant, site: Terrace) -> None:
    """The window contact drives with the same sequence."""
    hass.states.async_set(WINDOW, "off")
    awning = await site.start(
        SimulatedAwning(hass),
        triggerID=WINDOW,
        triggerState="false",
        triggerChange="upDown",
        triggerDrive="0",
        triggerDriveTildet="0",
    )
    site.press("sunProtect")
    await site.run(40)
    awning.take()
    hass.states.async_set(WINDOW, "on")
    await site.run(40)
    assert awning.take() == [("tilt", MIDDLE), ("drive", 0)]
    assert site.action == "triggered"
    hass.states.async_set(WINDOW, "off")
    await site.run(60)
    assert awning.take() == [("drive", 100), ("tilt", SUN)]


async def ws(client: Any, **message: Any) -> dict[str, Any]:
    """Send a command of the panel."""
    await client.send_json_auto_id(message)
    return await client.receive_json()


async def test_panel(hass: HomeAssistant, site: Terrace, hass_ws_client: WebSocketGenerator) -> None:
    """Slider, tilt and stop of the panel."""
    awning = await site.start(SimulatedAwning(hass, tilt=SUN))
    client = await hass_ws_client(hass)
    drive = {"type": "shuttercontrol/drive", "name": AWNING}
    tilt = {"type": "shuttercontrol/tilt", "name": AWNING}
    stop = {"type": "shuttercontrol/stop", "name": AWNING}
    assert (await ws(client, **drive, level=60))["success"]
    await site.run(5)
    assert awning.take() == [("tilt", MIDDLE), ("drive", 60)]
    # while it travels the tilt has to wait
    assert (await ws(client, **tilt, tilt=20))["success"]
    await site.run(1)
    assert awning.take() == []
    await site.run(20)
    assert awning.take() == [("tilt", 20)]
    assert site.action == "Manu_Mode"
    # only a tilt
    assert (await ws(client, **tilt, tilt=70))["success"]
    await site.run(20)
    assert awning.take() == [("tilt", 70)]
    assert (awning.position, site.level) == (60, 60)
    # stop while it tilts: it does not drive later
    assert (await ws(client, **drive, level=100))["success"]
    await site.run(1)
    assert (await ws(client, **stop))["success"]
    await site.run(60)
    assert awning.take() == [("tilt", MIDDLE), ("stop", None)]
    assert (awning.position, site.level) == (60, 60)
    # stop while it travels: no tilt afterwards
    assert (await ws(client, **drive, level=0))["success"]
    await site.run(1)
    assert awning.moving
    assert (await ws(client, **stop))["success"]
    await site.run(60)
    assert awning.take() == [("drive", 0), ("stop", None)]

    assert (await ws(client, **{**tilt, "name": "cover.other"}, tilt=1))["error"]["code"] == "not_found"
    assert (await ws(client, **{**stop, "name": "cover.other"}))["error"]["code"] == "not_found"
    # an alarm: only retracting is possible
    hass.states.async_set(WIND, "on")
    await site.run(30)
    awning.take()
    assert (await ws(client, **drive, level=100))["error"]["code"] == "alarm"
    assert (await ws(client, **tilt, tilt=20))["error"]["code"] == "alarm"
    assert (await ws(client, **drive, level=0))["success"]
    await site.run(20)
    assert awning.take() == []
    assert site.action != "Manu_Mode"


async def test_stop_during_an_alarm(hass: HomeAssistant, site: Terrace, hass_ws_client: WebSocketGenerator) -> None:
    """The danger is still there: the awning is retracted a few minutes later."""
    awning = await site.start(SimulatedAwning(hass, position=100))
    client = await hass_ws_client(hass)
    hass.states.async_set(WIND, "on")
    await site.run(2)
    assert awning.moving
    assert (await ws(client, type="shuttercontrol/stop", name=AWNING))["success"]
    await site.run(5)
    assert 0 < awning.position < 100
    awning.take()
    await site.run(320)
    assert awning.take() == [("drive", 0)]
    assert site.action == "wind1"


@pytest.mark.parametrize(
    ("alarm", "action"), [(WIND, "wind1"), (RAIN, "rain"), (FROST, "frost"), (FIRE, "fire")]
)
async def test_alarm(hass: HomeAssistant, site: Terrace, alarm: str, action: str) -> None:
    """Every alarm retracts, the levels for shutters (100 %, frost 80 %) are not used. It stays retracted."""
    awning = await site.start(SimulatedAwning(hass))
    site.press("sunProtect")
    await site.run(40)
    awning.take()
    hass.states.async_set(alarm, "on")
    await site.run(40)
    assert awning.take() == [("tilt", MIDDLE), ("drive", 0)]
    assert (site.action, site.level) == (action, 0)
    # no button extends it
    for button in ("sunProtect", "closeAll", "openAll"):
        site.press(button)
        await site.run(20)
    assert awning.take() == []
    hass.states.async_set(alarm, "off")
    await site.run(40)
    assert awning.take() == []
    if alarm != FIRE:
        assert site.action in ("up", "down")
        site.press("sunProtect")
        await site.run(40)
        assert awning.take() == [("drive", 100), ("tilt", SUN)]


async def test_alarm_replaces_the_sequence(hass: HomeAssistant, site: Terrace) -> None:
    """In every phase: nothing of the replaced sequence follows the alarm."""
    awning = await site.start(SimulatedAwning(hass, tilt=0))
    for seconds in (1, 3, 7, 9, 12, 14, 16):
        site.press("sunProtect")
        await site.run(seconds)
        awning.take()
        hass.states.async_set(WIND, "on")
        await site.run(1)
        # the tilt may be sent in the same moment as the alarm begins
        first = awning.take()
        await site.run(59)
        assert ("drive", 100) not in first + (log := awning.take()) and ("tilt", SUN) not in log, seconds
        assert (awning.position, awning.tilt, site.action) == (0, MIDDLE, "wind1"), seconds
        hass.states.async_set(WIND, "off")
        await site.run(20)
        awning.tilt = awning.tilt_target = 0
        awning.report()
        awning.take()


async def test_middle_not_reached(hass: HomeAssistant, site: Terrace, caplog: pytest.LogCaptureFixture) -> None:
    """Two attempts, then the travel is skipped. This is no manual drive and the next command works."""
    awning = await site.start(SimulatedAwning(hass, tilt=0))
    awning.tilt_blocked = True
    site.press("sunProtect")
    await site.run(70)
    assert awning.take() == [("tilt", MIDDLE)] * 2
    assert "does not reach the middle" in caplog.text
    await site.run(30)
    assert (site.action, site.level) == ("up", 0)
    awning.tilt_blocked = False
    site.press("sunProtect")
    await site.run(40)
    assert awning.take() == EXTEND


async def test_middle_not_reached_during_an_alarm(
    hass: HomeAssistant, site: Terrace, caplog: pytest.LogCaptureFixture
) -> None:
    """Wind: the extended awning is the greater danger. Frost: the awning is left alone."""
    awning = await site.start(SimulatedAwning(hass, position=100, tilt=SUN))
    awning.tilt_blocked = True
    hass.states.async_set(FROST, "on")
    await site.run(80)
    assert awning.take() == [("tilt", MIDDLE)] * 2
    assert awning.position == 100
    hass.states.async_set(WIND, "on")
    await site.run(80)
    # afterwards the middle is tried once more
    assert awning.take() == [("tilt", MIDDLE)] * 2 + [("drive", 0), ("tilt", MIDDLE)]
    assert (awning.position, site.action) == (0, "wind1")
    assert "retracted nevertheless" in caplog.text
    assert awning.violations == [f"drive 0 with tilt {SUN} -> {SUN}"]
    awning.violations.clear()


async def test_failing_service(hass: HomeAssistant, site: Terrace) -> None:
    """The command for the tilt fails and there is no feedback: the middle is not confirmed."""
    awning = SimulatedAwning(hass)
    awning.reports_tilt = False
    awning.report()
    await site.start(awning, awningTiltWait="5")
    awning.tilt_error = True
    site.press("sunProtect")
    await site.run(30)
    assert awning.take() == [("tilt", MIDDLE)] * 2
    assert site.level == 0


async def test_no_feedback(hass: HomeAssistant, site: Terrace) -> None:
    """Without a reported tilt the whole waiting time passes."""
    awning = SimulatedAwning(hass, tilt=20)
    awning.reports_tilt = False
    awning.report()
    await site.start(awning, awningTiltWait="8")
    site.press("sunProtect")
    await site.run(6)
    assert awning.log == [("tilt", MIDDLE)]
    await site.run(30)
    assert awning.take() == EXTEND


@pytest.mark.parametrize("tilt_entity", ["number.tilt", "cover.tilt"])
async def test_separate_tilt_entity(hass: HomeAssistant, site: Terrace, tilt_entity: str) -> None:
    """A number has no feedback of the device, a second cover has."""
    awning = SimulatedAwning(hass, tilt=20, features=15)
    awning.tilt_entity = tilt_entity
    awning.report()
    await site.start(awning, awningTiltEntity=tilt_entity, awningTiltWait="10")
    site.press("sunProtect")
    await site.run(6)
    assert awning.log == (EXTEND[:1] if tilt_entity == "number.tilt" else EXTEND[:2])
    await site.run(40)
    assert awning.take() == EXTEND


async def test_without_positions(hass: HomeAssistant, site: Terrace) -> None:
    """Open and close only, and the entity has no position: the end is known from the state."""
    awning = SimulatedAwning(hass, tilt=20, features=3 | 128)
    awning.reports_position = False
    awning.report()
    await site.start(awning)
    site.press("sunProtect")
    await site.run(40)
    assert awning.take() == EXTEND
    assert site.action == "manu_sunProtect"


async def test_without_tilt(hass: HomeAssistant, site: Terrace) -> None:
    """An awning that cannot be tilted only drives."""
    awning = await site.start(SimulatedAwning(hass, tilt=None, features=15))
    site.press("sunProtect")
    await site.run(30)
    hass.states.async_set(RAIN, "on")
    await site.run(30)
    assert awning.take() == [("drive", 100), ("drive", 0)]


async def test_travel_does_not_end(hass: HomeAssistant, site: Terrace, caplog: pytest.LogCaptureFixture) -> None:
    """The target is not reached in time: the tilt stays in the middle."""
    awning = await site.start(SimulatedAwning(hass), awningTravelTime="20")
    awning.travel_blocked = True
    site.press("sunProtect")
    await site.run(60)
    assert awning.take() == [("drive", 100)]
    assert "did not reach 100%" in caplog.text


@pytest.mark.parametrize("seconds", [1, 6, 9])
async def test_reload(hass: HomeAssistant, site: Terrace, seconds: int) -> None:
    """A reload ends the sequence: no command of the old one follows, the state is the real one."""
    awning = await site.start(SimulatedAwning(hass, tilt=0))
    site.press("sunProtect")
    await site.run(seconds)
    awning.take()
    assert await hass.config_entries.async_reload(site.entry.entry_id)
    await site.run(60)
    assert awning.take() == []
    assert awning.tilt == MIDDLE
    assert site.action == ("up" if seconds == 1 else "manu_sunProtect")
    assert site.level == awning.position == (0 if seconds == 1 else 100)


async def test_unavailable(hass: HomeAssistant, site: Terrace) -> None:
    """A normal travel is skipped. An alarm retracts the awning as soon as it is back."""
    awning = await site.start(SimulatedAwning(hass, position=100, tilt=SUN))
    awning.available = False
    awning.report()
    site.press("closeAll")
    await site.run(60)
    assert awning.take() == []
    hass.states.async_set(WIND, "on")
    await site.run(100)
    assert awning.take() == []
    awning.available = True
    awning.report()
    await site.run(40)
    assert awning.take() == [("tilt", MIDDLE), ("drive", 0)]


async def test_alarm_at_the_start(hass: HomeAssistant, site: Terrace) -> None:
    """The alarm began while Home Assistant was not running."""
    awning = SimulatedAwning(hass, position=100, tilt=SUN)
    site.awning = awning
    hass.states.async_set(WIND, "on")
    site.entry = await setup(hass, make_entry(terrace(), alarmWind1=WIND))
    await site.run(60)
    assert awning.take() == [("tilt", MIDDLE), ("drive", 0)]


async def test_manual_travel(hass: HomeAssistant, site: Terrace) -> None:
    """A travel by the user is a manual drive, a tilt is not."""
    awning = await site.start(SimulatedAwning(hass))
    site.press("openAll")
    await site.run(20)
    awning.take()
    awning.tilt_target = 10
    await site.run(30)
    assert site.action == "up"
    awning.tilt_target = MIDDLE
    await site.run(10)
    awning.target = 60
    await site.run(40)
    assert (site.action, site.level) == ("Manu_Mode", 60)
    assert awning.take() == []


async def test_device(hass: HomeAssistant, site: Terrace) -> None:
    """The device tells what it is."""
    await site.start(SimulatedAwning(hass))
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), site.entry.entry_id)
    models = {device.name: device.model for device in devices}
    assert models["Terrace"] == "Awning"


async def test_shutter_with_tilt_is_unchanged(hass: HomeAssistant, site: Terrace) -> None:
    """The slats of a shutter are not touched."""
    awning = SimulatedAwning(hass, position=100, tilt=20)
    await site.start(awning, deviceType="shutter", heightUp="100", heightDown="0")
    site.press("closeAll")
    await site.run(30)
    assert awning.take() == [("drive", 0)]
    awning.violations.clear()


WARM_ONLY = {
    "type": "only outside temperature",
    "outsideTempSensor": WARM,
    "tempOutside": "20",
    "hysteresisOutside": "5",
}


@pytest.mark.parametrize("lost", ["error", "silent", "stopped", "failed before"])
async def test_alarm_repeats_a_lost_command(hass: HomeAssistant, site: Terrace, lost: str) -> None:
    """The awning must not stay extended because one command did not work."""
    awning = await site.start(SimulatedAwning(hass, position=100))
    if lost == "failed before":
        awning.travel_errors = 1
        site.press("closeAll")
        await site.run(5)
    awning.travel_errors, awning.travel_blocked = int(lost == "error"), lost == "silent"
    hass.states.async_set(WIND, "on")
    await site.run(2)
    awning.travel_blocked = False
    if lost == "stopped":
        awning.target = awning.position
        awning.report()
        assert awning.position > 0
    await site.run(60)
    assert (awning.position, site.level) == (0, 0)


async def test_quick_changes(hass: HomeAssistant, site: Terrace) -> None:
    """Moved away and back again while the first change is still processed: the level is the real one."""
    awning = await site.start(SimulatedAwning(hass))
    for seconds in range(5, 14):
        for position in (60, 0):
            awning.position = awning.target = position
            awning.report()
            await site.run(seconds)
        await site.run(40)
        assert site.level == 0, seconds


async def test_alarm_after_a_stopped_travel(hass: HomeAssistant, site: Terrace) -> None:
    """The alarm wants the level that was requested before: it is sent again, the awning is somewhere else."""
    awning = await site.start(SimulatedAwning(hass, position=100))
    site.press("closeAll")
    await site.run(2)
    awning.target = awning.position
    awning.report()
    await site.run(2)
    hass.states.async_set(WIND, "on")
    await site.run(10)
    assert (awning.position, site.action) == (0, "wind1")


@pytest.mark.parametrize("rounding", [1, 10])
async def test_silent_cover(hass: HomeAssistant, site: Terrace, rounding: int) -> None:
    """The entity only reports positions, never "opening": the tilt follows after the last one."""
    awning = SimulatedAwning(hass)
    awning.reports_moving, awning.speed = False, 1
    await site.start(awning, {"shutterStateRound": rounding}, awningTravelTime="150")
    site.press("sunProtect")
    await site.run(150)
    assert awning.take() == [("drive", 100), ("tilt", SUN)]
    assert site.action == "manu_sunProtect"


async def test_small_tilt(hass: HomeAssistant, site: Terrace) -> None:
    """A few percent are tilted at once: this does not mean that the entity only repeats the requested tilt."""
    awning = SimulatedAwning(hass, position=100, tilt=41)
    awning.optimistic_tilt = True
    await site.start(awning)
    site.press("closeAll")
    await site.run(3)
    assert awning.take() == [("tilt", MIDDLE)]
    await site.run(5)
    assert awning.take() == [("drive", 0)]
    awning.optimistic_tilt = False
    await site.run(10)
    site.press("sunProtect")
    await site.run(20)
    awning.take()
    site.press("closeAll")
    await site.run(5)
    assert awning.take() == [("tilt", MIDDLE), ("drive", 0)]


async def test_automatic_button_after_closing(hass: HomeAssistant, site: Terrace) -> None:
    """The awning was closed for the day: the button does not make an opened one of it."""
    hass.states.async_set(WARM, "28")
    awning = await site.start(SimulatedAwning(hass), **WARM_ONLY)
    site.press("closeAll")
    await site.run(20)
    site.press("autoAll")
    await site.run(330)
    assert (awning.position, site.action) == (0, "down")


@pytest.mark.parametrize("attribute", ["assumed_state", "optimistic_tilt"])
async def test_guessed_tilt(hass: HomeAssistant, site: Terrace, attribute: str) -> None:
    """The reported tilt is only the requested one: the whole time has to pass, also for a second command."""
    awning = SimulatedAwning(hass, position=100, tilt=0)
    setattr(awning, attribute, True)
    awning.report()
    await site.start(awning, awningTiltWait="10")
    host = site.entry.runtime_data
    host.async_user_drive(AWNING, 60)
    await site.run(3)
    host.async_user_drive(AWNING, 40)
    await site.run(3)
    assert awning.take() == [("tilt", MIDDLE)]
    await site.run(6)
    # the second command does not start the waiting again
    assert awning.take() == [("drive", 40)]


async def test_only_completely_tiltable(hass: HomeAssistant, site: Terrace, caplog: pytest.LogCaptureFixture) -> None:
    """There is no command for the middle: it only travels if somebody brought it there."""
    awning = await site.start(SimulatedAwning(hass, tilt=SUN, features=15 | 16 | 32))
    site.press("sunProtect")
    await site.run(5)
    assert awning.take() == []
    assert "cannot be tilted to a position" in caplog.text
    awning.tilt_target = awning.tilt = MIDDLE
    awning.report()
    site.press("sunProtect")
    await site.run(10)
    assert awning.take() == [("drive", 100)]


async def test_closed_awning_stays_closed_after_an_alarm(hass: HomeAssistant, site: Terrace) -> None:
    """The sun protection does not extend an awning that was closed for the day."""
    hass.states.async_set(WARM, "28")
    awning = await site.start(SimulatedAwning(hass), **WARM_ONLY, awningAlarmHold="0")
    site.press("openAll")
    await site.run(5)
    site.press("closeAll")
    await site.run(20)
    hass.states.async_set(WIND, "on")
    await site.run(620)
    hass.states.async_set(WIND, "off")
    awning.take()
    await site.run(620)
    assert (awning.take(), site.action) == ([], "down")


async def test_gusts(hass: HomeAssistant, site: Terrace) -> None:
    """After an alarm the sun protection waits, also after a restart. A button works at once."""
    hass.states.async_set(WARM, "28")
    awning = await site.start(SimulatedAwning(hass), **WARM_ONLY)
    site.press("openAll")
    await site.run(330)
    assert (awning.position, site.action) == (100, "sunProtect")
    for number in range(3):
        hass.states.async_set(WIND, "on")
        await site.run(20)
        hass.states.async_set(WIND, "off")
        await site.run(20)
        hass.states.async_set(WARM, str(29 + number))
        await site.run(20)
        assert awning.position == 0
    await hass.config_entries.async_reload(site.entry.entry_id)
    await site.run(600)
    assert awning.position == 0
    await site.run(600)
    assert (awning.position, site.action) == (100, "sunProtect")
    hass.states.async_set(WIND, "on")
    await site.run(20)
    hass.states.async_set(WIND, "off")
    await site.run(5)
    site.press("sunProtect")
    await site.run(20)
    assert awning.position == 100


async def test_another_alarm_after_a_fire(hass: HomeAssistant, site: Terrace) -> None:
    """The automatic pauses after a fire until a button is pressed."""
    hass.states.async_set(WARM, "28")
    awning = await site.start(SimulatedAwning(hass), **WARM_ONLY, awningAlarmHold="0")
    for alarm in (FIRE, WIND):
        hass.states.async_set(alarm, "on")
        await site.run(20)
        hass.states.async_set(alarm, "off")
        await site.run(20)
    assert site.action == "fire"
    await site.run(330)
    assert awning.position == 0
    site.press("openAll")
    await site.run(330)
    assert (awning.position, site.action) == (100, "sunProtect")


@pytest.mark.parametrize("command", ["button", "slider"])
async def test_retraction_after_a_reload(hass: HomeAssistant, site: Terrace, command: str) -> None:
    """The integration was reloaded while it waited for the tilt: the awning must not stay outside all night."""
    awning = await site.start(SimulatedAwning(hass, position=100, tilt=SUN))
    if command == "button":
        site.press("closeAll")
    else:
        site.entry.runtime_data.async_user_drive(AWNING, 0)
    await site.run(1)
    assert awning.take() == [("tilt", MIDDLE)]
    await hass.config_entries.async_reload(site.entry.entry_id)
    await site.run(30)
    assert (awning.position, site.level) == (0, 0)
    assert site.action == ("down" if command == "button" else "Manu_Mode")


@pytest.mark.parametrize("seed", range(6))
async def test_any_order_of_commands(hass: HomeAssistant, site: Terrace, seed: int) -> None:
    """Commands of all sources at random moments never break a rule, and an alarm always ends retracted."""
    rng = random.Random(seed)
    awning = await site.start(SimulatedAwning(hass, tilt=rng.choice([0, 30, 100])))
    host = site.entry.runtime_data
    for _ in range(60):
        match rng.randrange(6):
            case 0 | 1:
                site.press(rng.choice(["sunProtect", "openAll", "closeAll"]))
            case 2 if hass.states.get(WIND).state == "off":
                host.async_user_drive(AWNING, rng.randrange(0, 101, 10))
            case 3 if hass.states.get(WIND).state == "off":
                host.async_user_tilt(host.awning(AWNING), rng.randrange(0, 101, 10))
            case 4:
                hass.states.async_set(WIND, rng.choice(["on", "off"]))
            case 5:
                host.async_user_stop(AWNING)
        await site.run(rng.choice([0, 1, 2, 3, 5, 8, 13, 25]))
        assert awning.violations == []
    hass.states.async_set(WIND, "off")
    await site.run(1)
    hass.states.async_set(WIND, "on")
    await site.run(60)
    assert (awning.position, awning.tilt) == (0, MIDDLE)


async def test_event_only_with_a_command(hass: HomeAssistant, site: Terrace) -> None:
    """An awning that is where it should be already has no event, every other drive has exactly one."""
    moved = async_capture_events(hass, EVENT_MOVED)
    entries = async_capture_events(hass, EVENT_LOGBOOK_ENTRY)
    awning = await site.start(SimulatedAwning(hass), config={"logbook": True})

    def reports() -> list[tuple[str, Any]]:
        assert len(entries) == len(moved)
        result = [(event.data["reason"], event.data["position"]) for event in moved]
        moved.clear()
        entries.clear()
        return result

    # retracted already
    reports()
    hass.states.async_set(RAIN, "on")
    await site.run(60)
    assert (site.action, awning.take(), reports()) == ("rain", [], [])
    hass.states.async_set(RAIN, "off")
    await site.run(60)
    assert (awning.take(), reports()) == ([], [])
    # drive and tilt are one sequence
    site.press("sunProtect")
    await site.run(60)
    assert (awning.take(), reports()) == ([("drive", 100), ("tilt", SUN)], [("button", 100)])
    # it starts with the tilt
    hass.states.async_set(RAIN, "on")
    await site.run(2)
    assert (awning.take(), reports()) == ([("tilt", MIDDLE)], [("alarm_rain", 0)])
    # another alarm on the same way continues the sequence
    hass.states.async_set(WIND, "on")
    await site.run(60)
    assert (awning.take(), reports()) == ([("drive", 0)], [])


async def test_event_of_a_tilt(hass: HomeAssistant, site: Terrace) -> None:
    """The position is right, only the tilt is sent."""
    awning = await site.start(SimulatedAwning(hass, position=100))
    moved = async_capture_events(hass, EVENT_MOVED)
    host = site.entry.runtime_data
    for expected in (1, 0):
        await host.drive_awning(site.row, 100, "sunProtect")
        host.on_drive(site.row, 100, "button")
        await site.run(30)
        assert (len(awning.take()), len(moved)) == (expected, expected)
        moved.clear()


async def test_event_of_a_waiting_drive(hass: HomeAssistant, site: Terrace) -> None:
    """Nothing is reported while the awning is not available. The panel has events as well, if something is sent."""
    awning = await site.start(SimulatedAwning(hass, position=100))
    moved = async_capture_events(hass, EVENT_MOVED)
    awning.available = False
    awning.report()
    hass.states.async_set(WIND, "on")
    await site.run(60)
    assert moved == []
    awning.available = True
    awning.report()
    await site.run(60)
    assert [event.data["reason"] for event in moved] == ["alarm_wind"]
    hass.states.async_set(WIND, "off")
    await site.run(60)
    awning.take()
    moved.clear()
    position = awning.position
    for level, expected in ((position, []), (40, ["panel"])):
        site.entry.runtime_data.async_user_drive(AWNING, level)
        await site.run(60)
        assert [event.data["reason"] for event in moved] == expected
