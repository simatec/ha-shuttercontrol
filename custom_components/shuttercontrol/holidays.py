"""Holiday information for the core.

The original adapter reads `<instance>.heute.boolean` / `<instance>.morgen.boolean` of the adapter "feiertage"
and `<instance>.info.today` / `<instance>.info.tomorrow` of "schoolfree". Here the "instance" is an entity: a
calendar, or anything with an on/off state. This module provides the values of these ids.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
import logging
from typing import Any

from homeassistant.core import HomeAssistant, valid_entity_id
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .const import (
    CONF_PUBLIC_HOLIDAY_INVERT,
    CONF_PUBLIC_HOLIDAY_SOURCE,
    CONF_PUBLIC_HOLIDAY_SOURCE_TOMORROW,
    CONF_PUBLIC_HOLIDAYS,
    CONF_SCHOOLFREE,
    CONF_SCHOOLFREE_SOURCE,
    CONF_SCHOOLFREE_SOURCE_TOMORROW,
)
from .core.types import AdapterConfig
from .foreign import state_value

_LOOKUP_TIMEOUT = 30


@dataclass(frozen=True, slots=True)
class HolidaySource:
    """One configured source and the ids it provides."""

    entity_id: str
    tomorrow_entity_id: str
    today_id: str
    tomorrow_id: str
    invert: bool = False

    @property
    def entity_ids(self) -> set[str]:
        """Entities whose changes make a new evaluation necessary."""
        return {entity for entity in (self.entity_id, self.tomorrow_entity_id) if entity}


def holiday_sources(config: AdapterConfig) -> list[HolidaySource]:
    """Return the active sources of the configuration."""
    sources = []
    entity = config[CONF_PUBLIC_HOLIDAY_SOURCE]
    if config[CONF_PUBLIC_HOLIDAYS] is True and entity and valid_entity_id(entity):
        sources.append(
            HolidaySource(
                entity,
                config[CONF_PUBLIC_HOLIDAY_SOURCE_TOMORROW] or "",
                f"{entity}.heute.boolean",
                f"{entity}.morgen.boolean",
                config[CONF_PUBLIC_HOLIDAY_INVERT] is True,
            )
        )
    entity = config[CONF_SCHOOLFREE_SOURCE]
    if config[CONF_SCHOOLFREE] is True and entity and valid_entity_id(entity):
        sources.append(
            HolidaySource(
                entity,
                config[CONF_SCHOOLFREE_SOURCE_TOMORROW] or "",
                f"{entity}.info.today",
                f"{entity}.info.tomorrow",
            )
        )
    return sources


class HolidayProvider:
    """Evaluates the sources and hands the values over to the host."""

    def __init__(
        self,
        hass: HomeAssistant,
        config: AdapterConfig,
        write: Callable[[str, bool], None],
        log: logging.Logger | logging.LoggerAdapter,
    ) -> None:
        """Initialize the provider."""
        self._hass = hass
        self._write = write
        self._log = log
        self._lock = asyncio.Lock()
        self.sources = holiday_sources(config)

    @property
    def entity_ids(self) -> set[str]:
        """All entities the values depend on."""
        return {entity for source in self.sources for entity in source.entity_ids}

    async def async_refresh(self) -> None:
        """Evaluate all sources for today and tomorrow."""
        async with self._lock:
            today = dt_util.now().date()
            for source in self.sources:
                value = await self._evaluate(source.entity_id, today, source.invert, is_today=True)
                if value is not None:
                    self._write(source.today_id, value)
                # an extra entity describes tomorrow with its current state, a calendar with its events
                extra = source.tomorrow_entity_id
                value = await self._evaluate(
                    extra or source.entity_id,
                    today + timedelta(days=1),
                    source.invert,
                    is_today=bool(extra) and not extra.startswith("calendar."),
                )
                if value is not None:
                    self._write(source.tomorrow_id, value)

    async def _evaluate(self, entity_id: str, day: date, invert: bool, *, is_today: bool) -> bool | None:
        """Return the value of a day or None when it is not known."""
        value: bool | None = None
        if entity_id.startswith("calendar."):
            value = await self._calendar_day(entity_id, day)
        elif not is_today:
            value = await self._workday_day(entity_id, day)
        if value is None and is_today:
            current = state_value(self._hass.states.get(entity_id))
            if current is not None:
                value = current is True or current == 1
        if value is None:
            return None
        return not value if invert else value

    async def _call(self, domain: str, service: str, entity_id: str, data: dict[str, Any]) -> dict[str, Any] | None:
        state = self._hass.states.get(entity_id)
        if state_value(state) is None or not self._hass.services.has_service(domain, service):
            return None
        try:
            async with asyncio.timeout(_LOOKUP_TIMEOUT):
                response = await self._hass.services.async_call(
                    domain, service, {"entity_id": entity_id, **data}, blocking=True, return_response=True
                )
        except Exception as err:  # noqa: BLE001 - the integration behind the entity may raise anything
            self._log.warning("The days of %s cannot be read: %s", entity_id, err or type(err).__name__)
            return None
        result = (response or {}).get(entity_id)
        return result if isinstance(result, dict) else None

    async def _calendar_day(self, entity_id: str, day: date) -> bool | None:
        """Return True when the calendar has an event on this day."""
        start = dt_util.start_of_local_day(day)
        end = dt_util.start_of_local_day(day + timedelta(days=1))
        result = await self._call(
            "calendar",
            "get_events",
            entity_id,
            {"start_date_time": start.isoformat(), "end_date_time": end.isoformat()},
        )
        if result is None:
            return None
        return any(_overlaps(event, start, end) for event in result.get("events", []))

    async def _workday_day(self, entity_id: str, day: date) -> bool | None:
        """Ask the Workday integration for another day, its sensor only knows today."""
        entry = er.async_get(self._hass).async_get(entity_id)
        if entry is None or entry.platform != "workday":
            return None
        result = await self._call("workday", "check_date", entity_id, {"check_date": day.isoformat()})
        value = None if result is None else result.get("workday")
        return value if isinstance(value, bool) else None


def _overlaps(event: dict[str, Any], start: datetime, end: datetime) -> bool:
    """Check an event of calendar.get_events; the end of an event is exclusive."""
    event_start = _event_time(event.get("start"))
    event_end = _event_time(event.get("end")) or event_start
    if event_start is None or event_end is None:
        return False
    return event_start < end and (event_end > start or event_start == event_end == start)


def _event_time(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    if len(value) == 10 and (day := dt_util.parse_date(value)):
        return dt_util.start_of_local_day(day)
    parsed = dt_util.parse_datetime(value)
    if parsed is None:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=dt_util.get_default_time_zone())
