"""Tests of setup, reload, removal, devices and entities."""

from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.shuttercontrol.const import CONTROL_BUTTONS, CONTROL_SWITCHES, DOMAIN, INFO_TIMES
from custom_components.shuttercontrol.entity import unique_id
from custom_components.shuttercontrol.hass_host import HassHost, storage_key
from custom_components.shuttercontrol.panel import sidebar_title
from custom_components.shuttercontrol.settings import device_ids
from homeassistant.components import frontend
from homeassistant.config_entries import ConfigEntryDisabler, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er

from .conftest import StubCore, make_entry, setup, shutter

COMPONENT = Path(__file__).parents[2] / "custom_components" / DOMAIN


def entity_id(hass: HomeAssistant, platform: str, state_id: str) -> str | None:
    """Entity id of a state."""
    ids = device_ids(hass.config_entries.async_entries(DOMAIN)[0].options)
    if (entity_unique_id := unique_id(state_id, ids)) is None:
        return None
    return er.async_get(hass).async_get_entity_id(platform, DOMAIN, entity_unique_id)


def find_device(hass: HomeAssistant, identifier: str) -> dr.DeviceEntry | None:
    """Device of an identifier."""
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), "test_entry")
    return next((device for device in devices if (DOMAIN, identifier) in device.identifiers), None)


def state(hass: HomeAssistant, platform: str, state_id: str) -> str:
    """State of the entity of a state id."""
    return hass.states.get(entity_id(hass, platform, state_id)).state


