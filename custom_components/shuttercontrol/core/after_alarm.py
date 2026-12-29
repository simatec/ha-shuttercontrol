"""The position a shutter returns to when an alarm has ended.

It is kept in alarmTriggerLevel/alarmTriggerAction. There is exactly one rule: the newest decision counts.

- An alarm that begins saves the position of the shutter (save_position). It does so only once: a shutter that is still
  held by another or by an earlier alarm, or for which something was decided since then, keeps what it has.
- Whatever is decided while an alarm is active (schedule, sun protection, button) replaces it (decide), also when the
  shutter waits for its turn and was not moved by the alarm yet.
- A drive of a person during the alarm is carried out at once, afterwards there is nothing to return to.
"""

from __future__ import annotations

from typing import Any, Final

from .awning import ALARM_ACTIONS
from .js import is_finite, js_str, loose_eq, parse_float
from .types import ShutterSettings

# who decided, also the values of ShutterSettings.stored_drive
SCHEDULE: Final = "schedule"
BUTTON: Final = "button"
# the shutter only returns to where it was, that needs no permission of the automatic
RETURN: Final = "alarm"


def is_moved_by_window(action: Any) -> bool:
    """The shutter has the position for the open window."""
    return js_str(action).startswith("triggered")


def is_held(row: ShutterSettings) -> bool:
    """The shutter has the position of an alarm, or it would drive there after closing the window (frost)."""
    return row["currentAction"] in ALARM_ACTIONS or row["triggerAction"] in ALARM_ACTIONS


def decide(row: ShutterSettings, level: Any, action: str, source: str = SCHEDULE) -> None:
    """There is an alarm: drive to this position when it has ended."""
    row["alarmTriggerLevel"] = level
    row["alarmTriggerAction"] = action
    row.after_alarm = source
    # it replaces a drive that waited for the window
    row.stored_drive = None


def forget_decision(row: ShutterSettings) -> None:
    """Something newer has moved the shutter."""
    row.after_alarm = None
    row.before_alarm = None
    row.before_window = None


def wanted_position(row: ShutterSettings) -> tuple[Any, Any]:
    """Level and action the shutter has without the alarm."""
    if row.after_alarm is not None or is_held(row):
        return row["alarmTriggerLevel"], row["alarmTriggerAction"]
    if row.stored_drive is not None or (is_moved_by_window(row["currentAction"]) and row["triggerHeight"] is not None):
        return row["triggerHeight"], row["triggerAction"]
    return row["currentHeight"], row["currentAction"]


def save_position(row: ShutterSettings, level: float, *, after_close: bool, fire: bool, contact: str = "") -> None:
    """An alarm begins.

    `level`: current one of the shutter, `after_close`: the open window delays the drives, `contact`: value of the window
    """
    if not is_held(row):
        row.before_window = contact
    # after a fire alarm the shutter stays, so that is its position from now on
    left_by_fire = row["currentAction"] == "fire" and not fire
    if row.after_alarm is not None or (is_held(row) and not left_by_fire):
        return
    if not is_finite(parse_float(row["currentHeight"])):
        # a new shutter that was never moved: it returns to where it is now
        row["currentHeight"] = level
    if row.manual_pending:
        # moved by a person a moment ago, the check that sets the manual mode is still waiting
        target = row.person_target if row.person_target is not None else level
        row["alarmTriggerLevel"], row["alarmTriggerAction"] = target, "Manu_Mode"
        row.before_alarm = (target, "Manu_Mode")
        row.stored_drive = None
        return
    # currentHeight follows some seconds after a manual drive
    height = level if row["currentAction"] == "Manu_Mode" else row["currentHeight"]
    before = (height, row["currentAction"])
    target = wanted_position(row)
    if after_close and row["triggerHeight"] is not None:
        target = (row["triggerHeight"], row["triggerAction"])
    if left_by_fire or target[1] == "Manu_Mode" == before[1]:
        target = before
    row.before_alarm = (parse_float(before[0]), before[1])
    row["alarmTriggerLevel"], row["alarmTriggerAction"] = target


def may_start_sun_protection(row: ShutterSettings) -> bool:
    """During an alarm: like without it, only an open shutter that nobody has moved gets the sun protection."""
    if row.manual_pending:
        return False
    level, action = wanted_position(row)
    return action == "sunProtect" or (
        loose_eq(level, row["heightUp"])
        and action not in ("down", "middle", "Xmas", "frost", "Manu_Mode", "manu_sunProtect")
    )
