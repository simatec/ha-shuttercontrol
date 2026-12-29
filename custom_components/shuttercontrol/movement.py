"""Movements of the devices: event with the reason, optionally an entry in the logbook of the cover.

The entry is a manual logbook entry and not the description of the event by a logbook platform: the logbook of a
single cover only shows events of the integration the cover belongs to, and manual entries.
"""

from __future__ import annotations

from typing import Any

from homeassistant.const import EVENT_LOGBOOK_ENTRY
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr

from .const import DOMAIN, EVENT_MOVED
from .core import reasons
from .core.js import js_str

# Text in the logbook for every reason: English, German. Other languages get the English one. The same texts belong to
# the attribute of the sensor, see strings.json.
REASONS: dict[str, tuple[str, str]] = {
    reasons.SCHEDULE: ("Schedule", "Zeitplan"),
    reasons.LIGHT_SENSOR: ("Light sensor", "Helligkeitssensor"),
    reasons.ELEVATION: ("Sun elevation", "Sonnenhöhe"),
    reasons.INTERMEDIATE: ("End of the intermediate position", "Ende der Zwischenposition"),
    reasons.LATE_CLOSING: ("Late closing", "Spätes Schließen"),
    reasons.SUN_START: ("Start of the sun protection", "Beginn des Sonnenschutzes"),
    reasons.SUN_END: ("End of the sun protection", "Ende des Sonnenschutzes"),
    reasons.HEAT: ("Heat protection", "Hitzeschutz"),
    reasons.WINDOW_OPEN: ("Window opened", "Fenster geöffnet"),
    reasons.WINDOW_CLOSED: ("Window closed", "Fenster geschlossen"),
    reasons.VENTILATION: ("Ventilation position", "Lüftungsposition"),
    reasons.ALARM_WIND: ("Wind alarm", "Windalarm"),
    reasons.ALARM_RAIN: ("Rain alarm", "Regenalarm"),
    reasons.ALARM_FROST: ("Frost alarm", "Frostalarm"),
    reasons.ALARM_FIRE: ("Fire alarm", "Feueralarm"),
    reasons.ALARM_END: ("End of the alarm", "Ende des Alarms"),
    reasons.BUTTON: ("Button", "Taste"),
    reasons.CATCH_UP: ("Missed drive made up for", "Verpasste Fahrt nachgeholt"),
    reasons.PAUSE_END: ("End of the pause", "Ende der Pause"),
    reasons.LOCK_END: ("The closing is not locked any more", "Das Schließen ist nicht mehr gesperrt"),
    reasons.SLEEP_END: ("Nobody is asleep any more", "Niemand schläft mehr"),
    reasons.MANUAL_END: ("End of the manual mode", "Ende des manuellen Modus"),
    reasons.PANEL: ("Operated in the panel", "Im Panel bedient"),
}


def logbook_message(language: str, reason: str, position: Any, tilt: Any = None, *, slats: bool = False) -> str:
    """Readable text of a movement."""
    german = language.split("-")[0].lower() == "de"
    # an unknown reason is still readable
    text = REASONS[reason][german] if reason in REASONS else reason.replace("_", " ")
    message = f"{'fährt auf' if german else 'moves to'} {js_str(position)} %"
    if tilt is not None:
        label = ("Lamellen" if german else "slats") if slats else "Neigung" if german else "tilt"
        message += f", {label} {js_str(tilt)} %"
    return f"{message} ({text})"


@callback
def async_report_movement(
    hass: HomeAssistant,
    *,
    entry_id: str,
    entity_id: str,
    name: str,
    device: str,
    position: Any,
    tilt: Any,
    reason: str,
    action: Any,
    logbook: bool,
    slats: bool = False,
) -> None:
    """Fire the event of a movement and write the entry in the logbook."""
    data = {"entity_id": entity_id, "name": name, "position": position, "reason": reason, "action": action}
    # async_get_device() is deprecated and its successor does not exist in the oldest supported version
    identifier = (DOMAIN, f"shutter_{device}")
    for found in dr.async_entries_for_config_entry(dr.async_get(hass), entry_id):
        if identifier in found.identifiers:
            data["device_id"] = found.id
    if tilt is not None:
        data["tilt"] = tilt
    hass.bus.async_fire(EVENT_MOVED, data)
    if logbook:
        hass.bus.async_fire(
            EVENT_LOGBOOK_ENTRY,
            {
                "name": name,
                "message": logbook_message(hass.config.language, reason, position, tilt, slats=slats),
                "domain": DOMAIN,
                "entity_id": entity_id,
            },
        )
