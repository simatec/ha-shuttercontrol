"""A window with two contacts, one for "open" and one for "tilted"."""

from __future__ import annotations

from typing import Any

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.shuttercontrol.contacts import is_contact
from custom_components.shuttercontrol.hass_host import HassHost
from custom_components.shuttercontrol.settings import restore_contact_states, runtime_config
from homeassistant.core import HomeAssistant

from .conftest import StubCore, make_entry, settle, setup, shutter
from .test_end_to_end import SimulatedCover, noon, run_for, value  # noqa: F401

OPEN = "binary_sensor.open"
TILTED = "binary_sensor.tilted"


def window(**values: Any) -> dict[str, Any]:
    """Row with both contacts."""
    return shutter(**{"triggerID": OPEN, "triggerState": "off", "triggerIDTilted": TILTED, **values})


def report(hass: HomeAssistant, opened: str | None, tilted: str | None) -> None:
    """Report the states of both contacts, one after the other."""
    for entity_id, state in ((OPEN, opened), (TILTED, tilted)):
        if state is not None:
            hass.states.async_set(entity_id, state)


def contact(entry: MockConfigEntry) -> tuple[HassHost, StubCore, str]:
    """Host, core and id of the combined contact."""
    host = entry.runtime_data
    contact_id = host.config["events"][0]["triggerID"]
    assert is_contact(contact_id)
    return host, StubCore.instances[-1], contact_id


async def read(host: HassHost, contact_id: str) -> Any:
    """Value the core reads."""
    state = await host.get_foreign_state(contact_id)
    return None if state is None else state.val


def test_configuration_for_the_core() -> None:
    """The core gets one contact, the stored values are put back."""
    stored = [window(triggerStateTilted="none"), shutter(triggerID=OPEN, triggerState="off")]
    rows = runtime_config({"events": stored})["events"]
    assert (rows[0]["triggerState"], rows[0]["triggerStateTilted"]) == ("closed", "tilted")
    assert is_contact(rows[0]["triggerID"])
    assert (rows[1]["triggerID"], rows[1]["triggerState"]) == (OPEN, "false")  # nothing changes without it
    assert restore_contact_states([dict(row) for row in rows], stored) == [{**row} for row in stored]
    same = runtime_config({"events": stored})["events"]
    assert same[0]["triggerID"] == rows[0]["triggerID"]


@pytest.mark.parametrize(
    ("opened", "tilted", "expected"),
    [
        ("off", "off", "closed"),
        ("off", "on", "tilted"),
        ("on", "off", "open"),
        ("on", "on", "open"),
        ("off", None, "closed"),
        ("on", None, "open"),
        # not known whether it is closed: as with a single contact without a value
        (None, "on", None),
        (None, None, None),
    ],
)
async def test_values(
    hass: HomeAssistant, stub_core: type[StubCore], opened: str | None, tilted: str | None, expected: str | None
) -> None:
    """Open wins, then tilted."""
    report(hass, opened, tilted)
    entry = await setup(hass, make_entry(window()))
    host, core, contact_id = contact(entry)
    assert await read(host, contact_id) == expected
    assert core.events == []
    assert host.is_available(contact_id) is (opened is not None and tilted is not None)
    await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize(
    ("entity_id", "configured", "states"),
    [
        (TILTED, "on", {"on": "tilted", "off": "closed"}),
        (TILTED, "off", {"off": "tilted", "on": "closed"}),
        ("sensor.handle", "tilted", {"tilted": "tilted", "closed": "closed", "open": "closed"}),
        ("sensor.handle", "1.0", {"1": "tilted", "0": "closed"}),
    ],
)
async def test_only_the_second_contact(
    hass: HomeAssistant, stub_core: type[StubCore], entity_id: str, configured: str, states: dict[str, str]
) -> None:
    """The first contact may be missing."""
    row = window(triggerID="", triggerState="none", triggerIDTilted=entity_id, triggerTiltedState=configured)
    entry = await setup(hass, make_entry(row))
    host, core, contact_id = contact(entry)
    assert await read(host, contact_id) is None
    for state, expected in states.items():
        hass.states.async_set(entity_id, state)
        await settle(hass)
        host._contacts.stop()  # without waiting
        host.foreign.pop(contact_id, None)
        assert await read(host, contact_id) == expected
    await hass.config_entries.async_unload(entry.entry_id)


async def test_changes_within_a_second(
    hass: HomeAssistant, stub_core: type[StubCore], freezer: FrozenDateTimeFactory
) -> None:
    """From open to tilted the window is not closed in between, opening counts at once."""
    report(hass, "on", "off")
    entry = await setup(hass, make_entry(window()))
    host, core, contact_id = contact(entry)

    report(hass, "off", None)
    await settle(hass)
    assert await read(host, contact_id) == "open"
    assert core.changes(contact_id) == []
    report(hass, None, "on")
    await settle(hass)
    await run_for(hass, freezer, 2)
    assert core.changes(contact_id) == ["tilted"]

    # closed for longer than a second
    report(hass, None, "off")
    await settle(hass)
    await run_for(hass, freezer, 2)
    report(hass, None, "on")
    await settle(hass)
    await run_for(hass, freezer, 2)
    assert core.changes(contact_id) == ["tilted", "closed", "tilted"]

    # the lock-out protection does not wait, the event does
    report(hass, "on", "off")
    await settle(hass)
    assert await read(host, contact_id) == "open"
    assert core.changes(contact_id) == ["tilted", "closed", "tilted"]
    await run_for(hass, freezer, 2)
    assert core.changes(contact_id) == ["tilted", "closed", "tilted", "open"]
    await hass.config_entries.async_unload(entry.entry_id)


