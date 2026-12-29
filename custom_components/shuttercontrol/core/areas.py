"""Areas with own drive times: the three base areas of the original adapter and the own areas of the user.

Not part of the original. An own area is stored as one object in config["areas"]. expand_areas() writes its settings
into flat keys that are named like the ones of the base areas (W_shutterUpArea1Min, driveDelayUpArea1, ...), so the
ported logic reads all areas in the same way.

The id ("living", "area1") is used in typeUp/typeDown of the shutters, the token ("Living", "Area1") in the keys of the
settings and in the ids of the states.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, MutableMapping
import re
from typing import Any

BASE_AREAS = ("living", "sleep", "children")
BASE_TOKENS = tuple(area.capitalize() for area in BASE_AREAS)

AREA_ID = re.compile(r"area[1-9]\d*")

# commands and results of an area, followed by its token
AREA_BUTTONS = ("close", "open", "sunProtect")
AREA_SWITCH = "auto"
AREA_TIMES = ("upTime", "downTime")

_TIME_KEYS = tuple(f"{week}_shutter{key}" for week in ("W", "WE") for key in ("UpMin", "UpMax", "Down", "DownMin"))
_OWN_DOWN_ACTION = re.compile(r"Down_Area[1-9]\d*Time")
_AREA_TYPE = re.compile(rf"({'|'.join(BASE_AREAS)}|{AREA_ID.pattern})(-auto)?")
_OWN_BUTTON = re.compile(rf"({'|'.join(AREA_BUTTONS)})(Area[1-9]\d*)")


def area_token(area_id: str) -> str:
    """Part of the setting keys and state ids: area1 -> Area1."""
    return area_id[:1].upper() + area_id[1:]


def own_areas(config: Mapping[str, Any]) -> list[str]:
    """Ids of the own areas in the configured order."""
    return [area["id"] for area in config.get("areas") or []]


def own_tokens(config: Mapping[str, Any]) -> list[str]:
    """Tokens of the own areas in the configured order."""
    return [area_token(area_id) for area_id in own_areas(config)]


def area_buttons(tokens: Iterable[str]) -> list[str]:
    """Buttons below `control`."""
    return [f"{button}{token}" for token in tokens for button in AREA_BUTTONS]


def area_switches(tokens: Iterable[str]) -> list[str]:
    """Switches below `control`."""
    return [f"{AREA_SWITCH}{token}" for token in tokens]


def area_times(tokens: Iterable[str]) -> list[str]:
    """Drive times below `info`."""
    return [f"{time}{token}" for token in tokens for time in AREA_TIMES]


def own_area_button(config: Mapping[str, Any], button: str) -> tuple[str, str] | None:
    """Action and area id of the button of an own area: closeArea1 -> ("close", "area1")."""
    match = _OWN_BUTTON.fullmatch(button)
    if match is None or match[2] not in own_tokens(config):
        return None
    return match[1], match[2].lower()


def area_name(config: Mapping[str, Any], token: str) -> str:
    """Name chosen by the user, empty for a base area that was not renamed."""
    return config.get(f"name{token}") or ""


def has_times(config: Mapping[str, Any], area: str) -> bool:
    """Check whether the schedule drives the shutters of a value of typeUp or typeDown.

    False for an area that only does the sun protection ("SunProtect"), also for its "-auto" variant: such a value
    counts like "off" for all drives. True for every value that is no area.
    """
    area_id = area.removesuffix("-auto")
    return config.get(f"{area_id}Automatic") != f"{area_id}SunProtect"


def area_of(row: Mapping[str, Any], key: str) -> str:
    """Area whose buttons drive the shutter, for "typeUp" or "typeDown", empty without one.

    The area that opens or closes the shutter, otherwise the one the shutter is assigned to. "manual-only" has none.
    """
    value = row[key]
    if match := _AREA_TYPE.fullmatch(str(value)):
        return match[1]
    return "" if value == "manual-only" else row.get("area") or ""


def is_own_down_action(action: str) -> bool:
    """Check whether lastAutoAction is the scheduled down drive of an own area."""
    return _OWN_DOWN_ACTION.fullmatch(action) is not None


def expand_areas(config: MutableMapping[str, Any]) -> None:
    """Write the settings of the own areas into flat keys like the ones of the base areas."""
    for area in config.get("areas") or []:
        area_id = area["id"]
        token = area_token(area_id)
        config[f"name{token}"] = area["name"]
        config[f"{area_id}Automatic"] = f"{area_id}{area['automatic']}"
        for key in _TIME_KEYS:
            # W_shutterUpMin -> W_shutterUpArea1Min
            head, limit = (key[:-3], key[-3:]) if key.endswith(("Min", "Max")) else (key, "")
            config[f"{head}{token}{limit}"] = area.get(key, "") if key.endswith("DownMin") else area[key]
        config[f"driveDelayUp{token}"] = area["driveDelayUp"]
        config[f"triggerAuto{token}"] = area["triggerAuto"]
        config[f"schoolfree{token}Area"] = area["schoolfree"]
