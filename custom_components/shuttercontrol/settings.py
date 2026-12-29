"""Reading, checking and storing the configuration."""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
import math
import re
from typing import Any

from homeassistant.core import valid_entity_id

from .const import (
    CONF_AREAS,
    CONF_EVENTS,
    CONF_LAST_AREA,
    CONF_LAST_DEVICE,
    CONTACT_FIELDS,
    CONTACT_STATE_FIELDS,
    DEFAULT_AREA,
    DEFAULT_CONFIG,
    DEFAULT_SHUTTER,
    DEVICE_TYPES,
    DOWN_TYPES,
    LEVEL_DOMAINS,
    MAX_AREA_NAME,
    MAX_AREAS,
    MAX_ICON,
    RUNTIME_FIELDS,
    SHUTTER_ENTITY_FIELDS,
    UP_TYPES,
)
from .contacts import WindowContact
from .core.areas import AREA_ID, BASE_AREAS, BASE_TOKENS, expand_areas, own_areas
from .core.js import device_name, is_enabled, is_nan, js_str, to_number
from .core.types import AdapterConfig, ShutterSettings
from .foreign import contact_value

_TIME = re.compile(r"^(\d{1,2}):(\d{2})(?::\d{2})?$")
_ICON = re.compile(r"[\w-]+:[\w-]+", re.ASCII)
_DEVICE_ID = re.compile(r"device[1-9]\d{0,8}")
_DATE = re.compile(r"^(\d{2})\.(\d{2})\.?$")

_TIME_FIELDS = tuple(
    key for key, value in DEFAULT_CONFIG.items() if isinstance(value, str) and re.fullmatch(r"\d{2}:\d{2}", value)
)
# times that may be empty
_OPTIONAL_TIME_FIELDS = (
    "lightsensorUpMax",
    *(f"{week}_shutterDown{token}Min" for week in ("W", "WE") for token in BASE_TOKENS),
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
    *(f"triggerAuto{token}" for token in BASE_TOKENS),
    "lightsensorUpDown",
    "alarmWind1",
    "alarmWind2",
    "alarmRain",
    "alarmFrost",
    "alarmFire",
    "pauseEntity",
)
_AUTOMATICS = ("Time", "SunriseSunset", "GoldenHour", "SunProtect")
_CHOICES = {f"{area}Automatic": tuple(f"{area}{mode}" for mode in _AUTOMATICS) for area in BASE_AREAS}
_AREA_TIMES = tuple(key for key, value in DEFAULT_AREA.items() if "_shutter" in key and value)
_AREA_OPTIONAL_TIMES = tuple(key for key, value in DEFAULT_AREA.items() if "_shutter" in key and not value)

_ROW_NUMBERS = (
    *(key for key, value in DEFAULT_SHUTTER.items() if isinstance(value, str) and value.isdigit()),
    "lightValueDown",
    "lightValueUp",
    "awningRetracted",
    "awningTiltUp",
    "awningTiltDown",
    "awningTiltSun",
    "blindTiltUp",
    "blindTiltVent",
    "sunElevationMin",
    "sunElevationMax",
)
# smallest and largest value of a number, and what is expected
_ROW_LIMITS = {
    "tolerance": (0, 100, "a tolerance between 0 and 100 is expected"),
    "sunElevationMin": (-90, 90, "an elevation between -90 and 90 is expected"),
    "sunElevationMax": (-90, 90, "an elevation between -90 and 90 is expected"),
    "sunProtectStartDely": (0, math.inf, "the time must not be negative"),
    "manualEnd": (0, math.inf, "the time must not be negative"),
}
_ROW_LEVELS = (
    "heightUp",
    "heightDown",
    "heightDownSun",
    "triggerDrive",
    "triggerDriveTildet",
    "XmasLevel",
    "betweenPositionLevel",
    "awningRetracted",
)
# setting with a tilt -> setting with the entity it belongs to
_ROW_TILTS = {
    **dict.fromkeys(("awningTiltMiddle", "awningTiltUp", "awningTiltDown", "awningTiltSun"), "awningTiltEntity"),
    **dict.fromkeys(("blindTiltDown", "blindTiltUp", "blindTiltSun", "blindTiltVent"), "blindTiltEntity"),
}
# entity of the tilt -> type of the device it is used for
_TILT_ENTITIES = {"awningTiltEntity": "awning", "blindTiltEntity": "blind"}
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
    config[CONF_AREAS] = [{**DEFAULT_AREA, **area} for area in config[CONF_AREAS] or []]
    return config


