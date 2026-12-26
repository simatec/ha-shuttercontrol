"""Mapping of Home Assistant entities to the states the core works with."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import logging
import math
import re
from typing import Any

from homeassistant.components.cover import (
    ATTR_CURRENT_POSITION,
    ATTR_POSITION,
    DOMAIN as COVER_DOMAIN,
    CoverEntityFeature,
    CoverState,
)
from homeassistant.const import (
    ATTR_ENTITY_ID,
    ATTR_SUPPORTED_FEATURES,
    SERVICE_CLOSE_COVER,
    SERVICE_OPEN_COVER,
    SERVICE_SET_COVER_POSITION,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import State as HassState

from .core.js import js_round, js_str, norm

_NUMBER = re.compile(r"^[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$")
_WORDS = {STATE_ON: True, STATE_OFF: False, "true": True, "false": False}

# a cover as window contact (e.g. a roof window): its value is the position
_COVER_CONTACT = {CoverState.CLOSED.value: "0", CoverState.OPEN.value: "100"}

NUMBER_DOMAINS = ("number", "input_number")
MOVING_STATES = (CoverState.OPENING, CoverState.CLOSING)


def convert_text(text: str) -> bool | int | float | str:
    """Convert a state text into the type the core works with: on/off -> bool, numbers -> number."""
    if (word := _WORDS.get(text.lower())) is not None:
        return word
    if _NUMBER.match(text):
        number = float(text)
        if math.isfinite(number):
            return norm(number)
    return text


def contact_value(entity_id: str, state: Any) -> str:
    """Convert the configured state of a window contact into the text the core compares its value with.

    The configuration contains states of Home Assistant ("off", "tilted", "0.0"), the core compares the text of the
    converted value ("false", "tilted", "0"). Both sides are converted by the same rules, so a state always matches
    itself. Configurations up to version 0.3.0 contain "true", "false" or the position of a cover, they stay valid.
    """
    text = js_str(state).strip()
    if is_cover(entity_id) and text in _COVER_CONTACT:
        return _COVER_CONTACT[text]
    return js_str(convert_text(text))


def is_cover(entity_id: str) -> bool:
    """Return True for cover entities."""
    return entity_id.startswith(f"{COVER_DOMAIN}.")


def is_moving(state: HassState) -> bool:
    """Return True while a cover is driving."""
    return is_cover(state.entity_id) and state.state in MOVING_STATES


def state_value(state: HassState | None) -> Any | None:
    """Value of an entity or None when it has none (missing, unavailable, unknown).

    The value of a cover is its position; without a position it is 100 (open) or 0 (closed).
    """
    if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
        return None
    if is_cover(state.entity_id):
        position = state.attributes.get(ATTR_CURRENT_POSITION)
        if isinstance(position, (int, float)) and not isinstance(position, bool):
            return norm(position)
        return 0 if state.state in (CoverState.CLOSED, CoverState.CLOSING) else 100
    return convert_text(state.state)


@dataclass(frozen=True, slots=True)
class DriveCommand:
    """Service call that drives a shutter to a level."""

    domain: str
    service: str
    data: Mapping[str, Any]
    # level the entity will report when it differs from the requested one (cover without positions)
    reported: int | None = None


def drive_command(
    entity_id: str, level: Any, state: HassState | None, log: logging.Logger | logging.LoggerAdapter
) -> DriveCommand | None:
    """Return the service call for a level, or None when the entity cannot be driven."""
    domain = entity_id.split(".", 1)[0]
    if isinstance(level, bool) or not isinstance(level, (int, float)) or not math.isfinite(level):
        log.warning("%s: '%s' is no valid level - nothing sent", entity_id, level)
        return None
    if state is None:
        log.warning("%s does not exist - it cannot be driven to %s%%", entity_id, level)
        return None
    if state.state == STATE_UNAVAILABLE:
        log.warning("%s is unavailable - it probably does not receive the command (%s%%)", entity_id, level)

    if domain in NUMBER_DOMAINS:
        return DriveCommand(domain, "set_value", {ATTR_ENTITY_ID: entity_id, "value": level})
    if domain != COVER_DOMAIN:
        log.warning("%s is no cover, number or input_number - it cannot be driven", entity_id)
        return None

    features = state.attributes.get(ATTR_SUPPORTED_FEATURES)
    if features is None or features & CoverEntityFeature.SET_POSITION:
        position = max(0, min(100, int(js_round(level))))
        return DriveCommand(
            domain,
            SERVICE_SET_COVER_POSITION,
            {ATTR_ENTITY_ID: entity_id, ATTR_POSITION: position},
            None if position == level else position,
        )
    end = 100 if level >= 50 else 0
    if level not in (0, 100):
        log.warning(
            "%s does not support positions - it is %s completely instead of a drive to %s%%",
            entity_id,
            "opened" if end else "closed",
            level,
        )
    return DriveCommand(
        domain,
        SERVICE_OPEN_COVER if end else SERVICE_CLOSE_COVER,
        {ATTR_ENTITY_ID: entity_id},
        None if end == level else end,
    )
