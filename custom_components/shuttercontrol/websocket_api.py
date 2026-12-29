"""Websocket commands of the sidebar panel."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import (
    CONF_EVENTS,
    CONF_LAST_AREA,
    DEFAULT_CONFIG,
    DOMAIN,
    SHUTTER_PAUSE,
    SHUTTER_SWITCHES,
    SIGNAL_HOLDS,
    SIGNAL_RUNTIME,
    SIGNAL_STATE,
)
from .core.awning import active_alarm, extends_upwards, retracted_level
from .core.host import LEVEL_TOLERANCE
from .core.js import is_finite, is_nan, norm
from .core.types import State
from .foreign import is_cover
from .hass_host import HassHost
from .panel import async_get_version
from .settings import InvalidConfig, last_area, stored_config, validate_config
from .states import control_buttons, control_switches
from .tilt import tilt_axis

ERR_INVALID_CONFIG = "invalid_config"
ERR_NOT_LOADED = "not_loaded"
ERR_ALARM = "alarm"


@callback
def async_register_commands(hass: HomeAssistant) -> None:
    """Register all commands."""
    websocket_api.async_register_command(hass, ws_config_get)
    websocket_api.async_register_command(hass, ws_config_save)
    websocket_api.async_register_command(hass, ws_states_subscribe)
    websocket_api.async_register_command(hass, ws_state_set)
    websocket_api.async_register_command(hass, ws_drive)
    websocket_api.async_register_command(hass, ws_tilt)
    websocket_api.async_register_command(hass, ws_stop)


def _get_host(hass: HomeAssistant) -> HassHost | None:
    """Return the host of the loaded config entry."""
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is ConfigEntryState.LOADED:
            return entry.runtime_data
    return None


def _state_to_json(state: State) -> dict[str, Any]:
    return {"val": None if is_nan(state.val) else state.val, "ack": state.ack, "ts": state.ts, "lc": state.lc}


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/config/get"})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_config_get(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Return the complete configuration."""
    entries = hass.config_entries.async_entries(DOMAIN)
    if not entries:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "ShutterControl is not set up")
        return
    connection.send_result(
        msg["id"],
        {
            "config": stored_config(entries[0].options),
            "defaults": DEFAULT_CONFIG,
            "entry_id": entries[0].entry_id,
            "version": await async_get_version(hass),
        },
    )


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/config/save", vol.Required("config"): dict})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_config_save(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Check and store the configuration, then restart the core with it."""
    entries = hass.config_entries.async_entries(DOMAIN)
    if not entries:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "ShutterControl is not set up")
        return
    entry = entries[0]
    try:
        # settings the panel does not know are kept
        config = validate_config({**entry.options, **msg["config"]}, entry.options)
        # an import may bring a lower number
        config[CONF_LAST_AREA] = max(config[CONF_LAST_AREA], last_area(entry.options))
    except InvalidConfig as err:
        connection.send_error(msg["id"], ERR_INVALID_CONFIG, str(err))
        return
    hass.config_entries.async_update_entry(entry, options=config)
    if entry.disabled_by is None:
        await hass.config_entries.async_reload(entry.entry_id)
    connection.send_result(msg["id"], {"success": True})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/states/subscribe"})
