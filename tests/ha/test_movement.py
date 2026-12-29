"""Pause switches, reasons of the movements, last alive time."""

from __future__ import annotations

import json
from typing import Any

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.shuttercontrol.const import EVENT_MOVED
from custom_components.shuttercontrol.core.reasons import REASONS as CORE_REASONS
from custom_components.shuttercontrol.hass_host import HassHost, storage_key
from custom_components.shuttercontrol.movement import REASONS, logbook_message
from homeassistant.const import EVENT_LOGBOOK_ENTRY
from homeassistant.core import HomeAssistant

from .conftest import StubCore, make_entry, settle, setup, shutter
from .test_host import COVER, cover, pass_time
from .test_init import COMPONENT, find_device

PAUSES = {"control.pause": "switch.shuttercontrol_pause", "shutters.pause.Kitchen": "switch.kitchen_pause"}


@pytest.mark.parametrize(("state_id", "entity_id"), PAUSES.items())
async def test_pause_switches(hass: HomeAssistant, loaded: MockConfigEntry, state_id: str, entity_id: str) -> None:
    """They always exist, are acknowledged at once and survive a reload."""
    assert hass.states.get(entity_id).state == "off"
    await hass.services.async_call("switch", "turn_on", {"entity_id": entity_id}, blocking=True)
    state = await loaded.runtime_data.get_state(state_id)
    assert (state.val, state.ack) == (True, True)
    assert await hass.config_entries.async_reload(loaded.entry_id)
    await settle(hass)
    assert hass.states.get(entity_id).state == "on"
    assert (await loaded.runtime_data.get_state(state_id)).val is True
    for other in PAUSES.values():
        assert hass.states.get(other).state == ("on" if other == entity_id else "off")
    await hass.services.async_call("switch", "turn_off", {"entity_id": entity_id}, blocking=True)
    assert (await loaded.runtime_data.get_state(state_id)).val is False


async def test_pause_of_a_deleted_device(hass: HomeAssistant, stub_core: type[StubCore]) -> None:
    """A new device with the same name is not paused."""
    entry = await setup(hass, make_entry(shutter(), shutter("Bath", "cover.bath")))
    hass.states.async_set("cover.bath", "open", {"current_position": 100})
    entry.runtime_data.async_user_command("shutters.pause.Bath", True)
    entry.runtime_data.on_drive(entry.runtime_data.config["events"][1], 0, "schedule")
    both = entry.options["events"]
    for rows in (both[:1], both):
        hass.config_entries.async_update_entry(entry, options={**entry.options, "events": rows})
        assert await hass.config_entries.async_reload(entry.entry_id)
        assert ("shutters.pause.Bath" in entry.runtime_data.states) is (len(rows) == 2)
        assert (hass.states.get("switch.bath_pause") is not None) is (len(rows) == 2)
    assert hass.states.get("switch.bath_pause").state == "off"
    assert entry.runtime_data.reasons == {}
    await hass.config_entries.async_unload(entry.entry_id)


async def test_last_known_value(hass: HomeAssistant, stub_core: type[StubCore]) -> None:
    """Condition, sleep and pause entities keep their value while they are not available."""
    ids = {"sunConditionEntity": "binary_sensor.c", "sleepEntity": "input_boolean.s", "pauseEntity": "schedule.p"}
    entry = await setup(hass, make_entry(shutter(**ids)))
    host: HassHost = entry.runtime_data
    for entity_id in ids.values():
        assert await host.get_foreign_state(entity_id) is None
        assert not host.is_available(entity_id)
        hass.states.async_set(entity_id, "on")
        await settle(hass)
        assert host.is_available(entity_id)
        hass.states.async_set(entity_id, "unavailable")
        await settle(hass)
        assert (await host.get_foreign_state(entity_id)).val is True
        assert not host.is_available(entity_id)
    assert await hass.config_entries.async_reload(entry.entry_id)
    for entity_id in ids.values():
        assert (await entry.runtime_data.get_foreign_state(entity_id)).val is True
    await hass.config_entries.async_unload(entry.entry_id)


