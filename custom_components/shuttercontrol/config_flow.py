"""Config flow for the ShutterControl integration.

The complete configuration is made in the sidebar panel. The flows only offer a few general settings and never
touch the others, which are stored in the options of the same config entry.
"""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
)

from .const import CONF_PUBLIC_HOLIDAY_INVERT, CONF_PUBLIC_HOLIDAY_SOURCE, CONF_PUBLIC_HOLIDAYS, DOMAIN, NAME
from .core.js import norm
from .settings import stored_config

_HOLIDAY_DOMAINS = ("calendar", "binary_sensor", "input_boolean", "schedule", "switch")


def _holiday_schema(source: str = "") -> dict[vol.Marker, Any]:
    """Fields of the public holidays. An entity of another domain that was selected in the sidebar is accepted."""
    domains = list(dict.fromkeys([*_HOLIDAY_DOMAINS, *([source.split(".", 1)[0]] if source else [])]))
    return {
        vol.Optional(CONF_PUBLIC_HOLIDAY_SOURCE): EntitySelector(EntitySelectorConfig(domain=domains)),
        vol.Required(CONF_PUBLIC_HOLIDAY_INVERT, default=False): BooleanSelector(),
    }


def _number(minimum: float, maximum: float | None, step: float | str = 1, unit: str | None = None) -> NumberSelector:
    config = NumberSelectorConfig(min=minimum, step=step, mode=NumberSelectorMode.BOX)
    if maximum is not None:
        config["max"] = maximum
    if unit is not None:
        config["unit_of_measurement"] = unit
    return NumberSelector(config)


OPTIONS_SCHEMA = vol.Schema(
    {
        vol.Optional("latitude"): _number(-90, 90, "any", "°"),
        vol.Optional("longitude"): _number(-180, 180, "any", "°"),
        vol.Required("satIsWeek"): BooleanSelector(),
        vol.Required("blockManuMode"): BooleanSelector(),
        vol.Required("currentShutterState"): BooleanSelector(),
        # no upper limit, a value stored by the sidebar panel must never be refused
        vol.Required("currentShutterStateTime"): _number(0, None, "any", "s"),
        vol.Required("shutterStateRound"): _number(0.1, None, "any", "%"),
    }
)


def _apply(options: dict[str, Any], user_input: dict[str, Any]) -> dict[str, Any]:
    """Put the fields of a form into the complete configuration."""
    source = user_input.get(CONF_PUBLIC_HOLIDAY_SOURCE) or ""
    result = {**options, **user_input, CONF_PUBLIC_HOLIDAY_SOURCE: source}
    if source and source != options[CONF_PUBLIC_HOLIDAY_SOURCE]:
        result[CONF_PUBLIC_HOLIDAYS] = True
    return result


class ShuttercontrolFlowHandler(ConfigFlow, domain=DOMAIN):
    """Config flow for ShutterControl."""

    VERSION = 1
    # 2: permanent ids of the devices
    MINOR_VERSION = 2

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> ShuttercontrolOptionsFlow:
        """Return the options flow handler."""
        return ShuttercontrolOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Handle a flow initialized by the user."""
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()

        if user_input is not None:
            return self.async_create_entry(title=NAME, data={}, options=_apply(stored_config({}), user_input))
        return self.async_show_form(step_id="user", data_schema=vol.Schema(_holiday_schema()))


class ShuttercontrolOptionsFlow(OptionsFlowWithReload):
    """Options flow for ShutterControl (general settings)."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Manage the options."""
        options = stored_config(self.config_entry.options)
        if user_input is not None:
            for key in ("currentShutterStateTime", "shutterStateRound"):
                user_input[key] = norm(user_input[key])
            coordinates = {key: user_input.get(key, "") for key in ("latitude", "longitude")}
            return self.async_create_entry(data=_apply(options, {**user_input, **coordinates}))

        suggested = {key: value for key, value in options.items() if value != ""}
        schema = vol.Schema(_holiday_schema(options[CONF_PUBLIC_HOLIDAY_SOURCE])).extend(OPTIONS_SCHEMA.schema)
        return self.async_show_form(step_id="init", data_schema=self.add_suggested_values_to_schema(schema, suggested))
