"""Sidebar panel of the integration."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant, callback
from homeassistant.loader import async_get_integration

from .const import DOMAIN, NAME, PANEL_ELEMENT, PANEL_ICON, PANEL_URL, STATIC_URL

FRONTEND_PATH = Path(__file__).parent / "frontend"


async def async_get_version(hass: HomeAssistant) -> str:
    """Return the version of the integration."""
    return str((await async_get_integration(hass, DOMAIN)).version)


async def async_register_static_path(hass: HomeAssistant) -> None:
    """Serve the files of the panel. The version is part of the path, so an update is never cached."""
    version = await async_get_version(hass)
    await hass.http.async_register_static_paths(
        [StaticPathConfig(f"{STATIC_URL}/{version}", str(FRONTEND_PATH), cache_headers=True)]
    )


async def async_register_panel(hass: HomeAssistant) -> None:
    """Show the panel in the sidebar. It stays there while the entry is reloaded."""
    if PANEL_URL in hass.data.get(frontend.DATA_PANELS, {}):
        return
    version = await async_get_version(hass)
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL,
        webcomponent_name=PANEL_ELEMENT,
        sidebar_title=NAME,
        sidebar_icon=PANEL_ICON,
        module_url=f"{STATIC_URL}/{version}/{PANEL_ELEMENT}.js",
        embed_iframe=False,
        require_admin=True,
        config={"version": version},
    )


@callback
def async_remove_panel(hass: HomeAssistant) -> None:
    """Remove the panel from the sidebar."""
    frontend.async_remove_panel(hass, PANEL_URL, warn_if_unknown=False)
