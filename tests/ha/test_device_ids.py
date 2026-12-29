"""The permanent ids of the devices: their name and entity can be changed without losing anything."""

from __future__ import annotations

import json
from typing import Any

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.shuttercontrol.const import DEFAULT_CONFIG, DOMAIN
from custom_components.shuttercontrol.hass_host import follow_names, storage_key
from custom_components.shuttercontrol.settings import validate_config
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er

from .conftest import StubCore, make_entry, setup, shutter
from .test_end_to_end import SimulatedCover, noon, run_for, value  # noqa: F401

CHANNELS = {
    "autoUp": "switch", "autoDown": "switch", "autoSun": "switch", "pause": "switch",
    "autoState": "sensor", "autoLevel": "sensor",
}  # fmt: skip


async def save(hass: HomeAssistant, client: Any, config: dict[str, Any]) -> dict[str, Any]:
    """Save like the panel and return the stored configuration."""
    await client.send_json_auto_id({"type": "shuttercontrol/config/save", "config": config})
    response = await client.receive_json()
    assert response["success"], response
    await hass.async_block_till_done()
    await client.send_json_auto_id({"type": "shuttercontrol/config/get"})
    return (await client.receive_json())["result"]["config"]


def registries(hass: HomeAssistant) -> tuple[dict[str, str], dict[str, str]]:
    """Registry ids of the devices by name, and of the entities by entity id."""
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), "test_entry")
    entities = er.async_entries_for_config_entry(er.async_get(hass), "test_entry")
    return {device.name: device.id for device in devices}, {entity.entity_id: entity.id for entity in entities}


async def test_rename_keeps_everything(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, hass_ws_client: WebSocketGenerator
) -> None:
    """With the real core: another name and another motor."""
    hass.states.async_set("cover.new_motor", "open", {"current_position": 100, "supported_features": 15})
    SimulatedCover(hass)
    entry = await setup(hass, make_entry(shutter()))
    await run_for(hass, freezer, 5)
    devices, entities = registries(hass)
    dr.async_get(hass).async_update_device(devices["Kitchen"], name_by_user="My kitchen")
    er.async_get(hass).async_update_entity("switch.kitchen_pause", new_entity_id="switch.stop_it")
    for entity_id in ("switch.kitchen_automatic_up", "switch.kitchen_automatic_sun_protection"):
        assert entity_id in entities
        await hass.services.async_call("switch", "turn_off", {"entity_id": entity_id}, blocking=True)
    await hass.services.async_call("switch", "turn_on", {"entity_id": "switch.stop_it"}, blocking=True)
    await run_for(hass, freezer, 5)
    entry.runtime_data.adapter.shutter_settings[0]["currentAction"] = "sunProtect"

    client = await hass_ws_client(hass)
    config = dict(entry.options)
    row = {**config["events"][0], "shutterName": "Dining. room", "name": "cover.new_motor"}
    saved = await save(hass, client, {**config, "events": [row]})
    assert saved["events"][0]["id"] == "device1"
    # what is there right after the restart, before anything drives
    stored = json.loads(entry.runtime_data.states["shutters.currentStates"].val)
    assert list(stored) == ["Dining__room"]
    assert (stored["Dining__room"]["shutterName"], stored["Dining__room"]["currentAction"]) == (
        "Dining. room",
        "sunProtect",
    )
    await run_for(hass, freezer, 10)

    new_devices, new_entities = registries(hass)
    assert new_devices == {"ShutterControl": devices["ShutterControl"], "Dining. room": devices["Kitchen"]}
    entities["switch.stop_it"] = entities.pop("switch.kitchen_pause")
    assert new_entities == entities
    assert dr.async_get(hass).async_get(devices["Kitchen"]).name_by_user == "My kitchen"
    for entity_id, state in (
        ("switch.kitchen_automatic_up", "off"), ("switch.kitchen_automatic_down", "on"),
        ("switch.kitchen_automatic_sun_protection", "off"), ("switch.stop_it", "on"),
    ):  # fmt: skip
        assert hass.states.get(entity_id).state == state, entity_id
    assert not [state_id for state_id in entry.runtime_data.states if "Kitchen" in state_id]
    # they still work
    await hass.services.async_call("switch", "turn_on", {"entity_id": "switch.kitchen_automatic_up"}, blocking=True)
    await run_for(hass, freezer, 5)
    assert value(entry, "shutters.autoUp.Dining__room") is True
    await hass.config_entries.async_unload(entry.entry_id)


