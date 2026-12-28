"""Switches of ShutterControl: operating modes and the automatic functions of every shutter."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import ShuttercontrolConfigEntry
from .const import SHUTTER_PAUSE, SHUTTER_SWITCHES
from .core.is_summer_time import to_bool
from .entity import ShuttercontrolEntity, ShutterEntity
from .settings import shutter_ids
from .states import control_switches

ICONS = {
    "Holiday": "mdi:beach",
    "schoolfree": "mdi:school",
    "Xmas": "mdi:pine-tree",
    "pause": "mdi:pause-circle-outline",
    "autoLiving": "mdi:sofa",
    "autoSleep": "mdi:bed",
    "autoChildren": "mdi:teddy-bear",
    "autoUp": "mdi:arrow-up-box",
    "autoDown": "mdi:arrow-down-box",
    "autoSun": "mdi:sun-angle",
}

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: ShuttercontrolConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Set up the switches."""
    host = entry.runtime_data
    entities: list[SwitchEntity] = [ControlSwitch(host, f"control.{name}") for name in control_switches(host.config)]
    entities += [
        ShutterSwitch(host, channel, device)
        for device in shutter_ids(entry.options)
        for channel in (*SHUTTER_SWITCHES, SHUTTER_PAUSE)
    ]
    async_add_entities(entities)


class ControlSwitch(ShuttercontrolEntity, SwitchEntity):
    """Switch of a boolean state."""

    @property
    def icon(self) -> str:
        """Return the icon."""
        # the other switches are the ones of the own areas
        return ICONS.get(self._state_id.split(".")[1], "mdi:floor-plan")

    @property
    def is_on(self) -> bool | None:
        """Return the value of the state."""
        # a trigger entity may have written something else than a boolean
        return None if self._value is None else to_bool(self._value)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Switch on."""
        self._host.async_user_command(self._state_id, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Switch off."""
        self._host.async_user_command(self._state_id, False)


class ShutterSwitch(ShutterEntity, ControlSwitch):
    """Switch of an automatic function of one shutter."""
