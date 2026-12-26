"""Base classes of the ShutterControl entities."""

from __future__ import annotations

import re
from typing import Any

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, SIGNAL_STATE
from .core.areas import area_name
from .core.types import State
from .hass_host import HassHost
from .states import split_area_state

_WORD_START = re.compile(r"(?<=[a-z])(?=[A-Z])")


def translation_key(name: str) -> str:
    """Translation key of a state name: upTimeLiving -> up_time_living."""
    return _WORD_START.sub("_", name).lower()


class ShuttercontrolEntity(Entity):
    """An entity that shows one state of the core. It belongs to the main device.

    The devices themselves are created in __init__.py.
    """

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, host: HassHost, state_id: str) -> None:
        """Initialize the entity."""
        self._host = host
        self._state_id = state_id
        self._attr_unique_id = f"{DOMAIN}_{state_id}"
        name = state_id.split(".")[1]
        # own and renamed areas: a general name with the name of the area
        if (parts := split_area_state(state_id)) and (area := area_name(host.config, parts[1])):
            name = f"{parts[0]}Area"
            self._attr_translation_placeholders = {"area": area}
        self._attr_translation_key = translation_key(name)
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, DOMAIN)})

    @property
    def _value(self) -> Any | None:
        """Value of the state."""
        state = self._host.states.get(self._state_id)
        return None if state is None else state.val

    async def async_added_to_hass(self) -> None:
        """Follow the state."""
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_STATE, self._state_written))

    @callback
    def _state_written(self, state_id: str, state: State | None) -> None:
        if state_id == self._state_id and state is not None:
            self.async_write_ha_state()


class ShutterEntity(ShuttercontrolEntity):
    """An entity of a single shutter, which is a device of its own."""

    def __init__(self, host: HassHost, channel: str, device: str) -> None:
        """Initialize the entity for the state shutters.<channel>.<device>."""
        super().__init__(host, f"shutters.{channel}.{device}")
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, f"shutter_{device}")})
