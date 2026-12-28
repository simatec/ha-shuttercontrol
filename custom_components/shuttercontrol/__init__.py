"""The ShutterControl integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import config_validation as cv, device_registry as dr, entity_registry as er
from homeassistant.helpers.device_registry import DeviceEntryType
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.typing import ConfigType

from .const import CONF_EVENTS, DOCUMENTATION_URL, DOMAIN, MANUFACTURER, NAME, SIGNAL_STATE
from .core.adapter import Shuttercontrol
from .core.awning import AWNING
from .core.blind import BLIND
from .core.js import device_name
from .core.types import State
from .hass_host import HassHost, async_remove_store
from .panel import (
    async_follow_language,
    async_get_version,
    async_register_panel,
    async_register_static_path,
    async_remove_panel,
)
from .settings import shutter_ids
from .states import is_deleted_area_state
from .websocket_api import async_register_commands

type ShuttercontrolConfigEntry = ConfigEntry[HassHost]

_PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.SENSOR,
    Platform.SWITCH,
]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

# device type -> model of the device, a shutter is the default
_MODELS = {AWNING: "Awning", BLIND: "Venetian blind"}


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up what lives as long as Home Assistant: the websocket commands and the files of the panel."""
    async_register_commands(hass)
    await async_register_static_path(hass)
    async_follow_language(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ShuttercontrolConfigEntry) -> bool:
    """Set up ShutterControl from a config entry."""
    entry.runtime_data = host = HassHost(hass, entry)
    await host.async_load()

    _update_devices(hass, entry, await async_get_version(hass))
    _remove_deleted_areas(hass, entry)
    await async_register_panel(hass)
    await hass.config_entries.async_forward_entry_setups(entry, _PLATFORMS)

    @callback
    def state_written(state_id: str, state: State | None) -> None:
        if state is None:
            _remove_entity(hass, state_id)

    entry.async_on_unload(async_dispatcher_connect(hass, SIGNAL_STATE, state_written))

    async def start(_hass: HomeAssistant) -> None:
        await host.async_start(Shuttercontrol)

    async def stop(_event: Event) -> None:
        await host.async_stop()

    entry.async_on_unload(hass.bus.async_listen(EVENT_HOMEASSISTANT_STOP, stop))
    # the core starts when all entities have their values
    entry.async_on_unload(async_at_started(hass, start))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ShuttercontrolConfigEntry) -> bool:
    """Unload a config entry."""
    if unload_ok := await hass.config_entries.async_unload_platforms(entry, _PLATFORMS):
        await entry.runtime_data.async_stop()
        if entry.disabled_by is not None:
            async_remove_panel(hass)
    return unload_ok


async def async_remove_entry(hass: HomeAssistant, entry: ShuttercontrolConfigEntry) -> None:
    """Clean up after the config entry was deleted."""
    async_remove_panel(hass)
    await async_remove_store(hass, entry.entry_id)


def unique_id(state_id: str) -> str:
    """Unique id of the entity of a state."""
    return f"{DOMAIN}_{state_id}"


@callback
def _remove_entity(hass: HomeAssistant, state_id: str) -> None:
    """Remove the entity of a deleted state."""
    registry = er.async_get(hass)
    for platform in _PLATFORMS:
        if entity_id := registry.async_get_entity_id(platform, DOMAIN, unique_id(state_id)):
            registry.async_remove(entity_id)


@callback
def _remove_deleted_areas(hass: HomeAssistant, entry: ShuttercontrolConfigEntry) -> None:
    """Remove the entities of own areas that are no longer configured."""
    registry = er.async_get(hass)
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        if is_deleted_area_state(entity.unique_id.removeprefix(f"{DOMAIN}_"), entry.runtime_data.config):
            registry.async_remove(entity.entity_id)


@callback
def _update_devices(hass: HomeAssistant, entry: ShuttercontrolConfigEntry, version: str) -> None:
    """Create the main device and one device per shutter.

    Devices of shutters that are no longer configured are removed, including their entities.
    """
    registry = dr.async_get(hass)
    main = registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, DOMAIN)},
        name=NAME,
        manufacturer=MANUFACTURER,
        model=NAME,
        sw_version=version,
        entry_type=DeviceEntryType.SERVICE,
        configuration_url=DOCUMENTATION_URL,
    )
    valid = {main.id}
    models = {
        device_name(row.get("shutterName") or row.get("name") or ""): _MODELS.get(row.get("deviceType"))
        for row in entry.options.get(CONF_EVENTS) or []
    }
    for device_id, name in shutter_ids(entry.options).items():
        device = registry.async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={(DOMAIN, f"shutter_{device_id}")},
            name=name,
            manufacturer=MANUFACTURER,
            model=models.get(device_id) or "Shutter",
        )
        registry.async_update_device(device.id, via_device_id=main.id)
        valid.add(device.id)
    for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
        if device.id not in valid:
            registry.async_remove_device(device.id)
