"""Tests of the host: states, entities, drives, times and persistence."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.shuttercontrol.core.types import State
from custom_components.shuttercontrol.foreign import state_value
from custom_components.shuttercontrol.hass_host import (
    MOVING_TIMEOUT,
    REPORT_SETTLE,
    STOP_SETTLE,
    HassHost,
    storage_key,
)
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED, EVENT_HOMEASSISTANT_STOP
from homeassistant.core import CoreState, HomeAssistant, State as HassState
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from .conftest import StubCore, make_entry, setup, shutter

COVER = "cover.kitchen"


def cover(hass: HomeAssistant, state: str, position: int | None = None, features: int = 15, **kwargs: Any) -> None:
    """Report a state of the cover."""
    attributes: dict[str, Any] = {"supported_features": features}
    if position is not None:
        attributes["current_position"] = position
    hass.states.async_set(COVER, state, attributes, **kwargs)


async def pass_time(hass: HomeAssistant, freezer: FrozenDateTimeFactory, seconds: float) -> None:
    """Let the time pass."""
    freezer.tick(seconds)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


@pytest.mark.parametrize(
    ("entity_id", "state", "attributes", "expected"),
    [
        ("binary_sensor.a", "on", {}, True),
        ("input_boolean.a", "off", {}, False),
        ("calendar.a", "on", {}, True),
        ("sensor.a", "21.5", {}, 21.5),
        ("sensor.a", "21.0", {}, 21),
        ("sensor.a", "-3", {}, -3),
        ("sensor.a", "tilted", {}, "tilted"),
        ("sensor.a", "true", {}, True),
        ("sensor.a", "nan", {}, "nan"),
        ("sensor.a", "1_0", {}, "1_0"),
        ("sensor.a", "", {}, ""),
        ("sensor.a", "unavailable", {}, None),
        ("sensor.a", "unknown", {}, None),
        ("cover.a", "open", {"current_position": 40}, 40),
        ("cover.a", "closed", {"current_position": 0}, 0),
        ("cover.a", "open", {}, 100),
        ("cover.a", "closed", {}, 0),
        ("cover.a", "unavailable", {}, None),
        ("input_number.a", "50.0", {}, 50),
    ],
)
def test_value_conversion(entity_id: str, state: str, attributes: dict[str, Any], expected: Any) -> None:
    """States of Home Assistant are converted into the types of ioBroker."""
    value = state_value(HassState(entity_id, state, attributes))
    assert value == expected
    assert type(value) is type(expected)


# ---- own states --------------------------------------------------------------------------------------


async def test_own_states(hass: HomeAssistant, loaded: MockConfigEntry, freezer: FrozenDateTimeFactory) -> None:
    """ts changes with every write, lc only with the value. Events come later and with the full id."""
    host: HassHost = loaded.runtime_data
    core = StubCore.instances[0]
    assert (await host.get_state("control.autoAll")).val is False
    assert await host.get_state("control.nothing") is None

    await host.set_state("control.Holiday", True)
    first = await host.get_state("control.Holiday")
    assert (first.val, first.ack, first.from_) == (True, False, "system.adapter.shuttercontrol.0")
    assert first.ts == first.lc == host.now_ms()
    assert core.events == []  # not re-entrant
    await hass.async_block_till_done()
    assert core.events == [("shuttercontrol.0.control.Holiday", first)]

    freezer.tick(5)
    await host.set_foreign_state("shuttercontrol.0.control.Holiday", True, True)
    second = await host.get_foreign_state("shuttercontrol.0.control.Holiday")
    assert (second.ack, second.ts - first.ts, second.lc) == (True, 5000, first.lc)
    await hass.async_block_till_done()
    assert len(core.events) == 2

    # not subscribed
    await host.set_state("info.Sunrise", "06:00", True)
    await hass.async_block_till_done()
    assert len(core.events) == 2


async def test_events_in_order(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """Every event has a task of its own, started in the order of the writes."""
    host: HassHost = loaded.runtime_data
    core = StubCore.instances[0]
    seen: list[Any] = []

    async def slow(state_id: str, state: State | None) -> None:
        seen.append(state.val)
        if state.val == "a":
            await host.set_state("control.x", "c")
        await host.delay(1000)

    core.on_state_change = slow
    await host.set_state("control.x", "a")
    await host.set_state("control.x", "b")
    for _ in range(3):  # one round of the event loop per write
        await hass.async_block_till_done()
    assert seen == ["a", "b", "c"]


async def test_objects(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """Objects are created once, listed by pattern and deleted with their state."""
    host: HassHost = loaded.runtime_data
    await host.create_state_object("shutters.autoUp.A", {"name": "A"})
    await host.create_state_object("shutters.autoUp.A", {"name": "B"})
    await host.create_state_object("shutters.autoDown.A", {"name": "A"})
    assert host.objects["shutters.autoUp.A"] == {"name": "A"}
    assert await host.get_state_objects("shutters.autoUp.*") == ["shutters.autoUp.A"]
    await host.set_state("shutters.autoUp.A", True, True)
    host.del_object("shutters.autoUp.A")
    assert await host.get_state_objects("shutters.autoUp.*") == []
    assert await host.get_state("shutters.autoUp.A") is None
    host.del_object("shuttercontrol.0.shutters.autoDown.A")
    assert await host.get_state_objects("shutters.*") == []


async def test_coordinates_and_time(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """Location and time zone of Home Assistant are used."""
    host: HassHost = loaded.runtime_data
    assert await host.get_system_coordinates() == (hass.config.latitude, hass.config.longitude)
    assert host.now().tzinfo is dt_util.get_default_time_zone()


# ---- entities ----------------------------------------------------------------------------------------


async def test_sensor_events(hass: HomeAssistant, stub_core: type[StubCore], freezer: FrozenDateTimeFactory) -> None:
    """A change has ts == lc, a refresh has not, an unavailable entity keeps its value."""
    hass.states.async_set("binary_sensor.window", "off")
    entry = await setup(hass, make_entry(shutter(triggerID="binary_sensor.window")))
    host: HassHost = entry.runtime_data
    core = stub_core.instances[0]
    assert core.events == []  # the first value is no change

    hass.states.async_set("binary_sensor.window", "on")
    await hass.async_block_till_done()
    assert core.changes("binary_sensor.window") == [True]
    state = await host.get_foreign_state("binary_sensor.window")
    assert (state.ack, state.val) == (True, True)

    # reported without change, and with a changed attribute; both also within the same millisecond
    hass.states.async_set("binary_sensor.window", "on")
    hass.states.async_set("binary_sensor.window", "on", {"battery": 5})
    await hass.async_block_till_done()
    assert core.values("binary_sensor.window") == [True, True, True]
    assert core.changes("binary_sensor.window") == [True]

    freezer.tick(10)
    for value in ("unavailable", "unknown"):
        hass.states.async_set("binary_sensor.window", value)
    hass.states.async_remove("binary_sensor.window")
    await hass.async_block_till_done()
    assert len(core.events) == 3
    assert (await host.get_foreign_state("binary_sensor.window")).lc == state.lc

    hass.states.async_set("binary_sensor.window", "on")
    await hass.async_block_till_done()
    assert core.changes("binary_sensor.window") == [True]
    hass.states.async_set("binary_sensor.window", "off")
    await hass.async_block_till_done()
    assert core.changes("binary_sensor.window") == [True, False]
    await hass.config_entries.async_unload(entry.entry_id)


async def test_unknown_ids(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """Missing entities and empty ids have no state and raise nothing."""
    host: HassHost = loaded.runtime_data
    assert await host.get_foreign_state("sensor.nothing") is None
    assert await host.get_foreign_state("") is None
    assert await host.get_foreign_state("none.heute.boolean") is None
    assert await host.get_foreign_state(None) is None
    host.subscribe_foreign_states("")
    host.subscribe_foreign_states(None)
    await host.set_foreign_state("", 5)
    # an entity that is read without a subscription follows its state, but has no events
    hass.states.async_set("sensor.nothing", "5")
    await hass.async_block_till_done()
    assert (await host.get_foreign_state("sensor.nothing")).val == 5
    assert StubCore.instances[0].events == []


# ---- drives ------------------------------------------------------------------------------------------


async def test_drive(hass: HomeAssistant, loaded: MockConfigEntry, freezer: FrozenDateTimeFactory) -> None:
    """The target is the state at once, the positions of the drive are held back."""
    calls = async_mock_service(hass, "cover", "set_cover_position")
    host: HassHost = loaded.runtime_data
    core = StubCore.instances[0]
    freezer.tick(60)

    await host.set_foreign_state(COVER, "30")
    state = await host.get_foreign_state(COVER)
    assert (state.val, state.ack, state.lc) == (30, False, host.now_ms())
    await hass.async_block_till_done()
    assert calls[0].data == {"entity_id": COVER, "position": 30}
    assert core.changes(COVER) == [30]

    freezer.tick(1)
    cover(hass, "open", 100, force_update=True)  # not started yet
    for position in (100, 80, 50):
        cover(hass, "closing", position)
        await hass.async_block_till_done()
        assert (await host.get_foreign_state(COVER)).val == 30
    cover(hass, "open", 30)
    await hass.async_block_till_done()
    assert core.values(COVER) == [30, 30]
    assert core.changes(COVER) == [30]
    assert (await host.get_foreign_state(COVER)).ack is True

    # finished: a drive that was started elsewhere is reported once, when it stops
    freezer.tick(1)
    cover(hass, "opening", 31)
    cover(hass, "opening", 60)
    await hass.async_block_till_done()
    assert (await host.get_foreign_state(COVER)).val == 30
    cover(hass, "open", 70)
    await hass.async_block_till_done()
    assert core.changes(COVER) == [30, 70]


async def test_drive_stops_elsewhere(
    hass: HomeAssistant, loaded: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """The final position often follows the end of the drive; a real difference is taken over."""
    async_mock_service(hass, "cover", "set_cover_position")
    host: HassHost = loaded.runtime_data
    core = StubCore.instances[0]
    await host.set_foreign_state(COVER, 0)
    cover(hass, "closing", 90)
    cover(hass, "open", 4)
    await hass.async_block_till_done()
    cover(hass, "closed", 0)
    await hass.async_block_till_done()
    assert core.changes(COVER) == [0]

    await host.set_foreign_state(COVER, 100)
    cover(hass, "opening", 10)
    cover(hass, "open", 40)
    await pass_time(hass, freezer, STOP_SETTLE / 2)
    assert (await host.get_foreign_state(COVER)).val == 100
    cover(hass, "open", 40, force_update=True)  # repeated reports do not postpone it
    await pass_time(hass, freezer, STOP_SETTLE / 2 + 1)
    assert core.changes(COVER) == [0, 100, 40]


async def test_drive_reverses(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """A command in the other direction: the stop in between is not the result."""
    async_mock_service(hass, "cover", "set_cover_position")
    host: HassHost = loaded.runtime_data
    core = StubCore.instances[0]
    await host.set_foreign_state(COVER, 0)
    cover(hass, "closing", 60)
    await host.set_foreign_state(COVER, 100)
    cover(hass, "closing", 50)
    cover(hass, "open", 48)
    cover(hass, "opening", 49)
    cover(hass, "open", 100)
    await hass.async_block_till_done()
    assert core.changes(COVER) == [0, 100]
    assert core.values(COVER) == [0, 100, 100]


async def test_drive_without_moving_states(
    hass: HomeAssistant, loaded: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """Covers that only report positions: intermediate ones are not taken for a manual drive."""
    async_mock_service(hass, "cover", "set_cover_position")
    host: HassHost = loaded.runtime_data
    core = StubCore.instances[0]
    await host.set_foreign_state(COVER, 20)
    for position in (100, 70, 40):
        cover(hass, "open", position)
        await pass_time(hass, freezer, REPORT_SETTLE / 2)
    cover(hass, "open", 20)
    await hass.async_block_till_done()
    assert core.changes(COVER) == [20]

    await host.set_foreign_state(COVER, 80)
    cover(hass, "open", 50)
    await pass_time(hass, freezer, REPORT_SETTLE + 1)
    assert core.changes(COVER) == [20, 80, 50]


async def test_drive_that_never_starts(
    hass: HomeAssistant, loaded: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """The old position is taken over when the cover does not react at all."""
    async_mock_service(hass, "cover", "set_cover_position")
    host: HassHost = loaded.runtime_data
    core = StubCore.instances[0]
    await host.set_foreign_state(COVER, 20)
    cover(hass, "open", 100, force_update=True)
    await pass_time(hass, freezer, MOVING_TIMEOUT - 5)
    assert core.changes(COVER) == [20]
    await pass_time(hass, freezer, 10)
    assert core.changes(COVER) == [20, 100]


async def test_cover_keeps_moving(hass: HomeAssistant, loaded: MockConfigEntry, freezer: FrozenDateTimeFactory) -> None:
    """A cover that never leaves the state "closing" is followed after 180 seconds."""
    core = StubCore.instances[0]
    cover(hass, "closing", 90)
    await pass_time(hass, freezer, MOVING_TIMEOUT + 1)
    assert core.changes(COVER) == [90]
    cover(hass, "closing", 80)
    await hass.async_block_till_done()
    assert core.changes(COVER) == [90, 80]
    cover(hass, "open", 80)
    cover(hass, "opening", 85)
    await hass.async_block_till_done()
    assert core.changes(COVER) == [90, 80]


async def test_cover_without_position(hass: HomeAssistant, stub_core: type[StubCore]) -> None:
    """Such a cover is driven to the nearest end and this is not taken for a manual drive."""
    opened = async_mock_service(hass, "cover", "open_cover")
    closed = async_mock_service(hass, "cover", "close_cover")
    cover(hass, "open", features=3)
    entry = await setup(hass, make_entry(shutter()))
    host: HassHost = entry.runtime_data
    core = stub_core.instances[0]
    assert (await host.get_foreign_state(COVER)).val == 100

    await host.set_foreign_state(COVER, 30)
    cover(hass, "closing", features=3)
    cover(hass, "closed", features=3)
    await hass.async_block_till_done()
    assert (len(opened), len(closed)) == (0, 1)
    assert core.changes(COVER) == [30]
    assert core.values(COVER) == [30, 30]

    # also not after a restart
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    core = stub_core.instances[-1]
    host = entry.runtime_data
    assert (await host.get_foreign_state(COVER)).val == 30
    assert core.events == []

    cover(hass, "open", features=3)
    await hass.async_block_till_done()
    assert core.changes(COVER) == [100]
    cover(hass, "closed", features=3)
    await hass.async_block_till_done()
    assert core.changes(COVER) == [100, 0]
    await host.set_foreign_state(COVER, 70)
    await hass.async_block_till_done()
    assert len(opened) == 1
    await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("domain", ["number", "input_number"])
async def test_drive_number(hass: HomeAssistant, stub_core: type[StubCore], domain: str) -> None:
    """Number entities can be used as shutter."""
    calls = async_mock_service(hass, domain, "set_value")
    entity_id = f"{domain}.blind"
    hass.states.async_set(entity_id, "0.0")
    entry = await setup(hass, make_entry(shutter(entity=entity_id)))
    await entry.runtime_data.set_foreign_state(entity_id, 55)
    await hass.async_block_till_done()
    assert calls[0].data == {"entity_id": entity_id, "value": 55}
    hass.states.async_set(entity_id, "55.0")
    await hass.async_block_till_done()
    assert stub_core.instances[0].changes(entity_id) == [55]
    await hass.config_entries.async_unload(entry.entry_id)


async def test_drive_errors(
    hass: HomeAssistant, loaded: MockConfigEntry, caplog: pytest.LogCaptureFixture
) -> None:
    """Errors of a drive are logged and never reach the core."""
    async_mock_service(hass, "cover", "set_cover_position", raise_exception=HomeAssistantError("motor broken"))
    host: HassHost = loaded.runtime_data
    await host.set_foreign_state(COVER, 10)
    await hass.async_block_till_done()
    assert "motor broken" in caplog.text
    await host.set_foreign_state("cover.missing", 10)
    assert "cover.missing does not exist" in caplog.text
    hass.states.async_set("light.a", "on")
    await host.set_foreign_state("light.a", 10)
    assert "light.a is no cover" in caplog.text
    await host.set_foreign_state(COVER, "abc")
    assert "no valid level" in caplog.text


# ---- timers, jobs and tasks --------------------------------------------------------------------------


async def test_timers(hass: HomeAssistant, loaded: MockConfigEntry, freezer: FrozenDateTimeFactory) -> None:
    """setTimeout, clearTimeout and delay."""
    host: HassHost = loaded.runtime_data
    calls: list[str] = []

    async def coroutine() -> None:
        calls.append("coroutine")

    async def waits() -> None:
        calls.append("start")
        await host.delay(2000)
        calls.append("end")

    host.set_timeout(lambda: calls.append("timeout"), 1000)
    host.set_timeout(coroutine, 1000)
    host.clear_timeout(host.set_timeout(lambda: calls.append("cancelled"), 1000))
    host.clear_timeout(None)
    host.create_task(waits(), "waits")
    assert calls == ["start"]  # eager
    await pass_time(hass, freezer, 1.1)
    assert calls == ["start", "timeout", "coroutine"]
    await pass_time(hass, freezer, 1)
    assert calls[-1] == "end"


async def test_failing_callbacks(
    hass: HomeAssistant, loaded: MockConfigEntry, freezer: FrozenDateTimeFactory, caplog: pytest.LogCaptureFixture
) -> None:
    """Exceptions are logged with the name of the task."""
    host: HassHost = loaded.runtime_data

    async def fails() -> None:
        raise ValueError("broken")

    def fails_sync() -> None:
        raise ValueError("broken too")

    host.create_task(fails(), "sunProtect")
    assert "sunProtect failed: broken" in caplog.text
    host.set_timeout(fails_sync, 1)
    await pass_time(hass, freezer, 1)
    assert "broken too" in caplog.text


async def test_jobs(hass: HomeAssistant, loaded: MockConfigEntry, freezer: FrozenDateTimeFactory) -> None:
    """Jobs repeat, a second one with the same name is refused, a job may replace itself."""
    host: HassHost = loaded.runtime_data
    now = dt_util.now().replace(hour=12, minute=0, second=0, microsecond=0) + timedelta(days=1)
    freezer.move_to(now)
    calls: list[str] = []

    async def job() -> None:
        calls.append(f"{host.now():%H:%M}")

    def replaces() -> None:
        calls.append("replaced")
        host.cancel_job("replaces")
        assert host.schedule_job("replaces", "0 5 * * *", replaces)

    assert host.schedule_job("job", "30 12 * * *", job)
    assert not host.schedule_job("job", "31 12 * * *", job)
    assert not host.schedule_job("invalid", "undefined undefined * * *", job)
    assert host.schedule_job("replaces", "20 12 * * *", replaces)
    host.cancel_job("unknown")

    freezer.move_to(now + timedelta(minutes=20))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert calls == ["replaced"]
    assert host.next_run("replaces").hour == 5
    for day in range(2):
        freezer.move_to(now + timedelta(days=day, minutes=30))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
    assert calls.count("12:30") == 2
    host.cancel_job("job")
    freezer.move_to(now + timedelta(days=2, minutes=30))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert calls.count("12:30") == 2


async def test_unload_cancels_everything(
    hass: HomeAssistant, loaded: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """Nothing of the core runs after the unload."""
    host: HassHost = loaded.runtime_data
    core = StubCore.instances[0]
    calls: list[str] = []

    async def waits() -> None:
        await host.delay(1000)
        calls.append("task")

    task = host.create_task(waits(), "waits")
    host.set_timeout(lambda: calls.append("timeout"), 1000)
    host.schedule_job("job", "*/5 * * * *", lambda: calls.append("job"))
    cover(hass, "closing", 50)
    assert await hass.config_entries.async_unload(loaded.entry_id)
    assert core.unloaded
    assert task.cancelled()
    assert host.set_timeout(lambda: calls.append("late"), 1) is None
    assert not host.schedule_job("late", "*/5 * * * *", lambda: None)
    assert host.create_task(waits(), "late") is None
    with pytest.raises(asyncio.CancelledError):
        await host.delay(1)
    hass.states.async_set(COVER, "open", {"current_position": 1})
    await pass_time(hass, freezer, 1000)
    assert calls == []
    assert core.events == []


# ---- persistence -------------------------------------------------------------------------------------


async def test_persistence(hass: HomeAssistant, stub_core: type[StubCore], hass_storage: dict[str, Any]) -> None:
    """After a restart only real changes are events; lc survives."""
    hass.states.async_set("binary_sensor.window", "off")
    cover(hass, "open", 100)
    entry = await setup(hass, make_entry(shutter(triggerID="binary_sensor.window")))
    host: HassHost = entry.runtime_data
    await host.set_state("shutters.autoUp.Kitchen", False, True)
    await host.create_state_object("shutters.autoUp.Kitchen", {"type": "boolean"})
    cover(hass, "open", 60)
    await hass.async_block_till_done()
    before = await host.get_foreign_state(COVER)
    assert await hass.config_entries.async_unload(entry.entry_id)
    data = hass_storage[storage_key(entry.entry_id)]["data"]
    assert data["states"]["shutters.currentStates"]["val"] == "{}"
    assert data["foreign"][COVER]["val"] == 60

    hass.states.async_set("binary_sensor.window", "on")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    host = entry.runtime_data
    core = stub_core.instances[-1]
    assert (await host.get_state("shutters.autoUp.Kitchen")).val is False
    assert await host.get_state_objects("shutters.autoUp.*") == ["shutters.autoUp.Kitchen"]
    assert (await host.get_foreign_state(COVER)).lc == before.lc
    assert core.changes("binary_sensor.window") == [True]
    assert core.values(COVER) == []
    await hass.config_entries.async_unload(entry.entry_id)


async def test_delayed_save(
    hass: HomeAssistant, loaded: MockConfigEntry, freezer: FrozenDateTimeFactory, hass_storage: dict[str, Any]
) -> None:
    """A crash loses only a few seconds."""
    host: HassHost = loaded.runtime_data
    key = storage_key(loaded.entry_id)
    await host.set_state("control.Holiday", True, True)
    await pass_time(hass, freezer, 6)
    await host.set_state("control.schoolfree", True, True)
    await pass_time(hass, freezer, 5)
    await pass_time(hass, freezer, 1)
    assert hass_storage[key]["data"]["states"]["control.Holiday"]["val"] is True


async def test_start_and_stop_of_home_assistant(
    hass: HomeAssistant, stub_core: type[StubCore], hass_storage: dict[str, Any]
) -> None:
    """The core starts after Home Assistant and is stopped with it."""
    hass.set_state(CoreState.not_running)
    entry = await setup(hass, make_entry(shutter()))
    assert stub_core.instances == []
    assert not entry.runtime_data.running
    cover(hass, "open", 55)
    hass.set_state(CoreState.running)
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STARTED)
    await hass.async_block_till_done()
    core = stub_core.instances[0]
    assert entry.runtime_data.running
    assert (await entry.runtime_data.get_foreign_state(COVER)).val == 55

    hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    await hass.async_block_till_done()
    assert core.unloaded
    assert hass_storage[storage_key(entry.entry_id)]["data"]["foreign"][COVER]["val"] == 55
    core.unloaded = False
    await hass.config_entries.async_unload(entry.entry_id)
    assert not core.unloaded  # only once


async def test_update_config(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """Settings stored by the core do not restart it and contain no runtime fields."""
    host: HassHost = loaded.runtime_data
    row = {**host.config["events"][0], "lightValueUp": "7"}
    assert row["currentAction"] == "none"
    await host.update_config({"events": [row]})
    await hass.async_block_till_done()
    assert loaded.options["events"][0]["lightValueUp"] == "7"
    assert "currentAction" not in loaded.options["events"][0]
    assert loaded.options["shutterStateRound"] == 1
    assert len(StubCore.instances) == 1
    assert host.config["events"][0]["currentAction"] == "none"


