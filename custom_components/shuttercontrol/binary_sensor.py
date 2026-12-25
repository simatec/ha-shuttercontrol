"""Binary sensor of ShutterControl: christmas period."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import ShuttercontrolConfigEntry
from .core.is_summer_time import to_bool
from .entity import ShuttercontrolEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: ShuttercontrolConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Set up the binary sensor."""
    async_add_entities([InfoBinarySensor(entry.runtime_data, "info.Xmas")])


class InfoBinarySensor(ShuttercontrolEntity, BinarySensorEntity):
    """Shows whether the configured christmas period is active."""

    _attr_icon = "mdi:calendar-star"

    @property
    def is_on(self) -> bool | None:
        """Return the value of the state."""
        return None if self._value is None else to_bool(self._value)