async def test_short_opening(
    hass: HomeAssistant, stub_core: type[StubCore], freezer: FrozenDateTimeFactory
) -> None:
    """Opened and closed within the second: only a core that has seen it gets an event."""
    report(hass, "off", "off")
    entry = await setup(hass, make_entry(window()))
    host, core, contact_id = contact(entry)
    for seen in (False, True):
        report(hass, "on", None)
        await settle(hass)
        if seen:
            assert await read(host, contact_id) == "open"
        report(hass, "off", None)
        await settle(hass)
        await run_for(hass, freezer, 2)
        assert core.changes(contact_id) == (["closed"] if seen else [])
    await hass.config_entries.async_unload(entry.entry_id)


async def test_unavailable_contacts(
    hass: HomeAssistant, stub_core: type[StubCore], freezer: FrozenDateTimeFactory
) -> None:
    """The last known value counts, also over a reload."""
    report(hass, "off", "on")
    entry = await setup(hass, make_entry(window()))
    host, core, contact_id = contact(entry)
    report(hass, "unavailable", "unknown")
    await settle(hass)
    await run_for(hass, freezer, 2)
    assert await read(host, contact_id) == "tilted"
    assert not host.is_available(contact_id)
    report(hass, "on", None)
    await settle(hass)
    await run_for(hass, freezer, 2)
    report(hass, "unavailable", None)
    await settle(hass)
    await run_for(hass, freezer, 2)
    assert core.changes(contact_id) == ["open"]

    assert await hass.config_entries.async_reload(entry.entry_id)
    await settle(hass)
    host, core, contact_id = contact(entry)
    assert await read(host, contact_id) == "open"
    assert core.events == []

    # changed while the integration was not running
    await hass.config_entries.async_unload(entry.entry_id)
    report(hass, "off", "off")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await settle(hass)
    host, core, contact_id = contact(entry)
    assert core.changes(contact_id) == ["closed"]

    # other contacts: the state of the former ones is forgotten
    hass.config_entries.async_update_entry(entry, options={**entry.options, "events": [window(triggerState="on")]})
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert contact_id not in entry.runtime_data.foreign
    await hass.config_entries.async_unload(entry.entry_id)


async def test_unload_while_the_contacts_settle(
    hass: HomeAssistant, stub_core: type[StubCore], freezer: FrozenDateTimeFactory
) -> None:
    """The change is reported after the next start."""
    report(hass, "off", "off")
    entry = await setup(hass, make_entry(window()))
    report(hass, "on", None)
    await settle(hass)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await settle(hass)
    host, core, contact_id = contact(entry)
    assert core.changes(contact_id) == ["open"]
    assert StubCore.instances[0].changes(contact_id) == []
    await hass.config_entries.async_unload(entry.entry_id)


async def test_shared_contacts(
    hass: HomeAssistant, stub_core: type[StubCore], freezer: FrozenDateTimeFactory
) -> None:
    """Two shutters at one window get one event, a shutter with only the first contact its own."""
    report(hass, "off", "off")
    rows = [window(), window(shutterName="Bath", name="cover.bath"), window(triggerIDTilted="", shutterName="Hall")]
    entry = await setup(hass, make_entry(*rows))
    host, core, contact_id = contact(entry)
    report(hass, "on", None)
    await settle(hass)
    await run_for(hass, freezer, 2)
    assert core.changes(contact_id) == ["open"]
    assert core.changes(OPEN) == [True]
    await hass.config_entries.async_unload(entry.entry_id)


async def test_with_the_real_core(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """Tilting, opening and closing move the shutter, and nothing else is stored."""
    cover = SimulatedCover(hass)
    report(hass, "off", "off")
    row = window(typeDown="living", triggerChange="upDown", triggerDrive="80", triggerDriveTildet="40")
    del row["lightValueDown"]  # the core stores its rows
    entry = await setup(hass, make_entry(row, livingAutomatic="livingTime", W_shutterDownLiving="12:01"))
    stored = entry.options["events"][0]
    assert stored["lightValueDown"] == "400"
    assert (stored["triggerID"], stored["triggerState"], stored["triggerStateTilted"]) == (OPEN, "off", "none")

    await run_for(hass, freezer, 150, 5)
    expected = [0]
    for opened, tilted, level in (("off", "on", 40), ("on", "off", 80), ("off", "on", 40), ("off", "off", 0)):
        report(hass, opened, tilted)
        await settle(hass)
        await run_for(hass, freezer, 40)
        expected.append(level)
        assert cover.commands == expected, (opened, tilted)
    assert value(entry, "shutters.autoState.Kitchen") == "down"
    await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize(("opened", "tilted", "drives"), [("on", "off", []), ("off", "on", [0]), ("on", "on", [])])
async def test_lock_out(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, opened: str, tilted: str, drives: list[int]
) -> None:
    """An open window blocks the closing, a tilted one does not; it is made up for."""
    cover = SimulatedCover(hass)
    report(hass, opened, tilted)
    row = window(typeDown="living")
    entry = await setup(hass, make_entry(row, livingAutomatic="livingTime", W_shutterDownLiving="12:01"))
    await run_for(hass, freezer, 150, 5)
    assert cover.commands == drives
    report(hass, "off", "off")
    await settle(hass)
    await run_for(hass, freezer, 40)
    assert cover.commands == [0]
    await hass.config_entries.async_unload(entry.entry_id)
