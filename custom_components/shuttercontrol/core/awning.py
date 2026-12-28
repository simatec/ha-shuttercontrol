"""What is different for an awning: positions, alarms and the tilt that belongs to a situation.

A shutter protects by closing, an awning is protected when it is retracted. So an awning has a position of its own for
all alarms (`awningRetracted`), and the logic never asks whether a level is "more closed" but whether the awning is
"more extended". Rows without `deviceType` are shutters, nothing in here applies to them.
"""

from __future__ import annotations

from typing import Any

from .host import Host
from .js import device_name, is_enabled, is_finite, js_str, loose_eq, parse_float
from .types import ShutterSettings

AWNING = "awning"

# values of missing settings of an awning; for a shutter they are the ones of CONFIG_DEFAULTS in adapter.py
AWNING_DEFAULTS = {
    "heightUp": "0",
    "heightDown": "0",
    "heightDownSun": "100",
    "triggerDrive": "0",
    "triggerDriveTildet": "0",
    "autoDrive": "upDown",
    "awningTiltMiddle": "50",
    "awningTiltWait": "30",
    "awningTravelTime": "120",
    "awningAlarmHold": "15",
}

# fields of an awning which are stored in addition to RUNTIME_FIELDS of adapter.py
AWNING_RUNTIME_FIELDS = ("awningHoldUntil", "awningPending")
# a retraction that was interrupted by the end of the integration is made up for this long (hours)
_PENDING_HOURS = 12

# alarm type -> (switch of the row, currentAction while it is active), highest priority first
_ALARMS = {
    "alarmFire": ("enableAlarmFire", "fire"),
    "alarmRain": ("enableAlarmRain", "rain"),
    "alarmWind2": ("enableAlarmWind2", "wind2"),
    "alarmWind1": ("enableAlarmWind1", "wind1"),
    "alarmFrost": ("enableAlarmFrost", "frost"),
}
ALARM_ACTIONS = tuple(action for _, action in _ALARMS.values())
# An extended awning is in danger: it is retracted even if the tilt does not report the middle position. Frost is
# missing on purpose, pulling at a frozen awning does more harm than waiting.
FORCED_ACTIONS = ("fire", "rain", "wind2", "wind1")

# currentAction -> setting with the tilt after the travel. All others (alarms, window, manual): middle position
_TILTS = {
    "up": "awningTiltUp",
    "down": "awningTiltDown",
    "middle": "awningTiltDown",
    "sunProtect": "awningTiltSun",
    "manu_sunProtect": "awningTiltSun",
}


def is_awning(row: ShutterSettings) -> bool:
    """Return True for an awning."""
    return row["deviceType"] == AWNING


def awning_number(row: ShutterSettings, key: str) -> int | float:
    """Number of a setting, the default when it is empty."""
    value = parse_float(row[key])
    return value if is_finite(value) else parse_float(AWNING_DEFAULTS[key])


def retracted_level(row: ShutterSettings) -> int | float:
    """Position during an alarm: empty means the opened, which is the retracted position of an awning."""
    value = parse_float(row["awningRetracted"])
    return value if is_finite(value) else awning_number(row, "heightUp")


def extends_upwards(row: ShutterSettings) -> bool:
    """The number of the position rises when the awning is extended."""
    retracted, sun = retracted_level(row), awning_number(row, "heightDownSun")
    return sun > retracted if sun != retracted else retracted < 50


def tilt_middle(row: ShutterSettings) -> int | float:
    """Neutral tilt, the only one the awning travels with."""
    return awning_number(row, "awningTiltMiddle")


def tilt_target(row: ShutterSettings, action: Any) -> int | float:
    """Tilt after the travel."""
    value = parse_float(row[_TILTS[action]]) if action in _TILTS else None
    return value if is_finite(value) else tilt_middle(row)


