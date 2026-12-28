"""Sensors of ShutterControl: calculated times, sun position and the last automatic action of every shutter."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity, SensorEntityDescription, SensorStateClass
from homeassistant.const import DEGREE, PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import ShuttercontrolConfigEntry
from .core.js import is_finite
from .entity import ShuttercontrolEntity, ShutterEntity
from .hass_host import HassHost
from .settings import shutter_ids
from .states import info_times

TIME_ICONS = {
    "Sunrise": "mdi:weather-sunset-up",
    "Sunset": "mdi:weather-sunset-down",
    "GoldenHour": "mdi:weather-sunset",
    "GoldenHourEnd": "mdi:weather-sunny",
}

SUN_SENSORS = (
    SensorEntityDescription(
        key="info.Elevation",
        icon="mdi:sun-angle-outline",
        native_unit_of_measurement=DEGREE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
    ),
    SensorEntityDescription(
        key="info.Azimut",
        icon="mdi:sun-compass",
        native_unit_of_measurement=DEGREE,
        state_class=SensorStateClass.MEASUREMENT_ANGLE,
        suggested_display_precision=1,
    ),
)

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: ShuttercontrolConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Set up the sensors."""
    host = entry.runtime_data
    entities: list[SensorEntity] = [TextSensor(host, f"info.{name}") for name in info_times(host.config)]
    entities += [SunSensor(host, description) for description in SUN_SENSORS]
    for device in shutter_ids(entry.options):
        entities.append(ShutterActionSensor(host, "autoState", device))
        entities.append(ShutterLevelSensor(host, "autoLevel", device))
    async_add_entities(entities)


class TextSensor(ShuttercontrolEntity, SensorEntity):
    """Sensor of a text state, e.g. a time as HH:MM."""

    @property
    def icon(self) -> str | None:
        """Return the icon."""
        name = self._state_id.split(".")[1]
        return TIME_ICONS.get(name, "mdi:clock-end" if name.startswith("down") else "mdi:clock-start")

    @property
    def native_value(self) -> str | None:
        """Return the text."""
        return None if self._value in (None, "") else str(self._value)


class SunSensor(ShuttercontrolEntity, SensorEntity):
    """Sensor of the sun position."""

    def __init__(self, host: HassHost, description: SensorEntityDescription) -> None:
        """Initialize the sensor."""
        super().__init__(host, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float | None:
        """Return the angle."""
        return self._value if is_finite(self._value) else None


class ShutterActionSensor(ShutterEntity, TextSensor):
    """Last automatic action of a shutter, with the same values as in the original adapter."""

    _attr_icon = "mdi:window-shutter-cog"

    @property
    def extra_state_attributes(self) -> dict[str, str] | None:
        """Return why the device was moved the last time."""
        reason = self._host.reasons.get(self._state_id.split(".")[2])
        return None if reason is None else {"reason": reason}

    @property
    def icon(self) -> str | None:
        """Return the icon."""
        return self._attr_icon


class ShutterLevelSensor(ShutterEntity, SensorEntity):
    """Position the automation has set."""

    _attr_icon = "mdi:window-shutter-settings"
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> float | None:
        """Return the position."""
        return self._value if is_finite(self._value) else None