async def test_swapped_names(hass: HomeAssistant, stub_core: type[StubCore]) -> None:
    """Each device keeps its own values."""
    entry = await setup(hass, make_entry(shutter("A", "cover.a"), shutter("B", "cover.b")))
    await entry.runtime_data.set_state("shutters.autoUp.A", False, True)
    await entry.runtime_data.set_state("shutters.autoUp.B", True, True)
    before = registries(hass)
    rows = [{**row, "shutterName": name} for row, name in zip(entry.options["events"], "BA", strict=True)]
    hass.config_entries.async_update_entry(entry, options={**entry.options, "events": rows})
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    devices, entities = registries(hass)
    assert (devices["A"], devices["B"], entities) == (before[0]["B"], before[0]["A"], before[1])
    assert value(entry, "shutters.autoUp.B") is False
    assert value(entry, "shutters.autoUp.A") is True
    assert (hass.states.get("switch.a_automatic_up").state, hass.states.get("switch.b_automatic_up").state) == (
        "off",
        "on",
    )
    await hass.config_entries.async_unload(entry.entry_id)


async def test_a_deleted_device_is_not_inherited(
    hass: HomeAssistant, stub_core: type[StubCore], hass_ws_client: WebSocketGenerator
) -> None:
    """A new device gets a new id, and nothing of a deleted one with the same name."""
    entry = await setup(hass, make_entry(shutter("A", "cover.a"), shutter("B", "cover.b")))
    await entry.runtime_data.set_state("shutters.autoUp.B", False, True)
    old = registries(hass)[0]["B"]
    client = await hass_ws_client(hass)
    config = dict(entry.options)
    # "A" is renamed to the name of the deleted "B"
    saved = await save(hass, client, {**config, "events": [{**config["events"][0], "shutterName": "B"}]})
    assert [row["id"] for row in saved["events"]] == ["device1"]
    assert value(entry, "shutters.autoUp.B") is not False
    assert registries(hass)[0]["B"] != old
    # the panel sends new devices and copies without an id
    saved = await save(hass, client, {**saved, "events": [*saved["events"], shutter("C", "cover.c")]})
    assert [row["id"] for row in saved["events"]] == ["device1", "device3"]
    await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        ([("", "A")], ["device1"]),  # an import of an older version
        ([("", "X"), ("", "B")], ["device8", "device4"]),
        ([("device1", "A"), ("device1", "A copy")], ["device1", "device8"]),
        ([("", "A"), ("device1", "X")], ["device8", "device1"]),
        ([("device01", "X"), (7, "Y"), (None, "Z")], ["device8", "device9", "device10"]),
        ([("device20", "X"), ("", "Y")], ["device20", "device21"]),
    ],
)
def test_ids_are_assigned(rows: list[tuple[Any, str]], expected: list[str]) -> None:
    """By the backend, unique and never used twice."""
    previous = {"lastDevice": 7, "events": [shutter("A", id="device1"), shutter("B", id="device4")]}
    saved = validate_config({"events": [shutter(name, "cover.x", id=row_id) for row_id, name in rows]}, previous)
    assert [row["id"] for row in saved["events"]] == expected
    assert saved["lastDevice"] == max(7, *(int(row_id[6:]) for row_id in expected))


