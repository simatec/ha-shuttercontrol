"""Tests with the real core: Home Assistant entities in, services out."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.util import dt as dt_util

from .conftest import make_entry, settle, setup, shutter

COVER = "cover.kitchen"
WINDOW = "binary_sensor.window"


class SimulatedCover:
    """A cover that needs some reports to reach its position."""

    def __init__(self, hass: HomeAssistant, entity_id: str = COVER, position: int = 100) -> None:
        """Register the service and report the position."""
        self.hass = hass
        self.entity_id = entity_id
        self.position = position
        self.commands: list[int] = []
        hass.services.async_register("cover", "set_cover_position", self._set_position)
        self.report("open")

    @callback
    def _set_position(self, call: ServiceCall) -> None:
        self.commands.append(call.data["position"])
        self.move(call.data["position"])

    def move(self, target: int) -> None:
        """Drive with intermediate positions."""
        self.report("open")
        start = self.position
        for step in (1, 2, 3):
            self.position = start + (target - start) * step // 4
            self.report("opening" if target > start else "closing")
        self.position = target
        self.report("open" if target else "closed")

    def report(self, state: str) -> None:
        """Write the state of the entity."""
        self.hass.states.async_set(
            self.entity_id, state, {"current_position": self.position, "supported_features": 15}
        )


async def run_for(hass: HomeAssistant, freezer: FrozenDateTimeFactory, seconds: int, step: int = 1) -> None:
    """Let the time pass in small steps."""
    for _ in range(0, seconds, step):
        freezer.tick(step)
        async_fire_time_changed(hass)
        await settle(hass)


def value(entry: MockConfigEntry, state_id: str) -> Any:
    """Value of an own state."""
    state = entry.runtime_data.states.get(state_id)
    return None if state is None else state.val


@pytest.fixture(autouse=True)
async def noon(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """Wednesday, 01.07.2026 12:00 in Berlin."""
    await hass.config.async_set_time_zone("Europe/Berlin")
    hass.config.latitude, hass.config.longitude = 52.5, 13.4
    freezer.move_to(datetime(2026, 7, 1, 12, 0, tzinfo=dt_util.get_default_time_zone()))


async def test_start(hass: HomeAssistant, freezer: FrozenDateTimeFactory, caplog: pytest.LogCaptureFixture) -> None:
    """States and times are calculated from the location of Home Assistant."""
    SimulatedCover(hass)
    row = shutter()
    del row["lightValueDown"], row["lightValueUp"]
    entry = await setup(hass, make_entry(row, lightsensorDown=123))
    host = entry.runtime_data
    # the values of older configurations are completed without a restart
    assert entry.options["events"][0]["lightValueDown"] == "123"
    assert entry.runtime_data is host
    assert "currentAction" not in entry.options["events"][0]

    await run_for(hass, freezer, 10)
    assert hass.states.get("switch.kitchen_automatic_up").state == "on"
    assert hass.states.get("switch.kitchen_automatic_sun_protection").state == "on"
    assert hass.states.get("sensor.kitchen_last_automatic_action").state == "none"
    assert hass.states.get("sensor.shuttercontrol_sunrise").state == "04:47"
    assert hass.states.get("sensor.shuttercontrol_sunset").state == "21:32"
    assert hass.states.get("sensor.shuttercontrol_up_time_living_area").state == "05:17"
    assert hass.states.get("switch.shuttercontrol_christmas_mode").state == "off"
    await run_for(hass, freezer, 300, 10)
    assert float(hass.states.get("sensor.shuttercontrol_current_sun_elevation").state) > 55
    await hass.config_entries.async_unload(entry.entry_id)
    assert "ERROR" not in caplog.text


async def test_buttons_and_manual_drive(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """A drive of the automation is not taken for a manual one, a real manual drive is."""
    cover = SimulatedCover(hass)
    entry = await setup(hass, make_entry(shutter(typeUp="living", typeDown="living")))
    await run_for(hass, freezer, 10)

    await hass.services.async_call(
        "button", "press", {"entity_id": "button.shuttercontrol_close_all_shutters"}, blocking=True
    )
    await run_for(hass, freezer, 40)
    assert cover.commands == [0]
    assert value(entry, "shutters.autoLevel.Kitchen") == 0
    action = value(entry, "shutters.autoState.Kitchen")
    assert action not in ("Manu_Mode", "none")
    assert entry.runtime_data.states["control.closeAll"].ack is True

    cover.move(45)
    await run_for(hass, freezer, 20)
    assert value(entry, "shutters.autoState.Kitchen") == "Manu_Mode"
    assert value(entry, "shutters.autoLevel.Kitchen") == 45
    assert cover.commands == [0]

    # the action survives a restart
    assert await hass.config_entries.async_reload(entry.entry_id)
    await run_for(hass, freezer, 30)
    assert entry.runtime_data.adapter.shutter_settings[0]["currentAction"] == "Manu_Mode"
    assert cover.commands == [0]
    await hass.config_entries.async_unload(entry.entry_id)


async def test_timed_drive(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """The shutter goes down and up at the configured times, unless its switch is off."""
    cover = SimulatedCover(hass)
    entry = await setup(
        hass,
        make_entry(
            shutter(typeUp="living", typeDown="living"),
            livingAutomatic="livingTime",
            W_shutterDownLiving="12:05",
            W_shutterUpLivingMax="12:10",
        ),
    )
    await run_for(hass, freezer, 240, 10)
    assert cover.commands == []
    await run_for(hass, freezer, 120, 5)
    assert cover.commands == [0]
    assert value(entry, "shutters.autoState.Kitchen") == "down"
    await hass.services.async_call("switch", "turn_off", {"entity_id": "switch.kitchen_automatic_up"}, blocking=True)
    await run_for(hass, freezer, 360, 5)
    assert cover.commands == [0]
    assert entry.runtime_data.states["shutters.autoUp.Kitchen"].ack is True
    await hass.config_entries.async_unload(entry.entry_id)


async def test_window(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """Lock-out protection: opening the window raises the shutter, closing it brings the shutter back."""
    cover = SimulatedCover(hass)
    hass.states.async_set(WINDOW, "off")
    entry = await setup(
        hass,
        make_entry(
            shutter(
                typeUp="living",
                typeDown="living",
                triggerID=WINDOW,
                triggerState="false",
                triggerDrive="80",
                triggerChange="upDown",
            )
        ),
    )
    await run_for(hass, freezer, 10)
    await hass.services.async_call(
        "button", "press", {"entity_id": "button.shuttercontrol_close_all_shutters"}, blocking=True
    )
    await run_for(hass, freezer, 40)
    assert cover.commands == [0]
    hass.states.async_set(WINDOW, "on")
    await run_for(hass, freezer, 40)
    assert cover.commands == [0, 80]
    assert value(entry, "shutters.autoState.Kitchen") == "triggered"
    # a report without change does nothing
    hass.states.async_set(WINDOW, "on", {"battery": 90})
    await run_for(hass, freezer, 40)
    hass.states.async_set(WINDOW, "off")
    await run_for(hass, freezer, 60)
    assert cover.commands == [0, 80, 0]
    await hass.config_entries.async_unload(entry.entry_id)


async def test_alarm(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """A wind alarm drives the shutter."""
    cover = SimulatedCover(hass, position=0)
    hass.states.async_set("binary_sensor.wind", "off")
    entry = await setup(
        hass,
        make_entry(
            shutter(typeUp="living", typeDown="living", enableAlarmWind1=True),
            alarmWind1="binary_sensor.wind",
            alarmWind1Level=100,
        ),
    )
    await run_for(hass, freezer, 10)
    hass.states.async_set("binary_sensor.wind", "on")
    await run_for(hass, freezer, 30)
    assert cover.commands == [100]
    await hass.config_entries.async_unload(entry.entry_id)


async def test_holiday_changes_the_times(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """The switch and the holiday entity select the times of the weekend."""
    hass.states.async_set("binary_sensor.holiday", "off")
    entry = await setup(
        hass,
        make_entry(
            publicHolInstance="binary_sensor.holiday",
            livingAutomatic="livingTime",
            W_shutterUpLivingMax="06:00",
            WE_shutterUpLivingMax="09:00",
        ),
    )
    await run_for(hass, freezer, 10)
    sensor = "sensor.shuttercontrol_up_time_living_area"
    assert hass.states.get(sensor).state == "06:00"
    hass.states.async_set("binary_sensor.holiday", "on")
    await hass.async_block_till_done(wait_background_tasks=False)
    await run_for(hass, freezer, 2)
    assert hass.states.get(sensor).state == "09:00"
    hass.states.async_set("binary_sensor.holiday", "off")
    await run_for(hass, freezer, 2)
    assert hass.states.get(sensor).state == "06:00"
    await hass.services.async_call("switch", "turn_on", {"entity_id": "switch.shuttercontrol_holiday"}, blocking=True)
    await run_for(hass, freezer, 2)
    assert hass.states.get(sensor).state == "09:00"
    await hass.config_entries.async_unload(entry.entry_id)


async def test_deleted_shutter(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """The core deletes the states of a shutter that is no longer configured."""
    SimulatedCover(hass)
    entry = await setup(hass, make_entry(shutter(), shutter("Bath", "cover.bath")))
    await run_for(hass, freezer, 10)
    assert value(entry, "shutters.autoUp.Bath") is True
    hass.config_entries.async_update_entry(entry, options={**entry.options, "events": [shutter()]})
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert hass.states.get("switch.bath_automatic_up") is None
    await run_for(hass, freezer, 20)
    assert not [state_id for state_id in entry.runtime_data.states if state_id.endswith(".Bath")]
    assert not [state_id for state_id in entry.runtime_data.objects if state_id.endswith(".Bath")]
    assert value(entry, "shutters.autoUp.Kitchen") is True
    await hass.config_entries.async_unload(entry.entry_id)


async def test_christmas_period(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """The period starts shortly after midnight, a manual change stays until it ends."""
    freezer.move_to(datetime(2026, 11, 30, 23, 59, tzinfo=dt_util.get_default_time_zone()))
    entry = await setup(hass, make_entry())
    await run_for(hass, freezer, 10)
    assert hass.states.get("binary_sensor.shuttercontrol_christmas_period_active").state == "off"
    await run_for(hass, freezer, 60, 5)
    assert hass.states.get("binary_sensor.shuttercontrol_christmas_period_active").state == "on"
    assert hass.states.get("switch.shuttercontrol_christmas_mode").state == "on"
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": "switch.shuttercontrol_christmas_mode"}, blocking=True
    )
    await run_for(hass, freezer, 2)
    freezer.tick(timedelta(days=1))
    async_fire_time_changed(hass)
    await settle(hass)
    assert hass.states.get("switch.shuttercontrol_christmas_mode").state == "off"
    await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("position", [100, 60], ids=["old position", "intermediate position"])
@pytest.mark.parametrize("wait", [2, 60])
@pytest.mark.parametrize("unavailable", [False, True])
async def test_restart_during_a_drive(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, position: int, wait: int, unavailable: bool
) -> None:
    """A restart between the command and the final position does not end in the manual mode."""
    cover = SimulatedCover(hass)
    cover.move = lambda target: None  # type: ignore[method-assign]
    entry = await setup(hass, make_entry(shutter(typeUp="living", typeDown="living")))
    await run_for(hass, freezer, 12)
    entry.runtime_data.async_user_command("control.closeLiving", True)
    await run_for(hass, freezer, 1)
    assert cover.commands == [0]
    if position != 100:
        cover.position = position
        cover.report("open")
    if unavailable:
        hass.states.async_set(COVER, "unavailable")

    assert await hass.config_entries.async_reload(entry.entry_id)
    await run_for(hass, freezer, 1)
    cover.report("open")
    await run_for(hass, freezer, wait)
    assert value(entry, "shutters.autoState.Kitchen") == "down"
    cover.position = 0
    cover.report("closed")
    await run_for(hass, freezer, 20)
    assert value(entry, "shutters.autoState.Kitchen") == "down"
    assert value(entry, "shutters.autoLevel.Kitchen") == 0
    state = await entry.runtime_data.get_foreign_state(COVER)
    assert (state.val, state.ack) == (0, True)

    # the drive is finished: the next change is a manual one
    cover.position = 45
    cover.report("open")
    await run_for(hass, freezer, 20)
    assert value(entry, "shutters.autoState.Kitchen") == "Manu_Mode"
    await hass.config_entries.async_unload(entry.entry_id)


async def test_restart_and_the_cover_never_arrives(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """The time limit of the drive goes on after a restart, then the reported position counts."""
    cover = SimulatedCover(hass)
    cover.move = lambda target: None  # type: ignore[method-assign]
    entry = await setup(hass, make_entry(shutter(typeUp="living", typeDown="living")))
    await run_for(hass, freezer, 12)
    entry.runtime_data.async_user_command("control.closeLiving", True)
    await run_for(hass, freezer, 100, 10)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await run_for(hass, freezer, 60, 10)
    assert (await entry.runtime_data.get_foreign_state(COVER)).val == 0
    await run_for(hass, freezer, 40, 10)
    assert (await entry.runtime_data.get_foreign_state(COVER)).val == 100
    await hass.config_entries.async_unload(entry.entry_id)
