"""Sidebar panel of the integration."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import EVENT_CORE_CONFIG_UPDATE
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.loader import async_get_integration

from .const import DOMAIN, PANEL_ELEMENT, PANEL_ICON, PANEL_URL, STATIC_URL

FRONTEND_PATH = Path(__file__).parent / "frontend"

# Home Assistant shows the title of a custom panel as it is, so it is chosen by the language of the system.
# The panel itself uses the language of the user, with the same texts ("Shutter control" in frontend/i18n).
SIDEBAR_TITLES = {
    "de": "Rollladensteuerung",
    "en": "Shutter control",
    "es": "Control de persianas",
    "fr": "Commande des volets",
    "it": "Controllo tapparelle",
    "nl": "Rolluikbediening",
    "pl": "Sterowanie roletami",
    "pt": "Controlo de persianas",
    "ru": "Управление рольставнями",
    "uk": "Керування ролетами",
    "zh": "卷帘控制",
}


def sidebar_title(language: str) -> str:
    """Title of the panel in the sidebar, e.g. for "de" or "pt-BR"."""
    return SIDEBAR_TITLES.get(language.split("-", maxsplit=1)[0].lower(), SIDEBAR_TITLES["en"])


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
    title = sidebar_title(hass.config.language)
    panel = hass.data.get(frontend.DATA_PANELS, {}).get(PANEL_URL)
    if panel is not None:
        if panel.sidebar_title == title:
            return
        async_remove_panel(hass)
    version = await async_get_version(hass)
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL,
        webcomponent_name=PANEL_ELEMENT,
        sidebar_title=title,
        sidebar_icon=PANEL_ICON,
        module_url=f"{STATIC_URL}/{version}/{PANEL_ELEMENT}.js",
        embed_iframe=False,
        require_admin=True,
        config={"version": version},
    )


@callback
def async_follow_language(hass: HomeAssistant) -> CALLBACK_TYPE:
    """Translate the title anew when the language of the system changes."""

    async def config_updated(event: Event) -> None:
        if "language" in event.data and PANEL_URL in hass.data.get(frontend.DATA_PANELS, {}):
            await async_register_panel(hass)

    return hass.bus.async_listen(EVENT_CORE_CONFIG_UPDATE, config_updated)


@callback
def async_remove_panel(hass: HomeAssistant) -> None:
    """Remove the panel from the sidebar."""
    frontend.async_remove_panel(hass, PANEL_URL, warn_if_unknown=False)
