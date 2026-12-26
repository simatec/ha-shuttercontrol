"""Window contacts: the configuration contains states of Home Assistant, the core gets the values it compares."""

from __future__ import annotations

from typing import Any

from freezegun.api import FrozenDateTimeFactory
import pytest

from custom_components.shuttercontrol.core.js import js_str
from custom_components.shuttercontrol.foreign import contact_value, state_value
from custom_components.shuttercontrol.settings import runtime_config, stored_config, validate_config
from homeassistant.core import HomeAssistant, State

from .conftest import make_entry, setup, shutter
from .test_end_to_end import SimulatedCover, noon, run_for, value  # noqa: F401


@pytest.mark.parametrize(
    ("entity_id", "state"),
    [
        ("binary_sensor.window", "off"),
        ("binary_sensor.window", "on"),
        ("sensor.handle", "closed"),
        ("sensor.handle", "Tilted"),
        ("sensor.handle", "geschlossen"),
        ("sensor.handle", "0"),
        ("sensor.handle", "0.0"),
        ("sensor.handle", "1.50"),
        ("sensor.handle", "False"),
        ("sensor.handle", "TRUE"),
        ("cover.roof", "closed"),
        ("cover.roof", "open"),
    ],
)
def test_state_matches_itself(entity_id: str, state: str) -> None:
    """Whatever Home Assistant reports, the same text in the configuration matches it."""
    assert contact_value(entity_id, state) == js_str(state_value(State(entity_id, state)))


@pytest.mark.parametrize(
    ("entity_id", "configured", "state", "attributes", "matches"),
    [
        # values of version 0.3.0
        ("binary_sensor.window", "false", "off", {}, True),
        ("binary_sensor.window", "false", "on", {}, False),
        ("binary_sensor.window", "true", "on", {}, True),
        ("binary_sensor.window", False, "off", {}, True),
        ("sensor.number", "0", "0", {}, True),
        ("sensor.number", "0", "0.0", {}, True),
        ("sensor.number", "0", "1", {}, False),
        ("cover.roof", "0", "closed", {"current_position": 0}, True),
        # values that never matched
        ("binary_sensor.window", "0", "off", {}, False),
        ("sensor.handle", "none", "closed", {}, False),
        # another case is another state
        ("sensor.handle", "closed", "Closed", {}, False),
        ("cover.roof", "closed", "open", {"current_position": 40}, False),
        ("cover.roof", "closed", "closed", {"current_position": 0}, True),
    ],
)
def test_configured_state(
    entity_id: str, configured: Any, state: str, attributes: dict[str, Any], matches: bool
) -> None:
    """Old and new values are compared as expected."""
    current = js_str(state_value(State(entity_id, state, attributes)))
    assert (contact_value(entity_id, configured) == current) is matches


def test_storage_keeps_the_states() -> None:
    """Only the copy for the core is converted."""
    options = {"events": [shutter(triggerID="binary_sensor.window", triggerState="off", triggerStateTilted="none")]}
    assert stored_config(options)["events"][0]["triggerState"] == "off"
    assert validate_config(options)["events"][0]["triggerState"] == "off"
    row = runtime_config(options)["events"][0]
    assert (row["triggerState"], row["triggerStateTilted"]) == ("false", "none")
    assert options["events"][0]["triggerState"] == "off"

    # an entry of version 0.3.0 is not rewritten, so it still works after going back to that version
    old = {"events": [shutter(triggerID="binary_sensor.window", triggerState="false")]}
    assert validate_config(old)["events"][0]["triggerState"] == "false"
    # text that is no text, and missing values
    row = validate_config({"events": [shutter(triggerState=False, triggerStateTilted=" ")]})["events"][0]
    assert (row["triggerState"], row["triggerStateTilted"]) == ("false", "none")
    row = runtime_config({"events": [{"shutterName": "a"}]})["events"][0]
    assert row["triggerState"] is None


async def test_core_does_not_store_its_values(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """The core saves its rows when the brightness values are missing, the states of the contact stay the same."""
    SimulatedCover(hass)
    first = shutter(triggerID="sensor.handle", triggerState="0.0", triggerStateTilted="on")
    second = shutter("Bath", "cover.bath", triggerID="cover.roof", triggerState="closed")
    del first["lightValueDown"], second["triggerStateTilted"]
    entry = await setup(hass, make_entry(first, second))
    rows = entry.options["events"]
    assert rows[0]["lightValueDown"] == "400"
    assert (rows[0]["triggerState"], rows[0]["triggerStateTilted"]) == ("0.0", "on")
    assert rows[1]["triggerState"] == "closed"
    assert "triggerStateTilted" not in rows[1]
    await hass.config_entries.async_unload(entry.entry_id)


BINARY = ("binary_sensor.window", "off", None, "on")
ENUM = ("sensor.handle", "closed", "tilted", "open")


CONTACTS = pytest.mark.parametrize(
    ("entity_id", "closed", "tilted", "opened", "configured"),
    [
        (*BINARY, ("off", "none")),
        (*BINARY, ("false", "none")),
        (*ENUM, ("closed", "tilted")),
        ("input_select.window", "Zu", "Gekippt", "Offen", ("Zu", "Gekippt")),
        ("sensor.number", "0.0", "1.0", "2.0", ("0.0", "1.0")),
        ("sensor.number", "0", "1", "2", ("0", "1")),
        ("cover.roof", "closed", None, "open", ("closed", "none")),
    ],
)
TIMES = {"livingAutomatic": "livingTime", "W_shutterDownLiving": "12:01"}


@CONTACTS
async def test_opening_and_closing(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    entity_id: str,
    closed: str,
    tilted: str | None,
    opened: str,
    configured: tuple[str, str],
) -> None:
    """The shutter closes with a closed window; tilting, opening and closing the window move it."""
    cover = SimulatedCover(hass)
    hass.states.async_set(entity_id, closed)
    row = shutter(
        typeDown="living",
        triggerID=entity_id,
        triggerState=configured[0],
        triggerStateTilted=configured[1],
        triggerChange="upDown",
        triggerDrive="80",
        triggerDriveTildet="40",
    )
    entry = await setup(hass, make_entry(row, **TIMES))
    await run_for(hass, freezer, 150, 5)
    expected = [0]
    assert cover.commands == expected
    steps = [(opened, 80), (closed, 0)]
    if tilted is not None:
        steps.insert(0, (tilted, 40))
    for state, level in steps:
        hass.states.async_set(entity_id, state)
        await run_for(hass, freezer, 40)
        expected.append(level)
        assert cover.commands == expected, state
    assert value(entry, "shutters.autoState.Kitchen") == "down"
    await hass.config_entries.async_unload(entry.entry_id)


@CONTACTS
async def test_lock_out_protection(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    entity_id: str,
    closed: str,
    tilted: str | None,
    opened: str,
    configured: tuple[str, str],
) -> None:
    """The automatic does not close the shutter of an open window, the drive is made up for afterwards."""
    cover = SimulatedCover(hass)
    hass.states.async_set(entity_id, opened)
    row = shutter(
        typeDown="living", triggerID=entity_id, triggerState=configured[0], triggerStateTilted=configured[1]
    )
    entry = await setup(hass, make_entry(row, **TIMES))
    await run_for(hass, freezer, 150, 5)
    assert cover.commands == []
    hass.states.async_set(entity_id, closed)
    await run_for(hass, freezer, 40)
    assert cover.commands == [0]
    await hass.config_entries.async_unload(entry.entry_id)