async def active_alarm(adapter: Host, row: ShutterSettings) -> str | None:
    """Action of the most important alarm that is active and enabled for this awning."""
    for alarm_type, (enabled, action) in _ALARMS.items():
        if not loose_eq(row[enabled], True) or not adapter.config[alarm_type]:
            continue
        state = await adapter.get_foreign_state(adapter.config[alarm_type])
        if state is not None and loose_eq(state.val, True):
            return action
    return None


async def alarm_guard(adapter: Host, row: ShutterSettings) -> bool:
    """During an alarm every command retracts the awning, whatever it was. Returns True if there is an alarm."""
    action = await active_alarm(adapter, row)
    if action is None:
        return False
    if row["currentAction"] not in ALARM_ACTIONS:
        adapter.log.info(f"{js_str(row['shutterName'])}: alarm {action} is active - the awning is or stays retracted")
    row["currentHeight"] = row["triggerHeight"] = retracted_level(row)
    if row["currentAction"] != "fire":
        # after a fire alarm the automatic pauses until a button is pressed, also if there was another alarm
        row["currentAction"] = row["triggerAction"] = action
    return True


def restore_after_skip(row: ShutterSettings, level: int | float) -> None:
    """The travel was not carried out: the row describes where the awning really is.

    The action matches the position, so the automation tries it again on the next occasion.
    """
    row["currentHeight"] = row["oldHeight"] = row["triggerHeight"] = level
    action = "none"
    closed = js_str(row["lastAutoAction"]).lower()
    closed = "down" in closed and "sunprotect" not in closed
    if closed and level == parse_float(row["heightDown"]):
        # opened and closed can be the same position
        row["currentAction"] = row["triggerAction"] = "down"
        return
    for key, name in (("heightDownSun", "sunProtect"), ("heightUp", "up"), ("heightDown", "down")):
        if level == parse_float(row[key]):
            action = name
            break
    row["currentAction"] = row["triggerAction"] = action


async def publish_state(adapter: Host, row: ShutterSettings) -> None:
    """Write level and action of the row to its states."""
    device = device_name(row["shutterName"])
    await adapter.set_state(f"shutters.autoLevel.{device}", parse_float(row["currentHeight"]), True)
    await adapter.set_state(f"shutters.autoState.{device}", row["currentAction"], True)


def enabled_awnings(rows: list[ShutterSettings] | None) -> list[ShutterSettings]:
    """All awnings the automation may move."""
    return [row for row in rows or [] if is_awning(row) and is_enabled(row)]


def is_closed_for_the_day(row: ShutterSettings) -> bool:
    """Open and close retract the awning, the position does not tell which one it was."""
    return is_awning(row) and row["currentAction"] == "down" and loose_eq(row["heightUp"], row["heightDown"])


def start_hold(adapter: Host, row: ShutterSettings) -> None:
    """After an alarm the sun protection waits: the next gust may follow soon."""
    row["awningHoldUntil"] = adapter.now_ms() + max(awning_number(row, "awningAlarmHold"), 0) * 60000


def is_held(adapter: Host, row: ShutterSettings) -> bool:
    """The sun protection must not extend the awning yet."""
    return is_awning(row) and (row["awningHoldUntil"] or 0) > adapter.now_ms()


def remember_retraction(adapter: Host, row: ShutterSettings, level: int | float, action: Any) -> None:
    """The integration ends before a requested retraction was sent."""
    row["awningPending"] = {"level": level, "action": action, "time": adapter.now_ms()}


def take_retraction(adapter: Host, row: ShutterSettings) -> int | float | None:
    """Level of a retraction that has to be made up for after the start, the row is prepared for it."""
    pending, row["awningPending"] = row["awningPending"], None
    if not isinstance(pending, dict) or adapter.now_ms() - pending["time"] > _PENDING_HOURS * 3600000:
        return None
    row["currentHeight"] = row["triggerHeight"] = pending["level"]
    # no action: the user did it with the slider
    row["currentAction"] = row["triggerAction"] = pending.get("action") or "Manu_Mode"
    return pending["level"]
