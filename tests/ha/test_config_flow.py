"""Tests of the config flow and the options flow."""

from __future__ import annotations

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.shuttercontrol.const import DEFAULT_CONFIG, DOMAIN
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from .conftest import StubCore, make_entry, setup, shutter


async def test_user_flow(hass: HomeAssistant, stub_core: type[StubCore]) -> None:
    """The entry starts with the complete default configuration."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert (result["type"], result["step_id"]) == (FlowResultType.FORM, "user")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"publicHolInstance": "calendar.holidays", "publicHolInvert": False}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "ShutterControl"
    assert result["options"] == {**DEFAULT_CONFIG, "publicHolInstance": "calendar.holidays"}
    await hass.async_block_till_done()

    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.ABORT
    await hass.config_entries.async_unload(hass.config_entries.async_entries(DOMAIN)[0].entry_id)


async def test_user_flow_without_input(hass: HomeAssistant, stub_core: type[StubCore]) -> None:
    """All fields are optional."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["options"] == DEFAULT_CONFIG
    await hass.async_block_till_done()
    await hass.config_entries.async_unload(hass.config_entries.async_entries(DOMAIN)[0].entry_id)


async def test_options_flow(hass: HomeAssistant, stub_core: type[StubCore]) -> None:
    """The options flow changes only its own fields and reloads the entry."""
    entry: MockConfigEntry = await setup(
        hass, make_entry(shutter(), publicHolidays=False, latitude=50.5, longitude=8, W_shutterDownLiving="21:11")
    )
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    suggested = {str(key): (key.description or {}).get("suggested_value") for key in result["data_schema"].schema}
    assert (suggested["latitude"], suggested["publicHolInstance"]) == (50.5, None)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "publicHolInstance": "binary_sensor.workday",
            "publicHolInvert": True,
            "satIsWeek": True,
            "blockManuMode": True,
            "currentShutterState": True,
            "currentShutterStateTime": 45,
            "shutterStateRound": 5,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    options = entry.options
    assert options["events"] == [shutter(id="device1")]
    assert options["W_shutterDownLiving"] == "21:11"
    assert (options["publicHolInstance"], options["publicHolInvert"]) == ("binary_sensor.workday", True)
    assert options["publicHolidays"] is True  # a new source is meant to be used
    assert (options["latitude"], options["longitude"]) == ("", "")
    assert (options["shutterStateRound"], options["currentShutterStateTime"]) == (5, 45)
    assert set(options) == set(DEFAULT_CONFIG)
    assert len(stub_core.instances) == 2
    await hass.config_entries.async_unload(entry.entry_id)


async def test_options_flow_accepts_stored_values(hass: HomeAssistant, stub_core: type[StubCore]) -> None:
    """Values that were saved in the sidebar are not refused because of a limit."""
    entry = await setup(hass, make_entry(currentShutterStateTime=3600, shutterStateRound=60))
    result = await hass.config_entries.options.async_init(entry.entry_id)
    suggested = {str(key): (key.description or {}).get("suggested_value") for key in result["data_schema"].schema}
    numbers = {key: suggested[key] for key in ("currentShutterStateTime", "shutterStateRound")}
    assert numbers == {"currentShutterStateTime": 3600, "shutterStateRound": 60}
    flags = {key: False for key in ("publicHolInvert", "satIsWeek", "blockManuMode", "currentShutterState")}
    result = await hass.config_entries.options.async_configure(result["flow_id"], {**flags, **numbers})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert {key: entry.options[key] for key in numbers} == numbers
    await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("source", ["switch.holiday", "sensor.holiday"])
async def test_options_flow_keeps_the_source(hass: HomeAssistant, stub_core: type[StubCore], source: str) -> None:
    """Every source of the public holidays that was selected in the sidebar is accepted."""
    entry = await setup(hass, make_entry(publicHolInstance=source))
    result = await hass.config_entries.options.async_init(entry.entry_id)
    flags = {key: False for key in ("publicHolInvert", "satIsWeek", "blockManuMode", "currentShutterState")}
    numbers = {"currentShutterStateTime": 60, "shutterStateRound": 1}
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {**flags, **numbers, "publicHolInstance": source}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options["publicHolInstance"] == source
    await hass.config_entries.async_unload(entry.entry_id)
