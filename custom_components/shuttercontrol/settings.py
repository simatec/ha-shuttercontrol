"""Reading, checking and storing the configuration (the `native` section of the original adapter)."""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
import re
from typing import Any

from homeassistant.core import valid_entity_id

from .const import (
    CONF_EVENTS,
    DEFAULT_CONFIG,
    DEFAULT_SHUTTER,
    LEVEL_DOMAINS,
    RUNTIME_FIELDS,
    SHUTTER_ENTITY_FIELDS,
)
from .core.js import device_name, is_enabled, is_nan, js_str, to_number
from .core.types import AdapterConfig, ShutterSettings

_TIME = re.compile(r"^(\d{1,2}):(\d{2})(?::\d{2})?$")
_DATE = re.compile(r"^(\d{2})\.(\d{2})\.?$")

_TIME_FIELDS = tuple(
    key for key, value in DEFAULT_CONFIG.items() if isinstance(value, str) and re.fullmatch(r"\d{2}:\d{2}", value)
)
_DATE_FIELDS = ("SummerStart", "SummerEnd", "XMasStart", "XMasEnd")
_BOOL_FIELDS = tuple(key for key, value in DEFAULT_CONFIG.items() if isinstance(value, bool))
_NUMBER_FIELDS = tuple(
    key for key, value in DEFAULT_CONFIG.items() if isinstance(value, int) and not isinstance(value, bool)
)
_ENTITY_FIELDS = (
    "publicHolInstance",
    "publicHolInstanceTomorrow",
    "schoolfreeInstance",
    "schoolfreeInstanceTomorrow",
    "HolidayDP",
    "schoolfreeDP",
    "triggerAutoLiving",
    "triggerAutoSleep",
    "triggerAutoChildren",
    "lightsensorUpDown",
    "alarmWind1",
    "alarmWind2",
    "alarmRain",
    "alarmFrost",
    "alarmFire",
)
_CHOICES = {
    "livingAutomatic": ("livingTime", "livingSunriseSunset", "livingGoldenHour"),
    "sleepAutomatic": ("sleepTime", "sleepSunriseSunset", "sleepGoldenHour"),
    "childrenAutomatic": ("childrenTime", "childrenSunriseSunset", "childrenGoldenHour"),
}

_ROW_NUMBERS = (
    *(key for key, value in DEFAULT_SHUTTER.items() if isinstance(value, str) and value.isdigit()),
    "lightValueDown",
    "lightValueUp",
)
_ROW_LEVELS = (
    "heightUp",
    "heightDown",
    "heightDownSun",
    "triggerDrive",
    "triggerDriveTildet",
    "XmasLevel",
    "betweenPositionLevel",
)
_ROW_FLAGS = tuple(key for key, value in DEFAULT_SHUTTER.items() if isinstance(value, bool))


class InvalidConfig(ValueError):
    """The configuration cannot be used; the text is shown to the user."""


def strip_runtime_fields(row: Mapping[str, Any]) -> dict[str, Any]:
    """Return a copy of a shutter row without the fields the running core stores in it."""
    return {key: deepcopy(value) for key, value in row.items() if key not in RUNTIME_FIELDS}


def stored_config(options: Mapping[str, Any]) -> dict[str, Any]:
    """Complete configuration as plain dict: stored options on top of the defaults, no runtime fields."""
    config = {**deepcopy(DEFAULT_CONFIG), **{k: deepcopy(v) for k, v in options.items() if k != CONF_EVENTS}}
    config[CONF_EVENTS] = [strip_runtime_fields(row) for row in options.get(CONF_EVENTS) or []]
    return config


def runtime_config(options: Mapping[str, Any]) -> AdapterConfig:
    """Private copy of the configuration for the core, which changes the shutter rows while it is running."""
    config = AdapterConfig(stored_config(options))
    config[CONF_EVENTS] = [
        ShutterSettings({**dict.fromkeys(SHUTTER_ENTITY_FIELDS, ""), "enabled": True, **row})
        for row in config[CONF_EVENTS]
    ]
    return config


def shutter_ids(options: Mapping[str, Any]) -> dict[str, str]:
    """Shutter name by device name, the last part of the state ids of a shutter."""
    result: dict[str, str] = {}
    for row in options.get(CONF_EVENTS) or []:
        # the core uses the id of the level when a shutter has no name
        name = row.get("shutterName") or row.get("name")
        if name:
            result.setdefault(device_name(name), str(name))
    return result


def _number(value: Any) -> int | float | None:
    if isinstance(value, bool) or value is None or (isinstance(value, str) and not value.strip()):
        return None
    number = to_number(value.replace(",", ".") if isinstance(value, str) else value)
    return None if is_nan(number) or number in (float("inf"), float("-inf")) else number