# ---- reasons -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("logbook", [False, True])
async def test_event(hass: HomeAssistant, stub_core: type[StubCore], logbook: bool) -> None:
    """Every movement has an event, the logbook has an entry if it is wanted."""
    moved, entries = async_capture_events(hass, EVENT_MOVED), async_capture_events(hass, EVENT_LOGBOOK_ENTRY)
    entry = await setup(hass, make_entry(shutter(), logbook=logbook))
    host: HassHost = entry.runtime_data
    host.on_drive(host.config["events"][0], 0, "schedule")  # the entity does not exist, nothing was sent
    hass.states.async_set("cover.kitchen", "open", {"current_position": 100, "supported_features": 15})
    sensor = "sensor.kitchen_last_automatic_action"
    await host.set_state("shutters.autoState.Kitchen", "up", True)
    assert "reason" not in hass.states.get(sensor).attributes

    row = host.config["events"][0]
    row["currentAction"] = "down"
    host.on_drive(row, "20", "schedule")
    await host.set_state("shutters.autoState.Kitchen", "down", True)
    await settle(hass)
    assert [event.data for event in moved] == [
        {
            "entity_id": "cover.kitchen",
            "name": "Kitchen",
            "device_id": find_device(hass, "shutter_Kitchen").id,
            "position": 20,
            "reason": "schedule",
            "action": "down",
        }
    ]
    assert [event.data for event in entries] == (
        [
            {
                "name": "Kitchen",
                "message": "moves to 20 % (Schedule)",
                "domain": "shuttercontrol",
                "entity_id": "cover.kitchen",
            }
        ]
        if logbook
        else []
    )
    assert hass.states.get(sensor).attributes["reason"] == "schedule"
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert hass.states.get(sensor).attributes["reason"] == "schedule"
    # moved by somebody else
    await entry.runtime_data.set_state("shutters.autoState.Kitchen", "Manu_Mode", True)
    assert hass.states.get(sensor).attributes["reason"] == "manual"
    await hass.config_entries.async_unload(entry.entry_id)


