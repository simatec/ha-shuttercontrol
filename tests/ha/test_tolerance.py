"""Position that differs a little from the requested one."""

from __future__ import annotations

from typing import Any

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import async_mock_service

from custom_components.shuttercontrol.hass_host import MOVING_TIMEOUT, REPORT_SETTLE, STOP_SETTLE, HassHost
from homeassistant.core import HomeAssistant

from .conftest import StubCore, make_entry, settle, setup, shutter
from .test_end_to_end import SimulatedCover, noon, run_for, value  # noqa: F401
from .test_host import COVER, cover, pass_time


async def start(hass: HomeAssistant, position: int = 100, **values: Any) -> tuple[Any, HassHost, StubCore]:
    """Set up one shutter with the recording core."""
    async_mock_service(hass, "cover", "set_cover_position")
    cover(hass, "open", position)
    options = {key: values.pop(key) for key in ("shutterStateRound",) if key in values}
    entry = await setup(hass, make_entry(shutter(**values), **options))
    return entry, entry.runtime_data, StubCore.instances[-1]


async def drive(hass: HomeAssistant, freezer: FrozenDateTimeFactory, host: HassHost, target: Any, end: int) -> None:
    """Drive with a command of the core and stop at a position."""
    await host.set_foreign_state(COVER, target)
    await settle(hass)
    cover(hass, "closing" if end < 50 else "opening", 50)
    cover(hass, "open", end)
    await pass_time(hass, freezer, STOP_SETTLE + 1)


@pytest.mark.parametrize(
    ("values", "target", "end", "reached"),
    [
        ({}, 30, 31, True),
        ({}, 30, 28, True),
        ({}, 30, 33, False),
        ({}, 0, 2, True),
        ({}, 100, 98, True),
        ({"tolerance": ""}, 30, 32, True),
        ({"tolerance": "0"}, 30, 31, False),
        ({"tolerance": "5"}, 30, 35, True),
        ({"tolerance": "0", "shutterStateRound": 5}, 33, 35, True),
        ({"tolerance": "0", "shutterStateRound": 5}, 33, 36, True),
        ({"tolerance": "0", "shutterStateRound": 5}, 33, 38, False),
        ({"tolerance": "0", "shutterStateRound": 10}, 30, 26, True),
        ({"shutterStateRound": 5}, 33, 31, True),
        ({"tolerance": "5", "deviceType": "awning"}, 30, 35, False),
    ],
)
async def test_end_of_a_drive(
    hass: HomeAssistant,
    stub_core: type[StubCore],
    freezer: FrozenDateTimeFactory,
    values: dict[str, Any],
    target: int,
    end: int,
    reached: bool,
) -> None:
    """The core sees the requested position or the reported one."""
    entry, host, core = await start(hass, position=70, **values)
    await drive(hass, freezer, host, target, end)
    assert core.changes(COVER) == ([target] if reached else [target, end])
    state = await host.get_foreign_state(COVER)
    assert (state.val, state.ack) == (target if reached else end, True)
    await hass.config_entries.async_unload(entry.entry_id)


async def test_row_without_the_setting(
    hass: HomeAssistant, stub_core: type[StubCore], freezer: FrozenDateTimeFactory
) -> None:
    """A configuration of an older version has the default tolerance."""
    async_mock_service(hass, "cover", "set_cover_position")
    cover(hass, "open", 100)
    row = shutter()
    del row["tolerance"]
    entry = await setup(hass, make_entry(row))
    await drive(hass, freezer, entry.runtime_data, 30, 32)
    assert StubCore.instances[0].changes(COVER) == [30]
    await hass.config_entries.async_unload(entry.entry_id)


async def test_until_it_moves_again(
    hass: HomeAssistant, stub_core: type[StubCore], freezer: FrozenDateTimeFactory
) -> None:
    """Small changes after the drive do not matter, also over a reload. A real one ends it."""
    entry, host, core = await start(hass)
    await drive(hass, freezer, host, 30, 31)
    for position in (30, 33, 29, 31):
        cover(hass, "open", position)
        await settle(hass)
        assert (await host.get_foreign_state(COVER)).val == 30
    cover(hass, "open", 32)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await settle(hass)
    host, core = entry.runtime_data, StubCore.instances[-1]
    assert core.changes(COVER) == []
    assert (await host.get_foreign_state(COVER)).val == 30

    cover(hass, "open", 34)
    await settle(hass)
    assert core.changes(COVER) == [34]
    # somebody moved it back: this is no own command
    cover(hass, "open", 31)
    await settle(hass)
    assert core.changes(COVER) == [34, 31]
    await hass.config_entries.async_unload(entry.entry_id)


async def test_never_for_a_manual_drive(
    hass: HomeAssistant, stub_core: type[StubCore], freezer: FrozenDateTimeFactory
) -> None:
    """Without a command every position counts."""
    entry, host, core = await start(hass)
    for position in (99, 98, 31):
        cover(hass, "open", position)
        await settle(hass)
    assert core.changes(COVER) == [99, 98, 31]
    await hass.config_entries.async_unload(entry.entry_id)


