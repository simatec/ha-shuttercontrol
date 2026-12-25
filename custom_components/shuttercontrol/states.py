"""Own states of an instance. Every area has the same ones, so they depend on the configured areas."""

from __future__ import annotations

from collections.abc import Mapping
import re
from typing import Any

from .const import CONTROL_BUTTONS, CONTROL_SWITCHES, INFO_TIMES
from .core.areas import (
    AREA_BUTTONS,
    AREA_SWITCH,
    AREA_TIMES,
    BASE_TOKENS,
    area_buttons,
    area_switches,
    area_times,
    own_tokens,
)

_AREA_STATE = re.compile(
    rf"(?:control\.({'|'.join((*AREA_BUTTONS, AREA_SWITCH))})|info\.({'|'.join(AREA_TIMES)}))"
    rf"({'|'.join(BASE_TOKENS)}|Area[1-9]\d*)"
)


def control_switches(config: Mapping[str, Any]) -> tuple[str, ...]:
    """Switches below `control`."""
    return (*CONTROL_SWITCHES, *area_switches(own_tokens(config)))


def control_buttons(config: Mapping[str, Any]) -> tuple[str, ...]:
    """Buttons below `control`."""
    return (*CONTROL_BUTTONS, *area_buttons(own_tokens(config)))


def info_times(config: Mapping[str, Any]) -> tuple[str, ...]:
    """Times below `info`."""
    return (*INFO_TIMES, *area_times(own_tokens(config)))


def default_states(config: Mapping[str, Any]) -> dict[str, Any]:
    """Default values of the fixed states (common.def in io-package.json)."""
    return {
        **{f"control.{name}": False for name in (*control_switches(config), *control_buttons(config))},
        **{f"info.{name}": "" for name in info_times(config)},
        "info.Elevation": 0,
        "info.Azimut": 0,
        "info.Xmas": False,
    }


def split_area_state(state_id: str) -> tuple[str, str] | None:
    """Name and area token of the state of an area: control.openArea1 -> ("open", "Area1")."""
    match = _AREA_STATE.fullmatch(state_id)
    return None if match is None else (match[1] or match[2], match[3])


def is_deleted_area_state(state_id: str, config: Mapping[str, Any]) -> bool:
    """Check if the state belongs to an own area that does not exist any more."""
    parts = split_area_state(state_id)
    return parts is not None and parts[1] not in (*BASE_TOKENS, *own_tokens(config))
