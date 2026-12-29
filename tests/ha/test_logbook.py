"""Entry in the logbook of a cover, read as the frontend does it."""

from __future__ import annotations

from typing import Any

import pytest
from pytest_homeassistant_custom_component.components.recorder.common import async_wait_recording_done
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util

from .conftest import StubCore, make_entry, setup, shutter


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock: Any, enable_custom_integrations: None) -> None:
    """The recorder has to be set up before Home Assistant."""


@pytest.mark.parametrize("enabled", [False, True])
async def test_logbook_of_the_cover(
    hass: HomeAssistant, stub_core: type[StubCore], hass_ws_client: WebSocketGenerator, enabled: bool
) -> None:
    """The logbook of a single cover, which belongs to another integration, shows the reason."""
    assert await async_setup_component(hass, "logbook", {})
    hass.config.language = "de"
    start = dt_util.utcnow()
    hass.states.async_set("cover.kitchen", "open", {"current_position": 100})
    entry = await setup(hass, make_entry(shutter(), logbook=enabled))
    row = entry.runtime_data.config["events"][0]
    entry.runtime_data.on_drive(row, 0, "schedule")
    await hass.async_block_till_done()
    await async_wait_recording_done(hass)

    client = await hass_ws_client(hass)
    await client.send_json_auto_id(
        {"type": "logbook/get_events", "start_time": start.isoformat(), "entity_ids": ["cover.kitchen"]}
    )
    response = await client.receive_json()
    messages = [(item["name"], item.get("message")) for item in response["result"]]
    assert messages == ([("Kitchen", "fährt auf 0 % (Zeitplan)")] if enabled else [])
    await hass.config_entries.async_unload(entry.entry_id)
