"""Level of a shutter as the logic compares it."""

from __future__ import annotations

from typing import Any

from .blind import is_blind
from .host import Host
from .js import is_finite, loose_eq, parse_float, round_level
from .types import ShutterSettings


def shutter_level(adapter: Host, row: ShutterSettings, value: Any) -> Any:
    """Rounded level (shutterStateRound). A shutter that is exactly where it was sent to is there, also with 33 %."""
    level = round_level(value, adapter.config["shutterStateRound"])
    number = parse_float(value)
    if level != number and loose_eq(number, row["currentHeight"]):
        return number
    return level


def level_tolerance(row: ShutterSettings) -> int | float:
    """Difference between the requested and the reported position that does not matter (setting `tolerance`).

    Turning the slats moves a blind a little, so it has a larger default.
    """
    tolerance = parse_float(row["tolerance"])
    return tolerance if is_finite(tolerance) else 3 if is_blind(row) else 2


def is_same_after_start(row: ShutterSettings, level: float, before: float) -> bool:
    """The shutter was not moved while the integration was not running.

    Many devices report a slightly different position after a restart (setting `tolerance`).
    """
    return abs(level - before) <= level_tolerance(row)
