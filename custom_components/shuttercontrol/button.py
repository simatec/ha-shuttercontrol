"""Buttons of ShutterControl: drive all shutters or the shutters of one area."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import ShuttercontrolConfigEntry
from .entity import ShuttercontrolEntity
from .states import control_buttons

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: ShuttercontrolConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Set up the buttons."""
    host = entry.runtime_data
    async_add_entities(ControlButton(host, f"control.{name}") for name in control_buttons(host.config))


class ControlButton(ShuttercontrolEntity, ButtonEntity):
    """Button that starts an action of the core."""

    @property
    def icon(self) -> str:
        """Return the icon."""
        name = self._state_id.split(".")[1]
        if name.startswith("open"):
            return "mdi:window-shutter-open"
        if name.startswith("close"):
            return "mdi:window-shutter"
        return "mdi:sun-angle" if name.startswith("sun") else "mdi:window-shutter-auto"

    async def async_press(self) -> None:
        """Send the command."""
        self._host.async_user_command(self._state_id, True)
