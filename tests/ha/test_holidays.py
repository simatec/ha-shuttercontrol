"""Tests of the holiday sources."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.shuttercontrol.hass_host import HassHost
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .conftest import StubCore, make_entry, setup, shutter

CALENDAR = "calendar.holidays"
TODAY = f"{CALENDAR}.heute.boolean"
TOMORROW = f"{CALENDAR}.morgen.boolean"


async def value(host: HassHost, state_id: str) -> Any:
    """Value of a state or None."""
    state = await host.get_foreign_state(state_id)
    return None if state is None else state.val


class Calendar:
    """Answers calendar.get_events like the calendar integration."""

    def __init__(self, hass: HomeAssistant, events: list[tuple[str, str]]) -> None:
        """Register the service."""
        self.events = events
        self.fails = False
        hass.services.async_register(
            "calendar", "get_events", self._get_events, supports_response=SupportsResponse.ONLY
        )

    async def _get_events(self, call: ServiceCall) -> dict[str, Any]:
        if self.fails:
            raise HomeAssistantError("offline")
        # deliberately all events: the integration has to check the days on its own
        return {call.data["entity_id"]: {"events": [{"start": a, "end": b, "summary": "x"} for a, b in self.events]}}


@pytest.fixture
def noon(freezer: FrozenDateTimeFactory, hass: HomeAssistant) -> FrozenDateTimeFactory:
    """24.12.2026 12:00 local time."""
    freezer.move_to(dt_util.now().replace(year=2026, month=12, day=24, hour=12, minute=0, second=0, microsecond=0))
    return freezer


async def test_calendar(
    hass: HomeAssistant, stub_core: type[StubCore], noon: FrozenDateTimeFactory, caplog: pytest.LogCaptureFixture
) -> None:
    """Whole days of a calendar, renewed at midnight."""
    calendar = Calendar(hass, [("2026-12-25", "2026-12-27"), ("2026-12-23", "2026-12-24")])
    hass.states.async_set(CALENDAR, "off")
    entry = await setup(hass, make_entry(shutter(), publicHolInstance=CALENDAR))
    host: HassHost = entry.runtime_data
    core = stub_core.instances[0]
    assert (await value(host, TODAY), await value(host, TOMORROW)) == (False, True)
    assert core.events == []

    midnight = dt_util.start_of_local_day() + timedelta(days=1)
    expected = {1: (True, True), 2: (True, False), 3: (False, False)}
    for day, values in expected.items():
        noon.move_to(midnight + timedelta(days=day - 1, seconds=1))
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)
        assert (await value(host, TODAY), await value(host, TOMORROW)) == values
    assert core.changes(TODAY) == [True, False]
    assert core.changes(TOMORROW) == [False]

    # a new event is found with the change of the calendar, a failed request keeps the values
    start = dt_util.now().replace(hour=8)
    calendar.events.append((start.isoformat(), (start + timedelta(hours=1)).isoformat()))
    hass.states.async_set(CALENDAR, "off", {"message": "new"})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert await value(host, TODAY) is True
    calendar.fails = True
    hass.states.async_set(CALENDAR, "on", {"message": "newer"})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert await value(host, TODAY) is True
    assert await value(host, TOMORROW) is False
    assert "offline" in caplog.text
    await hass.config_entries.async_unload(entry.entry_id)


async def test_workday_sensor(hass: HomeAssistant, stub_core: type[StubCore], noon: FrozenDateTimeFactory) -> None:
    """The Workday sensor is inverted and asked for tomorrow."""
    dates: list[str] = []

    async def check_date(call: ServiceCall) -> dict[str, Any]:
        dates.append(str(call.data["check_date"]))
        return {call.data["entity_id"]: {"workday": False}}

    hass.services.async_register("workday", "check_date", check_date, supports_response=SupportsResponse.ONLY)
    entity = er.async_get(hass).async_get_or_create("binary_sensor", "workday", "x", suggested_object_id="workday")
    hass.states.async_set(entity.entity_id, "on")
    entry = await setup(hass, make_entry(publicHolInstance=entity.entity_id, publicHolInvert=True))
    host: HassHost = entry.runtime_data
    assert await value(host, f"{entity.entity_id}.heute.boolean") is False
    assert await value(host, f"{entity.entity_id}.morgen.boolean") is True
    assert dates == ["2026-12-25"]
    hass.states.async_set(entity.entity_id, "off")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert await value(host, f"{entity.entity_id}.heute.boolean") is True
    await hass.config_entries.async_unload(entry.entry_id)


async def test_plain_sensors(hass: HomeAssistant, stub_core: type[StubCore]) -> None:
    """Any on/off entity works, tomorrow needs an entity of its own. School holidays have their own ids."""
    hass.states.async_set("binary_sensor.holiday", "on")
    hass.states.async_set("binary_sensor.school", "off")
    hass.states.async_set("binary_sensor.school_tomorrow", "on")
    entry = await setup(
        hass,
        make_entry(
            publicHolInstance="binary_sensor.holiday",
            schoolfree=True,
            schoolfreeInstance="binary_sensor.school",
            schoolfreeInstanceTomorrow="binary_sensor.school_tomorrow",
        ),
    )
    host: HassHost = entry.runtime_data
    assert await value(host, "binary_sensor.holiday.heute.boolean") is True
    assert await value(host, "binary_sensor.holiday.morgen.boolean") is None
    assert await value(host, "binary_sensor.school.info.today") is False
    assert await value(host, "binary_sensor.school.info.tomorrow") is True
    hass.states.async_set("binary_sensor.school_tomorrow", "off")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert stub_core.instances[0].changes("binary_sensor.school.info.tomorrow") == [False]
    await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("config", [{"publicHolidays": False, "publicHolInstance": "binary_sensor.a"}, {}])
async def test_not_configured(hass: HomeAssistant, stub_core: type[StubCore], config: dict[str, Any]) -> None:
    """Without a source there are no states."""
    hass.states.async_set("binary_sensor.a", "on")
    entry = await setup(hass, make_entry(**config))
    assert await value(entry.runtime_data, "binary_sensor.a.heute.boolean") is None
    await hass.config_entries.async_unload(entry.entry_id)
