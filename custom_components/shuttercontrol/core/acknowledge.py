"""Acknowledgement of commands (ack=False) on the buttons and switches (acknowledge.ts)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from weakref import WeakKeyDictionary

from .areas import area_buttons, area_switches, own_tokens
from .host import Host
from .js import strict_eq
from .types import State

# Buttons below `control`, each one starts the button action of the same name
CONTROL_BUTTONS = [
    "closeAll",
    "openAll",
    "closeLiving",
    "openLiving",
    "closeSleep",
    "openSleep",
    "closeChildren",
    "openChildren",
    "sunProtect",
    "sunProtectSleep",
    "sunProtectChildren",
    "sunProtectLiving",
    "autoAll",
]

# Switches below `control`. control.Xmas is acknowledged on its own, its value is converted to a boolean.
CONTROL_SWITCHES = ["Holiday", "schoolfree", "autoLiving", "autoSleep", "autoChildren"]

# Channels below `shutters` with one switch per shutter
SHUTTER_SWITCH_CHANNELS = ["autoUp", "autoDown", "autoSun"]


def control_buttons(config: Mapping[str, Any]) -> list[str]:
    """All buttons below `control`, also the ones of the own areas."""
    return [*CONTROL_BUTTONS, *area_buttons(own_tokens(config))]


def control_switches(config: Mapping[str, Any]) -> list[str]:
    """All switches below `control`, also the ones of the own areas."""
    return [*CONTROL_SWITCHES, *area_switches(own_tokens(config))]


# number of the last value handled per state id, an acknowledgement is only written for the last one
_last_handled: WeakKeyDictionary[Host, dict[str, int]] = WeakKeyDictionary()


def is_own_acknowledge(adapter: Host, state: State) -> bool:
    """Check if a state was written with ack=True by this instance, e.g. the acknowledgement of a command.

    Values with ack=True of others are no acknowledgement.
    """
    return state.ack is True and state.from_ == f"system.adapter.{adapter.namespace}"


def _is_command_state(adapter: Host, state_id: str) -> bool:
    """Check if the state is a button or switch of this instance that has to be acknowledged."""
    prefix = f"{adapter.namespace}."
    if not state_id.startswith(prefix):
        return False
    group, name, shutter = [*state_id[len(prefix) :].split("."), "", ""][:3]
    if group == "control":
        return name in control_buttons(adapter.config) or name in control_switches(adapter.config)
    return group == "shutters" and name in SHUTTER_SWITCH_CHANNELS and shutter != ""


def _register_value(adapter: Host, state_id: str) -> int:
    """Register a new value for a state. A pending acknowledgement of an older command is dropped."""
    handled = _last_handled.setdefault(adapter, {})
    handled[state_id] = count = handled.get(state_id, 0) + 1
    return count


async def set_control_from_trigger(adapter: Host, name: str, val: Any) -> None:
    """Write the value of a trigger data point to a switch below `control`."""
    _register_value(adapter, f"{adapter.namespace}.control.{name}")
    await adapter.set_state(f"control.{name}", val, True)


async def acknowledge_command(adapter: Host, state_id: str, state: State) -> None:
    """Acknowledge a command (value with ack=False) on a button or switch of this instance."""
    if not _is_command_state(adapter, state_id) or is_own_acknowledge(adapter, state):
        return
    count = _register_value(adapter, state_id)
    if state.ack:
        return
    try:
        current = await adapter.get_foreign_state(state_id)
        if _last_handled[adapter].get(state_id) != count:
            return
        # do not overwrite a newer value of someone else, it is handled with its own event
        if (
            current
            and not is_own_acknowledge(adapter, current)
            and (
                current.ts > state.ts
                or (current.ts == state.ts and (current.ack or not strict_eq(current.val, state.val)))
            )
        ):
            return
        await adapter.set_foreign_state(state_id, state.val, True)
    except Exception as err:  # noqa: BLE001 - as the original
        adapter.log.warning(f"Cannot acknowledge {state_id}: {err}")


async def acknowledge_pending_commands(adapter: Host, shutter_names: list[str]) -> None:
    """Acknowledge the commands that were written while the adapter was not running.

    The buttons are only acknowledged, they do not start a drive.
    """
    ids = [f"control.{name}" for name in [*control_switches(adapter.config), *control_buttons(adapter.config)]]
    for channel in SHUTTER_SWITCH_CHANNELS:
        ids.extend(f"shutters.{channel}.{name}" for name in shutter_names)
    for state_id in ids:
        state = await adapter.get_state(state_id)
        if state and not state.ack and state.val is not None:
            await acknowledge_command(adapter, f"{adapter.namespace}.{state_id}", state)
