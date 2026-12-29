"""Whether the automatic may move a shutter now: switches, manual mode, sleep and pause.

Alarms, buttons and the drives of a person do not ask here. The window and the alarms are checked by the callers.
"""

from __future__ import annotations

from typing import Final

from .awning import ALARM_ACTIONS, is_awning
from .host import Host
from .js import device_name, js_str, loose_eq, parse_float
from .types import ShutterSettings

# class of an automatic drive
SCHEDULE: Final = "schedule"
LATE: Final = "late"  # late closing: neither the switch autoDown nor the manual mode stops it
SUN: Final = "sun"
WINDOW: Final = "window"  # the window was opened, a person is awake there
MAKE_UP: Final = "make_up"  # the window was closed
VENTILATION: Final = "ventilation"  # belongs to a closing that was allowed

# why a drive is not allowed
OFF: Final = "off"
MANUAL: Final = "manual"
SLEEP: Final = "sleep"
PAUSE: Final = "pause"


async def is_paused(adapter: Host, row: ShutterSettings) -> bool:
    """The automatic of the shutter is paused by a switch or an entity."""
    for state_id in ("control.pause", f"shutters.pause.{device_name(row['shutterName'])}"):
        state = await adapter.get_state(state_id)
        if state is not None and state.val is True:
            return True
    for entity_id in (adapter.config["pauseEntity"], row["pauseEntity"]):
        if entity_id and await adapter.get_condition(entity_id) is True:
            return True
    return False


async def is_asleep(adapter: Host, row: ShutterSettings) -> bool:
    """Somebody sleeps: the shutter is not opened. Opening an awning means to retract it, that is always allowed."""
    if not row["sleepEntity"] or is_awning(row):
        return False
    return await adapter.get_condition(row["sleepEntity"]) is True


def is_manual(row: ShutterSettings) -> bool:
    """The shutter was moved by hand, also when a window has moved it away from there in the meantime."""
    action = row["currentAction"]
    if action in ALARM_ACTIONS:
        # the shutter goes back to this position when the alarm has ended
        action = row["alarmTriggerAction"]
    if js_str(action).startswith("triggered"):
        action = row["triggerAction"]
    return (action == "Manu_Mode" and not row.own_travel) or row.manual_pending


def more_open(row: ShutterSettings, level: float, other: float) -> bool:
    """`level` is more open than `other`, also for a shutter whose open position has the lower number."""
    if parse_float(row["heightDown"]) > parse_float(row["heightUp"]):
        return level < other
    return level > other


async def why_blocked(adapter: Host, row: ShutterSettings, kind: str, *, opening: bool) -> str | None:
    """Reason why an automatic drive is not allowed now, None if it is allowed.

    A sleeping person comes before the pause: the opening is made up for after waking up, also when the pause ended
    before.
    """
    device = device_name(row["shutterName"])
    if kind == SUN:
        switch = "autoSun"
    elif kind == SCHEDULE or (kind in (WINDOW, MAKE_UP) and row["ignoreTriggerAutoState"] is not True):
        switch = "autoUp" if opening else "autoDown"
    else:
        switch = None
    if switch is not None:
        state = await adapter.get_state(f"shutters.{switch}.{device}")
        if state is None or state.val is not True:
            return OFF
    if kind == SCHEDULE and loose_eq(row["manualHoldsUp" if opening else "manualHoldsDown"], True) and is_manual(row):
        return MANUAL
    if opening and kind not in (WINDOW, VENTILATION) and await is_asleep(adapter, row):
        return SLEEP
    if await is_paused(adapter, row):
        return PAUSE
    return None