def _flag(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    return {"true": True, "false": False}.get(value) if isinstance(value, str) else None


def validate_config(raw: Any) -> dict[str, Any]:
    """Check a configuration from the panel and return the version to be stored.

    Values that only differ in their notation ("5:00", "true", "12,5") are converted. Raises InvalidConfig
    with all problems found.
    """
    if not isinstance(raw, Mapping):
        raise InvalidConfig("The configuration is not an object")
    rows = raw.get(CONF_EVENTS, [])
    if rows is None:
        rows = []
    if not isinstance(rows, list) or not all(isinstance(row, Mapping) for row in rows):
        raise InvalidConfig("events: a list of shutters is expected")

    config = stored_config(raw)
    errors: list[str] = []

    for key in _BOOL_FIELDS:
        if (flag := _flag(config[key])) is None:
            errors.append(f"{key}: true or false is expected")
        else:
            config[key] = flag
    for key in _NUMBER_FIELDS:
        if (number := _number(config[key])) is None:
            errors.append(f"{key}: a number is expected")
            continue
        config[key] = number
        if key.startswith("alarm") and number < 0:
            # not limited to 100: number entities may have another range, e.g. 0-255
            errors.append(f"{key}: a position of at least 0 is expected")
        elif key.startswith("sunMonth") and not 1 <= number <= 12:
            errors.append(f"{key}: a month between 1 and 12 is expected")
        elif key == "shutterStateRound" and number <= 0:
            errors.append(f"{key}: a number greater than 0 is expected")
        elif key.startswith(("driveDelay", "noGoTime", "currentShutterStateTime")) and number < 0:
            errors.append(f"{key}: the time must not be negative")
    for key in _TIME_FIELDS:
        match = _TIME.match(str(config[key]).strip())
        if not match or int(match[1]) > 23 or int(match[2]) > 59:
            errors.append(f"{key}: a time as HH:MM is expected")
        else:
            # the times are compared as text, so the leading zero is needed
            config[key] = f"{int(match[1]):02d}:{match[2]}"
    for key in _DATE_FIELDS:
        text = str(config[key]).strip()
        match = _DATE.match(text)
        if not match or not 1 <= int(match[1]) <= 31 or not 1 <= int(match[2]) <= 12:
            errors.append(f"{key}: a date as DD.MM. is expected")
        else:
            config[key] = text
    for key, limit in (("latitude", 90), ("longitude", 180)):
        if config[key] is None or str(config[key]).strip() == "":
            config[key] = ""
        elif (number := _number(config[key])) is None or abs(number) > limit:
            errors.append(f"{key}: a number between -{limit} and {limit} is expected")
        else:
            config[key] = number
    for key in _ENTITY_FIELDS:
        config[key] = str(config[key] or "").strip()
        if config[key] and not valid_entity_id(config[key]):
            errors.append(f"{key}: '{config[key]}' is no entity id")
    for key, choices in _CHOICES.items():
        if config[key] not in choices:
            errors.append(f"{key}: one of {', '.join(choices)} is expected")

    names: dict[str, str] = {}
    for index, row in enumerate(config[CONF_EVENTS], start=1):
        _validate_shutter(row, index, names, errors)

    if errors:
        raise InvalidConfig("; ".join(errors))
    return config


def _validate_shutter(row: dict[str, Any], index: int, names: dict[str, str], errors: list[str]) -> None:
    """Check one shutter and convert its values in place."""
    name = row.get("shutterName")
    name = name.strip() if isinstance(name, str) else ""
    label = f"Shutter {index}" + (f" ({name})" if name else "")
    row["shutterName"] = name
    if not name:
        errors.append(f"{label}: the name is missing")
    else:
        device = device_name(name)
        if device in names:
            errors.append(f"{label}: the name is not unique, it is too similar to '{names[device]}'")
        names.setdefault(device, name)

    if (enabled := _flag(row.get("enabled", True))) is None:
        errors.append(f"{label}: enabled: true or false is expected")
    else:
        row["enabled"] = enabled

    for key in SHUTTER_ENTITY_FIELDS:
        row[key] = str(row.get(key) or "").strip()
        if row[key] and not valid_entity_id(row[key]):
            errors.append(f"{label}: {key}: '{row[key]}' is no entity id")
        elif key == "name" and row[key] and row[key].split(".", 1)[0] not in LEVEL_DOMAINS:
            errors.append(f"{label}: '{row[key]}' cannot be driven, use a cover, number or input_number entity")
    if not row["name"] and is_enabled(row):
        errors.append(f"{label}: the entity of the shutter is missing")

    for key in _ROW_FLAGS:
        if (value := row.get(key)) is None:
            continue
        if (flag := _flag(value)) is None:
            errors.append(f"{label}: {key}: true or false is expected")
        else:
            row[key] = flag
    for key in _ROW_NUMBERS:
        value = row.get(key)
        if value is None:
            continue
        if isinstance(value, str) and not value.strip():
            row[key] = ""  # empty: the core uses its default value
            continue
        if (number := _number(value)) is None:
            errors.append(f"{label}: {key}: a number is expected")
            continue
        row[key] = js_str(number)
        if key not in _ROW_LEVELS:
            continue
        if row["name"].startswith("cover."):
            if not 0 <= number <= 100:
                errors.append(f"{label}: {key}: a position between 0 and 100 is expected")
        elif number < 0:
            errors.append(f"{label}: {key}: a position of at least 0 is expected")
