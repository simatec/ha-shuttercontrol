"""Reasons of a movement: stable keys, the runtime gives them to automations and translates them for the logbook."""

from __future__ import annotations

from typing import Final

SCHEDULE: Final = "schedule"  # areas, sunrise/sunset and golden hour
LIGHT_SENSOR: Final = "light_sensor"  # also the latest time for opening
ELEVATION: Final = "elevation"
INTERMEDIATE: Final = "intermediate_position"  # end of the intermediate position
LATE_CLOSING: Final = "late_closing"
SUN_START: Final = "sun_protection_start"
SUN_END: Final = "sun_protection_end"
HEAT: Final = "heat_protection"
WINDOW_OPEN: Final = "window_open"
WINDOW_CLOSED: Final = "window_closed"
VENTILATION: Final = "ventilation"
ALARM_WIND: Final = "alarm_wind"
ALARM_RAIN: Final = "alarm_rain"
ALARM_FROST: Final = "alarm_frost"
ALARM_FIRE: Final = "alarm_fire"
ALARM_END: Final = "alarm_end"
BUTTON: Final = "button"
CATCH_UP: Final = "catch_up"
PAUSE_END: Final = "pause_end"
SLEEP_END: Final = "sleep_end"
LOCK_END: Final = "lock_end"
MANUAL_END: Final = "manual_end"
# a person used the slider of the panel: not sent by the core, only used by the runtime
PANEL: Final = "panel"

# all reasons, e.g. for a complete list of translations
REASONS: Final = (
    SCHEDULE,
    LIGHT_SENSOR,
    ELEVATION,
    INTERMEDIATE,
    LATE_CLOSING,
    SUN_START,
    SUN_END,
    HEAT,
    WINDOW_OPEN,
    WINDOW_CLOSED,
    VENTILATION,
    ALARM_WIND,
    ALARM_RAIN,
    ALARM_FROST,
    ALARM_FIRE,
    ALARM_END,
    BUTTON,
    CATCH_UP,
    PAUSE_END,
    SLEEP_END,
    LOCK_END,
    MANUAL_END,
    PANEL,
)

# currentAction of an alarm -> reason of its drive
ALARM_REASONS: Final = {
    "wind1": ALARM_WIND,
    "wind2": ALARM_WIND,
    "rain": ALARM_RAIN,
    "frost": ALARM_FROST,
    "fire": ALARM_FIRE,
}