async def test_interrupted_drives(
    hass: HomeAssistant, stub_core: type[StubCore], freezer: FrozenDateTimeFactory
) -> None:
    """Stopped on the way is a manual drive; a new command starts from the reported position."""
    entry, host, core = await start(hass)
    await drive(hass, freezer, host, 0, 40)
    assert core.changes(COVER) == [0, 40]
    await drive(hass, freezer, host, 30, 31)
    assert core.changes(COVER) == [0, 40, 30]

    # the motor starts late: the old position is not the result, although it differs from the requested one
    await host.set_foreign_state(COVER, 100)
    cover(hass, "open", 31, force_update=True)
    await pass_time(hass, freezer, REPORT_SETTLE + 5)
    assert core.changes(COVER) == [0, 40, 30, 100]
    cover(hass, "opening", 50)
    cover(hass, "open", 99)
    await pass_time(hass, freezer, STOP_SETTLE + 1)
    assert core.changes(COVER) == [0, 40, 30, 100]

    # a second command while the first one is driving
    await host.set_foreign_state(COVER, 50)
    cover(hass, "closing", 80)
    await host.set_foreign_state(COVER, 0)
    cover(hass, "closing", 40)
    cover(hass, "open", 2)
    await pass_time(hass, freezer, STOP_SETTLE + 1)
    assert core.changes(COVER) == [0, 40, 30, 100, 50, 0]
    await hass.config_entries.async_unload(entry.entry_id)


async def test_motor_ignores_a_small_drive(
    hass: HomeAssistant, stub_core: type[StubCore], freezer: FrozenDateTimeFactory
) -> None:
    """From 31 to 30: some motors do not move at all."""
    entry, host, core = await start(hass, position=31)
    await host.set_foreign_state(COVER, 30)
    cover(hass, "open", 31, force_update=True)
    await pass_time(hass, freezer, MOVING_TIMEOUT + 1)
    state = await host.get_foreign_state(COVER)
    assert (state.val, state.ack) == (30, True)
    assert core.changes(COVER) == [30]
    await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("seconds", [20, MOVING_TIMEOUT + 60])
async def test_restart_during_the_drive(
    hass: HomeAssistant, stub_core: type[StubCore], freezer: FrozenDateTimeFactory, seconds: int
) -> None:
    """The drive ends while the integration is not running."""
    entry, host, core = await start(hass)
    await host.set_foreign_state(COVER, 30)
    await settle(hass)
    await hass.config_entries.async_unload(entry.entry_id)
    cover(hass, "open", 31)
    freezer.tick(seconds)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await pass_time(hass, freezer, REPORT_SETTLE + 1)
    cover(hass, "open", 31, force_update=True)
    await pass_time(hass, freezer, REPORT_SETTLE + 1)
    assert StubCore.instances[-1].changes(COVER) == []
    assert (await entry.runtime_data.get_foreign_state(COVER)).val == 30
    await hass.config_entries.async_unload(entry.entry_id)


async def test_cover_without_positions(
    hass: HomeAssistant, stub_core: type[StubCore], freezer: FrozenDateTimeFactory
) -> None:
    """It reports 100 for 70, this has nothing to do with the tolerance."""
    async_mock_service(hass, "cover", "open_cover")
    async_mock_service(hass, "cover", "close_cover")
    cover(hass, "closed", features=3)
    entry = await setup(hass, make_entry(shutter()))
    host, core = entry.runtime_data, StubCore.instances[0]
    await host.set_foreign_state(COVER, 70)
    cover(hass, "open", features=3)
    await pass_time(hass, freezer, STOP_SETTLE + 1)
    cover(hass, "open", features=3, force_update=True)
    await settle(hass)
    assert core.changes(COVER) == [70]
    cover(hass, "closed", features=3)
    await settle(hass)
    assert core.changes(COVER) == [70, 0]
    await hass.config_entries.async_unload(entry.entry_id)


class InexactCover(SimulatedCover):
    """A cover that stops next to the requested position."""

    offset = 1

    def move(self, target: int) -> None:
        """Drive a little too far."""
        super().move(min(100, target + self.offset))


@pytest.mark.parametrize(("tolerance", "action"), [("2", "down"), ("0", "Manu_Mode")])
async def test_with_the_real_core(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, tolerance: str, action: str
) -> None:
    """The automatic stays active; a drive by hand still ends it."""
    inexact = InexactCover(hass)
    entry = await setup(hass, make_entry(shutter(typeDown="living", heightDown="20", tolerance=tolerance)))
    await run_for(hass, freezer, 12)
    entry.runtime_data.async_user_command("control.closeLiving", True)
    await run_for(hass, freezer, 60)
    assert inexact.commands == [20]
    assert value(entry, "shutters.autoState.Kitchen") == action
    inexact.position = 60
    inexact.report("open")
    await run_for(hass, freezer, 40)
    assert value(entry, "shutters.autoState.Kitchen") == "Manu_Mode"
    assert value(entry, "shutters.autoLevel.Kitchen") == 60
    await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("offset", [0, 1, 2])
async def test_target_that_is_no_multiple_of_the_rounding(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, offset: int
) -> None:
    """33 with rounding to 5 is reached, not a manual drive."""
    inexact = InexactCover(hass)
    inexact.offset = offset
    entry = await setup(hass, make_entry(shutter(typeDown="living", heightDown="33"), shutterStateRound=5))
    await run_for(hass, freezer, 12)
    entry.runtime_data.async_user_command("control.closeLiving", True)
    await run_for(hass, freezer, 60)
    assert inexact.commands == [33]
    assert value(entry, "shutters.autoState.Kitchen") == "down"
    await hass.config_entries.async_unload(entry.entry_id)