@websocket_api.require_admin
@callback
def ws_states_subscribe(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Send all own states and every change. The subscription survives a reload of the config entry.

    `paused` (all devices) and `held` (by device name) tell what holds the automatic, also by entities that are not
    available. Both are complete whenever they are sent: at first, after a (re)start and with every change of them.
    """

    @callback
    def send(data: dict[str, Any]) -> None:
        connection.send_message(websocket_api.event_message(msg["id"], data))

    def holds(host: HassHost | None) -> dict[str, Any]:
        return {"paused": False, "held": {}} if host is None else host.holds()

    @callback
    def holds_changed() -> None:
        send({"states": {}, **holds(_current_host(hass))})

    @callback
    def send_all() -> None:
        host = _current_host(hass)
        states = {} if host is None else host.states
        send(
            {
                "states": {state_id: _state_to_json(state) for state_id, state in states.items()},
                "running": host is not None and host.running,
                **holds(host),
            }
        )

    @callback
    def state_written(state_id: str, state: State | None) -> None:
        if state is None:
            send({"states": {}, "removed": [state_id]})
        else:
            send({"states": {state_id: _state_to_json(state)}})

    unsubs = (
        async_dispatcher_connect(hass, SIGNAL_RUNTIME, send_all),
        async_dispatcher_connect(hass, SIGNAL_STATE, state_written),
        async_dispatcher_connect(hass, SIGNAL_HOLDS, holds_changed),
    )

    @callback
    def unsubscribe() -> None:
        for unsub in unsubs:
            unsub()

    connection.subscriptions[msg["id"]] = unsubscribe
    connection.send_result(msg["id"])
    send_all()


def _current_host(hass: HomeAssistant) -> HassHost | None:
    """Return the host, also while its config entry is being set up or unloaded."""
    for entry in hass.config_entries.async_entries(DOMAIN):
        if isinstance(host := getattr(entry, "runtime_data", None), HassHost):
            return host
    return None


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/state/set",
        # "id" is the number of the websocket message
        vol.Required("state_id"): str,
        vol.Required("val"): object,
    }
)
@websocket_api.require_admin
@callback
def ws_state_set(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Send a command: press a button or change a switch."""
    if (host := _get_host(hass)) is None:
        connection.send_error(msg["id"], ERR_NOT_LOADED, "ShutterControl is not running")
        return
    state_id, val = msg["state_id"], msg["val"]
    group, _, name = state_id.partition(".")
    channel, _, shutter = name.partition(".")
    writable = (group == "control" and name in (*control_buttons(host.config), *control_switches(host.config))) or (
        group == "shutters" and channel in (*SHUTTER_SWITCHES, SHUTTER_PAUSE) and shutter and state_id in host.states
    )
    if not writable:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, f"{state_id} cannot be written")
        return
    if not isinstance(val, bool):
        connection.send_error(msg["id"], websocket_api.ERR_INVALID_FORMAT, "val: true or false is expected")
        return
    host.async_user_command(state_id, val)
    connection.send_result(msg["id"], {"success": True})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/drive",
        vol.Required("name"): cv.entity_id,
        vol.Required("level"): vol.Coerce(float),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_drive(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Drive a shutter directly. For the core this is a manual drive."""
    if (host := _get_host(hass)) is None:
        connection.send_error(msg["id"], ERR_NOT_LOADED, "ShutterControl is not running")
        return
    name, level = msg["name"], msg["level"]
    if name not in {row["name"] for row in host.config[CONF_EVENTS]}:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, f"{name} is not controlled by ShutterControl")
        return
    if not is_finite(level):
        connection.send_error(msg["id"], websocket_api.ERR_INVALID_FORMAT, "level: a number is expected")
        return
    alarm = None
    if (row := host.awning(name)) is not None and (alarm := await active_alarm(host, row)) is not None:
        retracted = retracted_level(row)
        extended = level - retracted if extends_upwards(row) else retracted - level
        if extended > LEVEL_TOLERANCE:
            connection.send_error(msg["id"], ERR_ALARM, _alarm_text(alarm))
            return
        level = retracted
    host.async_user_drive(name, norm(level), alarm)
    connection.send_result(msg["id"], {"success": True})


def _alarm_text(alarm: str) -> str:
    return f"The awning stays retracted, there is an alarm ({alarm})"


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/tilt",
        vol.Required("name"): cv.entity_id,
        vol.Required("tilt"): vol.Coerce(float),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_tilt(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Tilt an awning or the slats of a blind. While it travels, the tilt follows at the end."""
    if (host := _get_host(hass)) is None:
        connection.send_error(msg["id"], ERR_NOT_LOADED, "ShutterControl is not running")
        return
    name, tilt = msg["name"], msg["tilt"]
    awning = host.awning(name)
    if (row := awning or host.blind(name)) is None or tilt_axis(hass, row) is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, f"{name} is no device that can be tilted")
        return
    if not is_finite(tilt):
        connection.send_error(msg["id"], websocket_api.ERR_INVALID_FORMAT, "tilt: a number is expected")
        return
    if awning is not None and (alarm := await active_alarm(host, awning)) is not None:
        connection.send_error(msg["id"], ERR_ALARM, _alarm_text(alarm))
        return
    host.async_user_tilt(row, norm(tilt))
    connection.send_result(msg["id"], {"success": True})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/stop", vol.Required("name"): cv.entity_id})
@websocket_api.require_admin
@callback
def ws_stop(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Stop an awning or a blind, also the rest of its sequence."""
    if (host := _get_host(hass)) is None:
        connection.send_error(msg["id"], ERR_NOT_LOADED, "ShutterControl is not running")
        return
    name = msg["name"]
    if (host.awning(name) or host.blind(name)) is None or not is_cover(name):
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, f"{name} is no device that can be stopped")
        return
    host.async_user_stop(name)
    connection.send_result(msg["id"], {"success": True})