async def test_migration(hass: HomeAssistant, stub_core: type[StubCore], hass_storage: dict[str, Any]) -> None:
    """An installation of an older version: the devices, entities and values stay."""
    names = {"Kitchen": "Kitchen", "Bath. room": "Bath__room", "device1": "device1"}
    rows = [shutter(name, f"cover.c{index}") for index, name in enumerate(names)]
    for row in rows:
        del row["id"]
    config = {key: value for key, value in DEFAULT_CONFIG.items() if key != "lastDevice"}
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id=DOMAIN, entry_id="test_entry", version=1, minor_version=1,
        options={**config, "events": rows},
    )  # fmt: skip
    entry.add_to_hass(hass)
    devices, entities = dr.async_get(hass), er.async_get(hass)
    main = devices.async_get_or_create(config_entry_id=entry.entry_id, identifiers={(DOMAIN, DOMAIN)})
    expected = {main.id: DOMAIN}
    entity_ids = {}
    for index, (name, device_name) in enumerate(names.items(), start=1):
        device = devices.async_get_or_create(
            config_entry_id=entry.entry_id, identifiers={(DOMAIN, f"shutter_{device_name}")}, name=name
        )
        expected[device.id] = f"device{index}"
        for channel, platform in CHANNELS.items():
            entity = entities.async_get_or_create(
                platform, DOMAIN, f"{DOMAIN}_shutters.{channel}.{device_name}", config_entry=entry,
                device_id=device.id, suggested_object_id=f"my_{index}_{channel}",
            )  # fmt: skip
            entity_ids[entity.entity_id] = (entity.id, device.id, f"{DOMAIN}_device{index}_{channel}")
    area = entities.async_get_or_create("switch", DOMAIN, f"{DOMAIN}_control.autoLiving", config_entry=entry)
    hass_storage[storage_key(entry.entry_id)] = {
        "version": 1, "minor_version": 1, "key": storage_key(entry.entry_id),
        "data": {"states": {"shutters.autoUp.Bath__room": {"val": False, "ack": True, "ts": 1, "lc": 1, "from": ""}}},
    }  # fmt: skip

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert (entry.version, entry.minor_version, entry.options["lastDevice"]) == (1, 2, 3)
    assert [row["id"] for row in entry.options["events"]] == ["device1", "device2", "device3"]
    found = dr.async_entries_for_config_entry(devices, entry.entry_id)
    assert {device.id: next(iter(device.identifiers))[1] for device in found} == expected
    for entity_id, (registry_id, device_id, unique_id) in entity_ids.items():
        entity = entities.async_get(entity_id)
        assert (entity.id, entity.device_id, entity.unique_id) == (registry_id, device_id, unique_id)
    assert entities.async_get(area.entity_id).unique_id == area.unique_id
    # nothing was created a second time
    per_device = [entity for entity in entities.entities.values() if entity.device_id in expected]
    assert len([entity for entity in per_device if entity.device_id != main.id]) == len(entity_ids)
    assert hass.states.get("switch.my_2_autoup").state == "off"
    await hass.config_entries.async_unload(entry.entry_id)


async def test_a_newer_version_is_refused(hass: HomeAssistant, stub_core: type[StubCore]) -> None:
    """Its configuration is not touched."""
    entry = MockConfigEntry(domain=DOMAIN, unique_id=DOMAIN, version=2, options={"events": []})
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.options == {"events": []}


async def test_rows_without_id_after_the_migration(hass: HomeAssistant, stub_core: type[StubCore]) -> None:
    """An older version was used in the meantime and has added a device."""
    entry = make_entry(shutter("A", "cover.a", id="device2"), shutter("B", "cover.b"), lastDevice=5)
    object.__setattr__(entry, "minor_version", 2)
    entry = await setup(hass, entry)
    assert [row["id"] for row in entry.options["events"]] == ["device2", "device6"]
    assert hass.states.get("switch.b_automatic_up") is not None
    await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("content", ["", "{", "[]", '{"A": 1}', "null"])
def test_broken_values_do_not_stop_the_start(content: str) -> None:
    """The core ignores them later."""
    data = {"devices": {"device1": "A"}, "states": {"shutters.currentStates": {"val": content}}}
    result = follow_names(data, {"events": [shutter("B", id="device1")]})
    assert result["states"]["shutters.currentStates"]["val"] in (content, "{}")