async def test_setup_unload_reload(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """The panel stays in the sidebar while the entry is reloaded."""
    panel = hass.data[frontend.DATA_PANELS]["shuttercontrol"]
    version = json.loads((COMPONENT / "manifest.json").read_text())["version"]
    assert (panel.sidebar_title, panel.sidebar_icon, panel.require_admin) == (
        "Shutter control",
        "mdi:window-shutter",
        True,
    )
    assert panel.config["_panel_custom"]["name"] == "shuttercontrol-panel"
    assert panel.config["_panel_custom"]["module_url"] == (
        f"/shuttercontrol_static/{version}/shuttercontrol-panel.js"
    )
    first = loaded.runtime_data
    assert await hass.config_entries.async_reload(loaded.entry_id)
    await hass.async_block_till_done()
    assert loaded.runtime_data is not first
    assert not first.running
    assert loaded.runtime_data.running
    assert hass.data[frontend.DATA_PANELS]["shuttercontrol"] is panel
    assert len(StubCore.instances) == 2

    await hass.config_entries.async_set_disabled_by(loaded.entry_id, ConfigEntryDisabler.USER)
    assert loaded.state is ConfigEntryState.NOT_LOADED
    assert "shuttercontrol" not in hass.data[frontend.DATA_PANELS]


async def test_sidebar_title(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """The title follows the language of the system and has the same text as in the panel."""
    titles = {"de": "Rollladensteuerung", "pt-BR": "Controlo de persianas", "sv": "Shutter control"}
    for language, title in titles.items():
        await hass.config.async_update(language=language)
        await hass.async_block_till_done()
        assert hass.data[frontend.DATA_PANELS]["shuttercontrol"].sidebar_title == title
    for file in (COMPONENT / "frontend" / "i18n").glob("*.json"):
        assert json.loads(file.read_text())["Shutter control"] == sidebar_title(file.stem), file.name

    await hass.config_entries.async_set_disabled_by(loaded.entry_id, ConfigEntryDisabler.USER)
    await hass.config.async_update(language="de")
    await hass.async_block_till_done()
    assert "shuttercontrol" not in hass.data[frontend.DATA_PANELS]


async def test_remove(hass: HomeAssistant, loaded: MockConfigEntry, hass_storage: dict[str, Any]) -> None:
    """Nothing is left after the entry was deleted."""
    await hass.config_entries.async_remove(loaded.entry_id)
    await hass.async_block_till_done()
    assert storage_key(loaded.entry_id) not in hass_storage
    assert "shuttercontrol" not in hass.data[frontend.DATA_PANELS]
    assert er.async_entries_for_config_entry(er.async_get(hass), loaded.entry_id) == []


async def test_entities(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """All states have an entity, the ones of a shutter belong to its device."""
    registry = er.async_get(hass)
    ids = {entry.unique_id for entry in er.async_entries_for_config_entry(registry, loaded.entry_id)}
    expected = {f"control.{name}" for name in CONTROL_BUTTONS + CONTROL_SWITCHES}
    expected |= {f"info.{name}" for name in (*INFO_TIMES, "Elevation", "Azimut", "Xmas")}
    channels = ("autoUp", "autoDown", "autoSun", "pause", "autoState", "autoLevel")
    expected |= {f"device1_{name}" for name in channels}
    assert ids == {f"{DOMAIN}_{name}" for name in expected}

    main, device = find_device(hass, DOMAIN), find_device(hass, "device1")
    assert (main.name, device.name, device.via_device_id) == ("ShutterControl", "Kitchen", main.id)
    assert registry.async_get("switch.kitchen_automatic_up").device_id == device.id
    assert registry.async_get("switch.shuttercontrol_holiday").device_id == main.id


async def test_switches_and_buttons(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """They write commands and follow the states."""
    host: HassHost = loaded.runtime_data
    core = StubCore.instances[0]
    for state_id in ("control.Xmas", "control.autoLiving", "shutters.autoUp.Kitchen"):
        for service, value in (("turn_on", True), ("turn_off", False)):
            await hass.services.async_call(
                "switch", service, {"entity_id": entity_id(hass, "switch", state_id)}, blocking=True
            )
            await hass.async_block_till_done()
            own = await host.get_state(state_id)
            assert (own.val, own.ack) == (value, False)
            assert own.from_ != "system.adapter.shuttercontrol.0"
            assert state(hass, "switch", state_id) == ("on" if value else "off")
        assert core.values(f"shuttercontrol.0.{state_id}") == [True, False]

    await host.set_state("control.Holiday", 1, True)
    assert state(hass, "switch", "control.Holiday") == "on"

    # every press is a command, also when the state is still true
    for _ in range(2):
        await hass.services.async_call(
            "button", "press", {"entity_id": entity_id(hass, "button", "control.closeAll")}, blocking=True
        )
        await hass.async_block_till_done()
    assert core.values("shuttercontrol.0.control.closeAll") == [True, True]


async def test_sensors(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """Values and missing values."""
    host: HassHost = loaded.runtime_data
    assert state(hass, "sensor", "info.Sunrise") == "unknown"
    assert state(hass, "sensor", "shutters.autoState.Kitchen") == "unknown"
    await host.set_state("info.Sunrise", "06:12", True)
    await host.set_state("info.upTimeLiving", None, True)
    await host.set_state("info.Azimut", 181.3, True)
    await host.set_state("info.Xmas", True, True)
    await host.set_state("shutters.autoState.Kitchen", "Manu_Mode", True)
    await host.set_state("shutters.autoLevel.Kitchen", 40, True)
    assert state(hass, "sensor", "info.Sunrise") == "06:12"
    assert state(hass, "sensor", "info.upTimeLiving") == "unknown"
    assert state(hass, "sensor", "info.Azimut") == "181.3"
    assert state(hass, "binary_sensor", "info.Xmas") == "on"
    assert state(hass, "sensor", "shutters.autoState.Kitchen") == "Manu_Mode"
    assert state(hass, "sensor", "shutters.autoLevel.Kitchen") == "40"
    await host.set_state("shutters.autoLevel.Kitchen", float("nan"), True)
    assert state(hass, "sensor", "shutters.autoLevel.Kitchen") == "unknown"


async def test_deleted_shutter(
    hass: HomeAssistant, stub_core: type[StubCore], caplog: pytest.LogCaptureFixture
) -> None:
    """Device and entities of a deleted shutter disappear."""
    entry = await setup(hass, make_entry(shutter(), shutter("Bath room", "cover.bath")))
    assert entity_id(hass, "switch", "shutters.autoUp.Bath_room")
    hass.config_entries.async_update_entry(entry, options={**entry.options, "events": [shutter()]})
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("switch.bath_room_automatic_up") is None
    assert find_device(hass, "device2") is None
    assert "Detected that custom integration" not in caplog.text  # deprecated calls
    assert entity_id(hass, "switch", "shutters.autoUp.Kitchen")

    # a state deleted by the core
    entry.runtime_data.del_object("shutters.autoUp.Kitchen")
    await hass.async_block_till_done()
    assert entity_id(hass, "switch", "shutters.autoUp.Kitchen") is None
    await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("path", sorted((COMPONENT / "translations").glob("*.json")), ids=lambda path: path.stem)
def test_translations(path: Path) -> None:
    """Every language has all texts of the flows and entities."""

    def keys(node: Any, prefix: str = "") -> set[str]:
        if isinstance(node, dict):
            return {key for name, value in node.items() for key in keys(value, f"{prefix}.{name}")}
        assert node.strip(), prefix
        # with the placeholders, they have to be the same in every language
        return {f"{prefix} {sorted(re.findall(r'{.*?}', node))}"}

    assert keys(json.loads(path.read_text())) == keys(json.loads((COMPONENT / "strings.json").read_text()))


def test_english_is_the_source() -> None:
    """The strings and the English translation are the same."""
    assert (COMPONENT / "strings.json").read_text() == (COMPONENT / "translations" / "en.json").read_text()
