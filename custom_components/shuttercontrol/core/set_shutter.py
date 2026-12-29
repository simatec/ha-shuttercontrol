"""Drive command and state update of a shutter (setShutter.ts)."""

from __future__ import annotations

from typing import Any
from weakref import WeakKeyDictionary

from .after_alarm import forget_decision
from .awning import active_alarm, alarm_guard, is_awning, retracted_level
from .blind import CLOSED_ACTIONS, OPEN_ACTIONS, is_blind, slats
from .host import Host
from .js import is_finite, js_str, parse_float
from .permission import more_open
from .reasons import ALARM_END, ALARM_REASONS, VENTILATION, WINDOW_CLOSED, WINDOW_OPEN
from .types import ShutterSettings
from .waits import cancel_sun_start, mark_drive

_ALARMS = frozenset(ALARM_REASONS.values())

# number of drive commands sent - lets callers see whether a shutter was really driven
_drive_count: WeakKeyDictionary[Host, int] = WeakKeyDictionary()


def get_drive_count(adapter: Host) -> int:
    """Return the number of drive commands sent since the start of this instance.

    Callers compare two values to find out whether a shutter was driven in between.
    """
    return _drive_count.get(adapter, 0)


async def set_shutter_state(
    adapter: Host,
    shutter_settings: list[ShutterSettings],
    current_shutter_settings: ShutterSettings,
    shutter_height: Any,
    name_device: str,
    log_info: str,
    *,
    reason: str,
) -> None:
    """Send the target level to the shutter and store the auto level and auto state.

    `reason` is one of reasons.REASONS. It decides which waiting drives of the shutter become void.
    """
    shutter_name = current_shutter_settings["shutterName"]
    awning = is_awning(current_shutter_settings)
    if awning and await alarm_guard(adapter, current_shutter_settings):
        shutter_height = current_shutter_settings["currentHeight"]
        reason = ALARM_REASONS[await active_alarm(adapter, current_shutter_settings) or "fire"]
    _decided(adapter, current_shutter_settings, reason)

    # never send an invalid level (NaN, undefined, empty) to the shutter
    if not is_finite(parse_float(shutter_height)):
        adapter.log.warning(
            f'{log_info} {shutter_name}: invalid target level "{js_str(shutter_height)}" - nothing sent'
        )
        return

    blind = is_blind(current_shutter_settings)
    if (
        blind
        and not current_shutter_settings.manual_pending
        and await adapter.is_blind_at(current_shutter_settings, parse_float(shutter_height))
        and _displaced(adapter, current_shutter_settings, parse_float(shutter_height)) is None
    ):
        # only the slats have to be turned
        await set_shutter_info(adapter, shutter_settings, current_shutter_settings, name_device, reason=reason)
        return

    adapter.log.info(f"{log_info} Set ID: {shutter_name} value: {js_str(shutter_height)}%")

    _drive_count[adapter] = _drive_count.get(adapter, 0) + 1
    current_shutter_settings.last_drive = adapter.now_ms()
    current_shutter_settings.last_sent = parse_float(shutter_height)
    current_shutter_settings.last_reason = reason
    current_shutter_settings.sent_at = current_shutter_settings.last_level
    current_shutter_settings.strayed = False
    current_shutter_settings.manual_pending = False
    current_shutter_settings.panel_drive = current_shutter_settings.person_target = None
    try:
        if awning:
            await adapter.drive_awning(
                current_shutter_settings, shutter_height, current_shutter_settings["currentAction"]
            )
        elif blind:
            tilt = slats(current_shutter_settings, current_shutter_settings["currentAction"], shutter_height)
            await adapter.drive_blind(current_shutter_settings, shutter_height, tilt)
        else:
            await adapter.set_foreign_state(current_shutter_settings["name"], shutter_height, False)
    except Exception as err:  # noqa: BLE001 - as the original
        adapter.log.warning(f"The value for {shutter_name} could not be set: {err}")
    else:
        adapter.on_drive(current_shutter_settings, parse_float(shutter_height), reason)

    await _write_info(adapter, current_shutter_settings, name_device)


