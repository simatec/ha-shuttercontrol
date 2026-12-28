"""Fixtures for the tests of the Home Assistant layer."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, Generator
from typing import Any
from unittest.mock import patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, mock_component

from custom_components.shuttercontrol.const import DEFAULT_CONFIG, DEFAULT_SHUTTER, DOMAIN
from custom_components.shuttercontrol.core.types import State
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Load the integration from this repository."""


@pytest.fixture(autouse=True)
async def base_components(hass: HomeAssistant) -> AsyncGenerator[None]:
    """Provide the dependencies. The files of the real frontend are not needed."""
    mock_component(hass, "frontend")
    mock_component(hass, "panel_custom")
    # sockets are not allowed in the tests: a server that is started in the background would only log an error
    with patch("homeassistant.components.http.HomeAssistantHTTP.start"):
        assert await async_setup_component(hass, "http", {})
        assert await async_setup_component(hass, "homeassistant", {})
        yield


def shutter(name: str = "Kitchen", entity: str = "cover.kitchen", **values: Any) -> dict[str, Any]:
    """Return a shutter row that does nothing on its own."""
    return {
        **DEFAULT_SHUTTER,
        "shutterName": name,
        "name": entity,
        "typeUp": "off",
        "typeDown": "off",
        "type": "off",
        "lightValueDown": "400",
        "lightValueUp": "500",
        **values,
    }


def make_entry(*rows: dict[str, Any], **config: Any) -> MockConfigEntry:
    """Return a config entry with these shutters and settings."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="ShutterControl",
        unique_id=DOMAIN,
        entry_id="test_entry",
        options={**DEFAULT_CONFIG, "events": list(rows), **config},
    )


class StubCore:
    """Core that only records what the host delivers."""

    instances: list[StubCore] = []

    def __init__(self, host: Any) -> None:
        """Remember the host."""
        self.host = host
        self.events: list[tuple[str, State]] = []
        self.unloaded = False
        self.person_drives: list[str] = []
        self.shutter_settings = host.config["events"]
        StubCore.instances.append(self)

    async def on_ready(self) -> None:
        """Subscribe the same ids as the core."""
        self.host.subscribe_states("control.*")
        self.host.subscribe_states("shutters.autoUp.*")
        config = self.host.config
        for key in ("HolidayDP", "alarmWind1"):
            self.host.subscribe_foreign_states(config[key])
        self.host.subscribe_foreign_states(f"{config['publicHolInstance']}.heute.*")
        self.host.subscribe_foreign_states(f"{config['publicHolInstance']}.morgen.*")
        self.host.subscribe_foreign_states(f"{config['schoolfreeInstance']}.info.*")
        for row in config["events"]:
            for key in ("name", "triggerID"):
                self.host.subscribe_foreign_states(row[key])
            row["currentAction"] = "none"  # runtime field

    async def on_state_change(self, state_id: str, state: State | None) -> None:
        """Record the event."""
        self.events.append((state_id, state))

    def on_person_drive(self, entity_id: str, level: float | None = None) -> None:
        """Record the device a person moves and the target."""
        self.person_drives.append((entity_id, level))

    async def on_unload(self) -> None:
        """Write a last state as the core does."""
        self.unloaded = True
        await self.host.set_state("shutters.currentStates", "{}", True)

    def values(self, state_id: str) -> list[Any]:
        """Values of the events of one id."""
        return [state.val for event_id, state in self.events if event_id == state_id]

    def changes(self, state_id: str) -> list[Any]:
        """Values of the events that are a change for the core (ts == lc)."""
        return [state.val for event_id, state in self.events if event_id == state_id and state.ts == state.lc]


@pytest.fixture
def stub_core() -> Generator[type[StubCore]]:
    """Replace the core by a recorder."""
    StubCore.instances = []
    with patch("custom_components.shuttercontrol.Shuttercontrol", StubCore):
        yield StubCore


async def setup(hass: HomeAssistant, entry: MockConfigEntry) -> MockConfigEntry:
    """Set up the integration."""
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


@pytest.fixture
async def loaded(hass: HomeAssistant, stub_core: type[StubCore]) -> AsyncGenerator[MockConfigEntry]:
    """Entry with one shutter and the recording core."""
    hass.states.async_set("cover.kitchen", "open", {"current_position": 100, "supported_features": 15})
    entry = await setup(hass, make_entry(shutter()))
    yield entry
    if entry.state is ConfigEntryState.LOADED and hass.config_entries.async_get_entry(entry.entry_id):
        await hass.config_entries.async_unload(entry.entry_id)


async def settle(hass: HomeAssistant, wait_background_tasks: bool = False) -> None:
    """Wait for all tasks, also for those that are only created by a callback of the last loop round (HA 2025.9)."""
    for _ in range(2):
        await hass.async_block_till_done(wait_background_tasks=wait_background_tasks)
        await asyncio.sleep(0)