def runtime_config(options: Mapping[str, Any]) -> AdapterConfig:
    """Private copy of the configuration for the core, which changes the shutter rows while it is running."""
    config = AdapterConfig(stored_config(options))
    config[CONF_EVENTS] = [
        ShutterSettings({**dict.fromkeys(SHUTTER_ENTITY_FIELDS, ""), "enabled": True, **row})
        for row in config[CONF_EVENTS]
    ]
    for row in config[CONF_EVENTS]:
        for key in CONTACT_STATE_FIELDS:
            if (state := row.get(key)) not in (None, ""):
                row[key] = contact_value(row["triggerID"], state)
        if (contact := WindowContact.from_row(row)) is not None:
            # the core sees one contact with three states
            row["triggerID"] = contact.contact_id
            row["triggerState"], row["triggerStateTilted"] = contact.CLOSED, contact.TILTED
    expand_areas(config)
    return config


def restore_contact_states(
    rows: list[dict[str, Any]], stored: list[Mapping[str, Any]] | None
) -> list[dict[str, Any]]:
    """Put the configured window contacts and their states back into rows of the core, see runtime_config()."""
    for row, original in zip(rows, stored or [], strict=False):
        for key in CONTACT_FIELDS:
            row.pop(key, None)
            if key in original:
                row[key] = original[key]
    return rows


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


def _time(value: Any) -> str | None:
    """Time as HH:MM. The times are compared as text, so the leading zero is needed."""
    match = _TIME.match(str(value).strip())
    if not match or int(match[1]) > 23 or int(match[2]) > 59:
        return None
    return f"{int(match[1]):02d}:{match[2]}"


def _optional_time(value: Any) -> str | None:
    """Time as HH:MM or an empty text."""
    return "" if value is None or not str(value).strip() else _time(value)


def row_name(row: Mapping[str, Any]) -> str:
    """Last part of the state ids of a shutter. The core uses the id of the level when a shutter has no name."""
    return device_name(row.get("shutterName") or row.get("name") or "")


def device_ids(options: Mapping[str, Any]) -> dict[str, str]:
    """Permanent id of the shutters by device name, see assign_device_ids()."""
    result: dict[str, str] = {}
    for row in options.get(CONF_EVENTS) or []:
        if (name := row_name(row)) and row.get("id"):
            result.setdefault(name, row["id"])
    return result


def assign_device_ids(config: dict[str, Any], previous: Mapping[str, Any] | None = None) -> None:
    """Give every shutter without an id its permanent id, in place.

    The device and the entities in Home Assistant belong to this id, so the name and the entity can be changed. Without
    an id (an import, an old panel in the cache of a browser) a shutter with the name of a stored one is this one.
    The id of a deleted shutter is never given to another one.
    """
    rows, before = config[CONF_EVENTS], previous or {}
    numbers = [int(_number(options.get(CONF_LAST_DEVICE)) or 0) for options in (config, before)]
    used: set[str] = set()
    for row in rows:
        row_id = row.get("id")
        row["id"] = row_id if isinstance(row_id, str) and _DEVICE_ID.fullmatch(row_id) and row_id not in used else ""
        used.add(row["id"])
    known = device_ids(before)
    numbers += [int(row_id.removeprefix("device")) for row_id in (*used, *known.values()) if row_id]
    last = max(numbers)
    for row in rows:
        if row["id"]:
            continue
        row_id = known.get(row_name(row), "")
        if not row_id or row_id in used:
            last += 1
            row_id = f"device{last}"
        row["id"] = row_id
        used.add(row_id)
    config[CONF_LAST_DEVICE] = last


def last_area(options: Mapping[str, Any]) -> int:
    """Highest number an own area has or had. It is never given to another area."""
    ids = [str(area.get("id")) for area in options.get(CONF_AREAS) or []]
    used = [int(area_id.removeprefix("area")) for area_id in ids if AREA_ID.fullmatch(area_id)]
    return max(int(_number(options.get(CONF_LAST_AREA)) or 0), *used, 0)