async def set_shutter_info(
    adapter: Host,
    shutter_settings: list[ShutterSettings],
    current_shutter_settings: ShutterSettings,
    name_device: str,
    *,
    reason: str,
    tilt: bool = True,
) -> None:
    """Store the auto level and auto state of a shutter that is already at its position.

    The slats of a blind are turned if `tilt` is set.
    """
    if is_awning(current_shutter_settings):
        if await alarm_guard(adapter, current_shutter_settings):
            # it is where the command wanted it, which can be extended
            await set_shutter_state(
                adapter, shutter_settings, current_shutter_settings, retracted_level(current_shutter_settings),
                name_device, "Awning alarm", reason=reason,
            )
            return
        await adapter.tilt_awning(current_shutter_settings, current_shutter_settings["currentAction"])
    if tilt and is_blind(current_shutter_settings):
        level = parse_float(current_shutter_settings["currentHeight"])
        reported = _displaced(adapter, current_shutter_settings, level)
        if reported is not None and not _stays_closed(current_shutter_settings, level, reported):
            await set_shutter_state(
                adapter, shutter_settings, current_shutter_settings, level, name_device, "Blind", reason=reason
            )
            return
    _decided(adapter, current_shutter_settings, reason)
    if tilt and is_blind(current_shutter_settings):
        await _turn_slats(adapter, current_shutter_settings, reason)
    await _write_info(adapter, current_shutter_settings, name_device)


def _displaced(adapter: Host, row: ShutterSettings, level: float) -> int | float | None:
    """Real position of a blind that is not where it was sent, e.g. opened a little by a person."""
    if row["currentAction"] == "Manu_Mode":
        return None
    return adapter.blind_displaced(row, level, slats(row, row["currentAction"], level))


def _stays_closed(row: ShutterSettings, level: float, reported: float) -> bool:
    """neverRaiseOnClose: a closing does not open a blind that is closed further."""
    return row["neverRaiseOnClose"] is True and row["currentAction"] in CLOSED_ACTIONS and more_open(row, level, reported)


async def _turn_slats(adapter: Host, row: ShutterSettings, reason: str) -> None:
    """The blind stays where it is, only its slats belong to another situation."""
    if row["currentAction"] in OPEN_ACTIONS:
        # the position does not change, so nothing else ends the night
        row["firstCompleteUp"] = False
    if await adapter.tilt_blind(row, slats(row, row["currentAction"], row["currentHeight"])):
        _drive_count[adapter] = _drive_count.get(adapter, 0) + 1
        row.last_reason = reason
        adapter.on_drive(row, parse_float(row["currentHeight"]), reason)


def _decided(adapter: Host, row: ShutterSettings, reason: str) -> None:
    """Older waits are void, and a drive that was stored because of the open window is replaced by this one."""
    mark_drive(row, reason)
    # an alarm that begins only interrupts what was decided before, and so does the open window
    if reason not in (WINDOW_OPEN, VENTILATION, *_ALARMS):
        row.stored_drive = None
        row.return_after_pause = False
        forget_decision(row)
        if reason not in (ALARM_END, WINDOW_CLOSED):
            # the automatic or a button has taken over the shutter
            row.sun_return = None
            if row["manualSince"] is not None:
                row["manualSince"] = None
    if row.sun_start_delay is not None and (
        reason == WINDOW_OPEN or row["currentAction"] in ("down", "middle", "Xmas", "frost", *ALARM_REASONS)
    ):
        cancel_sun_start(adapter, row)


async def _write_info(adapter: Host, current_shutter_settings: ShutterSettings, name_device: str) -> None:
    try:
        await adapter.set_state(
            f"shutters.autoLevel.{name_device}", parse_float(current_shutter_settings["currentHeight"]), True
        )
        await adapter.set_state(f"shutters.autoState.{name_device}", current_shutter_settings["currentAction"], True)
    except Exception as err:  # noqa: BLE001 - as the original
        adapter.log.warning(f"autoState and/or Level for Shutter {name_device} could not be set: {err}")
