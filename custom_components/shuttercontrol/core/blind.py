"""The slats of a venetian blind.

In everything that concerns the position a blind is a shutter. In addition every situation has a tilt of the slats, and
two situations can share one position: closed with closed slats in the night, closed with half open slats as sun
protection. So for a blind it is not enough to compare positions, `currentAction` tells what the slats have to do.
Rows of another `deviceType` are not concerned.
"""

from __future__ import annotations

from typing import Any, Final

from .js import is_finite, js_str, loose_eq, parse_float
from .types import ShutterSettings

BLIND: Final = "blind"

# values of missing settings: rows that became a blind without the panel
BLIND_DEFAULTS: Final = {
    "blindTiltDown": "0",
    "blindTiltUp": "",
    "blindTiltSun": "50",
    "blindTiltVent": "",
    "blindTiltWait": "60",
}

CLOSED_ACTIONS: Final = ("down", "middle", "Xmas", "frost")
SUN_ACTIONS: Final = ("sunProtect", "manu_sunProtect")
OPEN_ACTIONS: Final = ("up", *SUN_ACTIONS)
_STORMS: Final = ("fire", "rain", "wind1", "wind2")


def is_blind(row: ShutterSettings) -> bool:
    """Return True for a venetian blind."""
    return row["deviceType"] == BLIND


def blind_number(row: ShutterSettings, key: str) -> int | float | None:
    """Number of a setting, None: it is empty, so the slats are not touched."""
    value = parse_float(BLIND_DEFAULTS[key] if row[key] is None else row[key])
    return value if is_finite(value) else None


def travel_wait(row: ShutterSettings) -> int | float:
    """Longest time to wait for the end of a travel in seconds."""
    value = blind_number(row, "blindTiltWait")
    return max(parse_float(BLIND_DEFAULTS["blindTiltWait"]) if value is None else value, 0)


def slats(row: ShutterSettings, action: Any, level: Any) -> int | float | None:
    """Tilt that belongs to an action at this level, None: the slats are not touched."""
    level = parse_float(level)
    closed, opened = parse_float(row["heightDown"]), parse_float(row["heightUp"])
    if action in SUN_ACTIONS:
        key = "blindTiltSun"
    elif action in CLOSED_ACTIONS:
        key = "blindTiltDown"
    elif js_str(action).startswith("triggered"):
        key = "blindTiltVent"
    elif action == "up":
        key = "blindTiltUp"
    elif action in _STORMS:
        # an alarm opens the blind, unless its level is the closed position
        key = "blindTiltDown" if level == closed != opened else "blindTiltUp"
    elif action == "Manu_Mode":
        return None
    # Without an action (reset in the night, end of the manual mode) the position tells it
    elif level == closed == opened:
        return None
    elif level == closed:
        key = "blindTiltDown"
    elif level == opened:
        key = "blindTiltUp"
    elif level == parse_float(row["heightDownSun"]):
        key = "blindTiltSun"
    else:
        return None
    return blind_number(row, key)


def after_reset(row: ShutterSettings, action: Any) -> Any:
    """Action after the reset at 02:30, normally "none".

    Opened and closed can be the same position (the blind always is down): then only the action tells which one it is. It
    is kept for that, and the slats that ventilate still have to be closed when the window is closed.
    """
    if not is_blind(row):
        return "none"
    if parse_float(row["heightDown"]) == parse_float(row["heightUp"]):
        if action in CLOSED_ACTIONS:
            return "down"
        if action == "up":
            return action
    if action == "triggered" and loose_eq(row["currentHeight"], row["triggerHeight"]):
        return action
    return "none"


def _is_open(row: ShutterSettings, action: Any, level: float) -> bool:
    """Opened slats need no ventilation."""
    if level != parse_float(row["heightUp"]):
        return False
    return action not in (*CLOSED_ACTIONS, *SUN_ACTIONS)


def ventilates(row: ShutterSettings, level: Any, action: Any) -> bool:
    """The window needs other slats at the same position. `action`: the one without the window."""
    if not is_blind(row) or action == "Manu_Mode" or js_str(action).startswith("triggered"):
        return False
    wanted = slats(row, "triggered", level)
    return wanted is not None and wanted != slats(row, action, level) and not _is_open(row, action, parse_float(level))


def turns(row: ShutterSettings, action: Any) -> bool:
    """At the same position this action is something new for the slats."""
    return is_blind(row) and row["currentAction"] != action


def protects_by_slats(row: ShutterSettings, level: float) -> bool:
    """The sun protection of an opened blind only turns the slats: both have the same position."""
    return (
        is_blind(row)
        and level == parse_float(row["heightUp"]) == parse_float(row["heightDownSun"])
        and blind_number(row, "blindTiltSun") is not None
        and row["currentAction"] not in CLOSED_ACTIONS
    )


def actions_at(row: ShutterSettings, level: Any) -> list[str]:
    """Actions that belong to a position."""
    return [
        action
        for action, key in (("sunProtect", "heightDownSun"), ("up", "heightUp"), ("down", "heightDown"))
        if loose_eq(level, row[key])
    ]


def action_at(row: ShutterSettings, level: Any, tilt: float | None, *, keep: bool = False) -> str | None:
    """Action that belongs to position and tilt. `keep`: the current one stays if it fits."""
    actions = actions_at(row, level)
    if len(actions) < 2:
        return actions[0] if actions else None
    current = row["currentAction"]
    current = "sunProtect" if current in SUN_ACTIONS else "down" if current in CLOSED_ACTIONS else current
    if keep and current in actions:
        return current
    if row["type"] == "off" and "down" in actions:
        # half open slats of a closed blind are no sun protection if there is none
        actions = [action for action in actions if action != "sunProtect"]
    if tilt is not None:
        known = [(abs(wanted - tilt), action) for action in actions if (wanted := slats(row, action, level)) is not None]
        if known:
            return min(known, key=lambda item: item[0])[1]
    return "down" if "down" in actions else actions[0]