def validate_config(raw: Any, previous: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Check a configuration from the panel and return the version to be stored.

    Values that only differ in their notation ("5:00", "true", "12,5") are converted. Raises InvalidConfig
    with all problems found. `previous` is the stored configuration.
    """
    if not isinstance(raw, Mapping):
        raise InvalidConfig("The configuration is not an object")
    rows = raw.get(CONF_EVENTS, [])
    if rows is None:
        rows = []
    if not isinstance(rows, list) or not all(isinstance(row, Mapping) for row in rows):
        raise InvalidConfig("events: a list of devices is expected")

    areas = raw.get(CONF_AREAS)
    if areas is not None and not (isinstance(areas, list) and all(isinstance(area, Mapping) for area in areas)):
        raise InvalidConfig("areas: a list of areas is expected")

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
        if (time := _time(config[key])) is None:
            errors.append(f"{key}: a time as HH:MM is expected")
        else:
            config[key] = time
    for key in _OPTIONAL_TIME_FIELDS:
        if (time := _optional_time(config[key])) is None:
            errors.append(f"{key}: a time as HH:MM or nothing is expected")
        else:
            config[key] = time
    # wrong times are reported above
    earliest, limit = _time(config["lightsensorUpTime"]), _time(config["lightsensorUpMax"])
    if earliest and limit and limit <= earliest:
        errors.append("lightsensorUpMax: the time has to be later than lightsensorUpTime")
    for token in BASE_TOKENS:
        for week in ("W", "WE"):
            _check_earliest(config, f"{week}_shutterDown{token}", "", errors)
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

    _validate_areas(config, errors)
    area_ids = (*BASE_AREAS, *own_areas(config))
    areas = {key for area in area_ids for key in (area, f"{area}-auto")}

    names: dict[str, str] = {}
    for index, row in enumerate(config[CONF_EVENTS], start=1):
        _validate_shutter(row, index, names, errors)
        for key, types in (("typeUp", UP_TYPES), ("typeDown", DOWN_TYPES)):
            # an empty value: the core uses its default value
            if row.get(key) and str(row[key]) not in areas.union(types):
                errors.append(f"Device {index} ({row['shutterName']}): {key}: '{row[key]}' does not exist")
        row["area"] = str(row.get("area") or "").strip()
        if row["area"] and row["area"] not in area_ids:
            errors.append(f"Device {index} ({row['shutterName']}): area: '{row['area']}' does not exist")

    if errors:
        raise InvalidConfig("; ".join(errors))
    config[CONF_LAST_AREA] = last_area(config)
    assign_device_ids(config, previous)
    return config


def _check_earliest(settings: Mapping[str, Any], latest: str, label: str, errors: list[str]) -> None:
    """The earliest closing must not be later than the latest one. Wrong times are reported elsewhere."""
    earliest, limit = _time(settings[f"{latest}Min"]), _time(settings[latest])
    if earliest and limit and earliest > limit:
        errors.append(f"{label}{latest}Min: the earliest closing {earliest} is later than the latest closing {limit}")


def _validate_areas(config: dict[str, Any], errors: list[str]) -> None:
    """Check the names and icons of the base areas and the own areas and convert their values in place."""
    used: set[str] = set()

    def check_name(value: Any, label: str) -> str:
        name = value.strip() if isinstance(value, str) else ""
        if len(name) > MAX_AREA_NAME:
            errors.append(f"{label}: the name is longer than {MAX_AREA_NAME} characters")
        if name and name.lower() in used:
            errors.append(f"{label}: the name '{name}' is not unique")
        used.add(name.lower())
        return name

    def check_icon(value: Any, label: str) -> str:
        icon = value.strip() if isinstance(value, str) else ""
        if icon and (len(icon) > MAX_ICON or not _ICON.fullmatch(icon)):
            errors.append(f"{label}: an icon like mdi:sofa is expected")
        return icon

    for token in BASE_TOKENS:
        config[f"name{token}"] = check_name(config[f"name{token}"], f"name{token}")
        config[f"icon{token}"] = check_icon(config[f"icon{token}"], f"icon{token}")

    if len(config[CONF_AREAS]) > MAX_AREAS:
        errors.append(f"areas: more than {MAX_AREAS} own areas")
    ids: set[str] = set()
    for index, area in enumerate(config[CONF_AREAS], start=1):
        area["name"] = check_name(area["name"], f"Area {index}")
        label = f"Area {index}" + (f" ({area['name']})" if area["name"] else "")
        if not area["name"]:
            errors.append(f"{label}: the name is missing")
        area["id"] = str(area["id"])
        if not AREA_ID.fullmatch(area["id"]):
            errors.append(f"{label}: '{area['id']}' is no valid id")
        elif area["id"] in ids:
            errors.append(f"{label}: the id '{area['id']}' is not unique")
        ids.add(area["id"])

        area["icon"] = check_icon(area["icon"], f"{label}: icon")
        if area["automatic"] not in _AUTOMATICS:
            errors.append(f"{label}: automatic: one of {', '.join(_AUTOMATICS)} is expected")
        for key in _AREA_TIMES:
            if (time := _time(area[key])) is None:
                errors.append(f"{label}: {key}: a time as HH:MM is expected")
            else:
                area[key] = time
        for key in _AREA_OPTIONAL_TIMES:
            if (time := _optional_time(area[key])) is None:
                errors.append(f"{label}: {key}: a time as HH:MM or nothing is expected")
            else:
                area[key] = time
        for week in ("W", "WE"):
            _check_earliest(area, f"{week}_shutterDown", f"{label}: ", errors)
        if (number := _number(area["driveDelayUp"])) is None:
            errors.append(f"{label}: driveDelayUp: a number is expected")
        elif number < 0:
            errors.append(f"{label}: driveDelayUp: the time must not be negative")
        else:
            area["driveDelayUp"] = number
        area["triggerAuto"] = str(area["triggerAuto"] or "").strip()
        if area["triggerAuto"] and not valid_entity_id(area["triggerAuto"]):
            errors.append(f"{label}: triggerAuto: '{area['triggerAuto']}' is no entity id")
        if (flag := _flag(area["schoolfree"])) is None:
            errors.append(f"{label}: schoolfree: true or false is expected")
        else:
            area["schoolfree"] = flag


def _validate_shutter(row: dict[str, Any], index: int, names: dict[str, str], errors: list[str]) -> None:
    """Check one shutter and convert its values in place."""
    name = row.get("shutterName")
    name = name.strip() if isinstance(name, str) else ""
    label = f"Device {index}" + (f" ({name})" if name else "")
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
        elif key in ("name", *_TILT_ENTITIES) and row[key] and row[key].split(".", 1)[0] not in LEVEL_DOMAINS:
            errors.append(f"{label}: '{row[key]}' cannot be driven, use a cover, number or input_number entity")
    if not row["name"] and is_enabled(row):
        errors.append(f"{label}: the entity is missing")

    # a missing type is a shutter: configurations of older versions
    if (device_type := row.get("deviceType") or "shutter") not in DEVICE_TYPES:
        errors.append(f"{label}: deviceType: one of {', '.join(DEVICE_TYPES)} is expected")
    for key, tilted_type in _TILT_ENTITIES.items():
        if not row[key] or row[key] != row["name"]:
            continue
        if row["name"].startswith("cover."):
            row[key] = ""  # the tilt of the entity itself
        elif device_type == tilted_type:
            errors.append(f"{label}: {key}: position and tilt need different entities")

    for key in CONTACT_STATE_FIELDS:
        if (state := row.get(key)) is not None:
            # kept as it is, also the "true" and "false" of older versions, see contact_value()
            row[key] = js_str(state).strip() or "none"
    if (state := row.get("triggerTiltedState")) is not None:
        row["triggerTiltedState"] = js_str(state).strip() or DEFAULT_SHUTTER["triggerTiltedState"]
    if row["triggerIDTilted"] and row["triggerIDTilted"] == row["triggerID"]:
        errors.append(f"{label}: triggerIDTilted: the two window contacts need different entities")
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
        if key in _ROW_LIMITS:
            smallest, largest, text = _ROW_LIMITS[key]
            if not smallest <= number <= largest:
                errors.append(f"{label}: {key}: {text}")
        if key in ("awningTiltWait", "awningTravelTime", "blindTiltWait") and number < 1:
            errors.append(f"{label}: {key}: a time of at least 1 second is expected")
        if key == "awningAlarmHold" and number < 0:
            errors.append(f"{label}: {key}: the time must not be negative")
        # a number entity has a range of its own, also with negative values
        if key in _ROW_TILTS and not row[_ROW_TILTS[key]].startswith(("number.", "input_number.")):
            if not 0 <= number <= 100:
                errors.append(f"{label}: {key}: a tilt between 0 and 100 is expected")
        if key not in _ROW_LEVELS:
            continue
        if row["name"].startswith("cover."):
            if not 0 <= number <= 100:
                errors.append(f"{label}: {key}: a position between 0 and 100 is expected")
        elif number < 0:
            errors.append(f"{label}: {key}: a position of at least 0 is expected")
    lowest, highest = _number(row.get("sunElevationMin")), _number(row.get("sunElevationMax"))
    if lowest is not None and highest is not None and lowest >= highest:
        errors.append(f"{label}: sunElevationMax: the value has to be greater than sunElevationMin")
    if device_type == "awning":
        # empty: the position of the opened awning. An alarm must never leave the awning extended
        extended = _number(row.get("heightDownSun") or "100")
        opened = _number(row.get("heightUp") or "0")
        retracted = _number(row.get("awningRetracted") or row.get("heightUp") or "0")
        if extended is not None and extended in (opened, retracted):
            errors.append(f"{label}: the awning is retracted and extended at the same position {js_str(extended)}")