async def test_event_of_the_panel(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """The slider of the overview."""
    async_mock_service(hass, "cover", "set_cover_position")
    moved = async_capture_events(hass, EVENT_MOVED)
    loaded.runtime_data.async_user_drive("cover.kitchen", 40)
    await settle(hass)
    assert (moved[0].data["reason"], moved[0].data["position"]) == ("panel", 40)
    await loaded.runtime_data.set_state("shutters.autoState.Kitchen", "Manu_Mode", True)
    assert loaded.runtime_data.reasons == {"Kitchen": "panel"}


async def test_event_of_an_awning(hass: HomeAssistant, stub_core: type[StubCore]) -> None:
    """With its tilt."""
    hass.states.async_set("cover.kitchen", "open", {"current_position": 0, "supported_features": 255})
    row = shutter(deviceType="awning", awningTiltSun="70")
    moved = async_capture_events(hass, EVENT_MOVED)
    entry = await setup(hass, make_entry(row))
    core_row = entry.runtime_data.config["events"][0]
    core_row["currentAction"] = "sunProtect"
    async_mock_service(hass, "cover", "set_cover_position")
    async_mock_service(hass, "cover", "set_cover_tilt_position")
    await entry.runtime_data.drive_awning(core_row, 30, "sunProtect")
    entry.runtime_data.on_drive(core_row, 30, "sun_protection_start")
    await settle(hass)
    assert moved[0].data["tilt"] == 70
    await hass.config_entries.async_unload(entry.entry_id)


def test_logbook_texts() -> None:
    """German, otherwise English; an unknown reason stays readable."""
    assert logbook_message("de", "alarm_wind", 100) == "fährt auf 100 % (Windalarm)"
    assert logbook_message("de-CH", "sun_protection_start", 30.5, 70) == (
        "fährt auf 30.5 %, Neigung 70 % (Beginn des Sonnenschutzes)"
    )
    assert logbook_message("de", "schedule", 0, 20, slats=True).startswith("fährt auf 0 %, Lamellen 20 %")
    assert logbook_message("fr", "sleep_end", 0) == "moves to 0 % (Nobody is asleep any more)"
    assert logbook_message("en", "something_new", 0) == "moves to 0 % (something new)"
    # every reason of the core has a text, the same one as in the attribute of the sensor
    assert set(REASONS) == set(CORE_REASONS)
    for index, language in enumerate(("en", "de")):
        strings = json.loads((COMPONENT / "translations" / f"{language}.json").read_text())
        texts = strings["entity"]["sensor"]["auto_state"]["state_attributes"]["reason"]["state"]
        assert {key: text[index] for key, text in REASONS.items()} == {
            key: text for key, text in texts.items() if key != "manual"
        }


# ---- last alive time ---------------------------------------------------------------------------------


async def test_last_alive(hass: HomeAssistant, stub_core: type[StubCore], freezer: FrozenDateTimeFactory) -> None:
    """The time of the unload is known in the next run and does not change during it."""
    entry = await setup(hass, make_entry(shutter()))
    host: HassHost = entry.runtime_data
    assert host.last_alive_ms() is None
    host.store_alive(1000)
    assert host.last_alive_ms() is None  # constant during a run
    # as the core does it on every unload
    StubCore.instances[0].on_unload = lambda: _store_alive(host, 2000)
    for _ in range(2):  # a run that stored nothing keeps the time
        assert await hass.config_entries.async_reload(entry.entry_id)
        await settle(hass)
        assert entry.runtime_data.last_alive_ms() == 2000
    await hass.config_entries.async_unload(entry.entry_id)


async def _store_alive(host: HassHost, ms: int) -> None:
    host.store_alive(ms)


async def test_alive_time_after_a_crash(
    hass: HomeAssistant, stub_core: type[StubCore], freezer: FrozenDateTimeFactory, hass_storage: dict[str, Any]
) -> None:
    """The time is written soon, not only with the next unload."""
    entry = await setup(hass, make_entry(shutter()))
    entry.runtime_data.store_alive(5000)
    for _ in range(3):
        freezer.tick(1)
        async_fire_time_changed(hass)
        await settle(hass)
    assert hass_storage[storage_key(entry.entry_id)]["data"]["alive"] == 5000
    await hass.config_entries.async_unload(entry.entry_id)


async def test_last_level(hass: HomeAssistant, stub_core: type[StubCore], freezer: FrozenDateTimeFactory) -> None:
    """The position of the previous run does not change with the reports of this one."""
    async_mock_service(hass, "cover", "set_cover_position")
    cover(hass, "open", 70)
    entry = await setup(hass, make_entry(shutter()))
    assert entry.runtime_data.last_level(COVER) is None  # there was no previous run
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert entry.runtime_data.last_level(COVER) == 70

    # moved while the integration is not running
    await hass.config_entries.async_unload(entry.entry_id)
    cover(hass, "open", 60)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await settle(hass)
    host: HassHost = entry.runtime_data
    assert (host.last_level(COVER), (await host.get_foreign_state(COVER)).val) == (70, 60)

    # reached after an own command: the requested position, as in get_foreign_state()
    await host.set_foreign_state(COVER, 30)
    cover(hass, "closing", 40)
    cover(hass, "open", 31)
    await pass_time(hass, freezer, 6)
    assert host.last_level(COVER) == 70
    assert await hass.config_entries.async_reload(entry.entry_id)
    host = entry.runtime_data
    assert (host.last_level(COVER), (await host.get_foreign_state(COVER)).val) == (30, 30)
    assert host.last_level("cover.other") is None
    await hass.config_entries.async_unload(entry.entry_id)


async def test_person_drives_are_reported_to_the_core(hass: HomeAssistant, stub_core: type[StubCore]) -> None:
    """Slider, tilt and stop of the panel: the core hears of them together with the command."""
    for service in ("set_cover_position", "set_cover_tilt_position", "stop_cover"):
        async_mock_service(hass, "cover", service)
    attributes = {"current_position": 0, "current_tilt_position": 50, "supported_features": 255}
    hass.states.async_set(COVER, "open", attributes)
    entry = await setup(hass, make_entry(shutter(deviceType="awning")))
    host, core = entry.runtime_data, StubCore.instances[0]
    host.async_user_drive(COVER, 40)
    assert core.person_drives == [(COVER, 40)]
    host.async_user_stop(COVER)
    assert core.person_drives == [(COVER, 40), (COVER, None)]
    host.async_user_tilt(host.awning(COVER), 30)
    assert core.person_drives == [(COVER, 40), (COVER, None), (COVER, None)]
    await hass.config_entries.async_unload(entry.entry_id)


async def test_moved_by_remote_after_the_panel(
    hass: HomeAssistant, loaded: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """The reason changes although the device is in the manual mode already."""
    async_mock_service(hass, "cover", "set_cover_position")
    host: HassHost = loaded.runtime_data
    sensor = "sensor.kitchen_last_automatic_action"
    host.async_user_drive(COVER, 40)
    await host.set_state("shutters.autoState.Kitchen", "Manu_Mode", True)
    assert hass.states.get(sensor).attributes["reason"] == "panel"
    host.on_person_moved(host.config["events"][0])
    await settle(hass)
    assert (hass.states.get(sensor).state, hass.states.get(sensor).attributes["reason"]) == ("Manu_Mode", "manual")
    assert await hass.config_entries.async_reload(loaded.entry_id)
    assert hass.states.get(sensor).attributes["reason"] == "manual"
