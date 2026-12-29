"""Port of src/lib/windowLevel.ts: ventilation height while a window is open or tilted."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any
from weakref import WeakKeyDictionary

from .awning import is_awning
from .blind import ventilates
from .host import LEVEL_TOLERANCE
from .js import is_nan, js_str, loose_eq, norm, parse_float, round_level, to_number, truthy
from .permission import VENTILATION as BY_VENTILATION, why_blocked
from .reasons import VENTILATION
from .set_shutter import set_shutter_state
from .shutter_alarm import check_pending_alarm
from .waits import is_void, start_wait

# a shutter without a new position for this time (milliseconds) does not move
STANDS_STILL = 20000


@dataclass(slots=True)
class WindowDownLevel:
    """Level to drive to while the window is open or tilted."""

    level: float
    tilted: bool


@dataclass(slots=True)
class _PendingWait:
    """A running wait timer and the future of its wait."""

    timer: Any
    resolve: asyncio.Future[bool]


@dataclass(slots=True)
class _ModuleState:
    """Module state of the original, kept per host."""

    timers: dict[str, _PendingWait] = field(default_factory=dict)
    unloaded: bool = False


_STATES: WeakKeyDictionary[Any, _ModuleState] = WeakKeyDictionary()


def _state(adapter: Any) -> _ModuleState:
    state = _STATES.get(adapter)
    if state is None:
        state = _STATES[adapter] = _ModuleState()
    return state


def get_window_down_level(
    current_shutter_settings: Any, current_value: Any, down_action: str
) -> WindowDownLevel | None:
    """Level to use when the window or door is open or tilted, None to keep the standard level."""
    if current_shutter_settings is None or current_shutter_settings["useOpenWindowLevel"] is not True:
        return None

    # an awning does not ventilate
    if is_awning(current_shutter_settings):
        return None

    # an active frost alarm always wins - it is a protective function
    if down_action == "frost":
        return None

    # no window contact configured or no value available
    if not truthy(current_shutter_settings["triggerID"]) or current_value == "" or current_value is None:
        return None

    must_value = js_str(current_shutter_settings["triggerState"])

    # the closed state of the contact is unknown, so the window state cannot be determined
    if must_value == "none":
        return None

    # window is closed - keep the standard level
    if js_str(current_value) == must_value:
        return None

    tilted_state = js_str(current_shutter_settings["triggerStateTilted"])
    tilted = tilted_state != "none" and tilted_state != "undefined" and js_str(current_value) == tilted_state

    configured_level = (
        current_shutter_settings["triggerDriveTildet"] if tilted else current_shutter_settings["triggerDrive"]
    )

    if configured_level is None or configured_level == "":
        return None

    level = parse_float(configured_level)

    if is_nan(level):
        return None

    return WindowDownLevel(level=level, tilted=tilted)


async def _wait_for_window(adapter: Any, shutter_name: str, ms: float) -> bool:
    """Wait and keep the timer so it can be cleared on unload; False while shutting down."""
    timers = _state(adapter).timers
    resolve: asyncio.Future[bool] = asyncio.get_running_loop().create_future()

    def _elapsed() -> None:
        timers.pop(shutter_name, None)
        if not resolve.done():
            resolve.set_result(True)

    timer = adapter.set_timeout(_elapsed, ms)

    # the adapter does not schedule anything anymore while it is shutting down
    if timer is None:
        return False

    # the future is kept as well, so clearing the timers does not leave the wait pending
    timers[shutter_name] = _PendingWait(timer=timer, resolve=resolve)
    return await resolve


async def _get_trigger_value(adapter: Any, current_shutter_settings: Any) -> str:
    """Current value of the window / door contact or an empty string."""
    trigger_state = (
        await adapter.get_foreign_state(current_shutter_settings["triggerID"])
        if current_shutter_settings["triggerID"] != ""
        else None
    )

    return js_str(trigger_state.val) if trigger_state is not None and trigger_state.val is not None else ""


async def _wait_for_position(adapter: Any, current_shutter_settings: Any, closed_level: float) -> bool:
    """Wait until the shutter has finished the drive to the closed position."""
    shutter_state_round = (
        adapter.config["shutterStateRound"] if truthy(adapter.config["shutterStateRound"]) else 1
    )
    run_time = (
        to_number(adapter.config["currentShutterStateTime"]) * 1000
        if truthy(adapter.config["currentShutterStateTime"])
        else 60000
    )

    waited = await _wait_for_window(adapter, current_shutter_settings["shutterName"], run_time)

    if not waited or _state(adapter).unloaded:
        return False

    shutter_state = await adapter.get_foreign_state(current_shutter_settings["name"])

    name = js_str(current_shutter_settings["shutterName"])
    seconds = js_str(norm(run_time / 1000))
    if (
        shutter_state is not None
        and shutter_state.val is not None
        and loose_eq(round_level(parse_float(shutter_state.val), shutter_state_round), closed_level)
    ):
        adapter.log.debug(f"{name} - closed position {js_str(closed_level)}% reached after {seconds}s")
    else:
        adapter.log.debug(
            f"{name} - closed position {js_str(closed_level)}% was not reached within {seconds}s - driving anyway"
        )

    return True


async def _was_stopped(adapter: Any, row: Any, closed_level: float, started: int) -> bool:
    """Somebody stopped the shutter on its way or sent it somewhere else.

    It has moved since the start of the wait, but stands still at another position. Without any new position the device
    may just not report one, and a slow shutter is still moving.
    """
    state = await adapter.get_foreign_state(row["name"])
    if state is None or state.val is None:
        return False
    level = parse_float(state.val)
    if is_nan(level) or abs(level - closed_level) <= LEVEL_TOLERANCE:
        return False
    return started < state.lc <= adapter.now_ms() - STANDS_STILL


async def drive_window_level(
    adapter: Any,
    shutter_settings: list[Any],
    current_shutter_settings: Any,
    closed_level: float,
    down_action: str,
    name_device: str,
) -> None:
    """Drive to the ventilation height after an automatic mode has closed the shutter."""
    try:
        window_down = get_window_down_level(
            current_shutter_settings,
            await _get_trigger_value(adapter, current_shutter_settings),
            down_action,
        )

        if window_down is None:
            return

        name = js_str(current_shutter_settings["shutterName"])
        level = js_str(window_down.level)

        # a blind ventilates with its slats, also at the closed position
        only_slats = ventilates(current_shutter_settings, closed_level, down_action)
        if loose_eq(window_down.level, closed_level) and not only_slats:
            adapter.log.debug(f"{name} - ventilation height {level}% is the closed position - nothing to do")
            return

        adapter.log.info(
            f"{name}: window is {'tilted' if window_down.tilted else 'open'} - driving to {level}% "
            f"after reaching {js_str(closed_level)}%"
        )

        wait = start_wait()
        started = adapter.now_ms()
        waited = await _wait_for_position(adapter, current_shutter_settings, closed_level)

        # the adapter is shutting down - the shutter stays where it is
        if not waited or _state(adapter).unloaded:
            return

        # the window can have been closed while the shutter was moving - then it stays closed
        window_down = get_window_down_level(
            current_shutter_settings, await _get_trigger_value(adapter, current_shutter_settings), down_action
        )

        if window_down is None:
            adapter.log.info(f"{name}: window was closed while driving - staying at {js_str(closed_level)}%")
            return

        # or tilted instead of open
        level = js_str(window_down.level)
        if (
            is_void(current_shutter_settings, wait)
            or (loose_eq(window_down.level, closed_level) and not only_slats)
            or await _was_stopped(adapter, current_shutter_settings, closed_level, started)
            or await check_pending_alarm(adapter, current_shutter_settings)
            or await why_blocked(adapter, current_shutter_settings, BY_VENTILATION, opening=True) is not None
        ):
            adapter.log.debug(f"{name} - alarm, pause or a newer drive - no drive to the ventilation height")
            return

        shutter_state_round = (
            adapter.config["shutterStateRound"] if truthy(adapter.config["shutterStateRound"]) else 1
        )
        shutter_state = await adapter.get_foreign_state(current_shutter_settings["name"])

        if (
            shutter_state is not None
            and shutter_state.val is not None
            and loose_eq(round_level(parse_float(shutter_state.val), shutter_state_round), window_down.level)
            and not only_slats
        ):
            adapter.log.debug(f"{name} - already at the ventilation height {level}%")
            return

        # The shutter has just been at the closed position, so that is its old height now. The status check
        # of main.ts compares the reported position against currentHeight and oldHeight and treats a position
        # that matches neither as a manual drive.
        current_shutter_settings["oldHeight"] = closed_level

        # the darkening height stays in triggerHeight, so triggerChange drives to it once the window is closed
        current_shutter_settings["currentHeight"] = window_down.level
        current_shutter_settings["currentAction"] = "triggered"

        await set_shutter_state(
            adapter,
            shutter_settings,
            current_shutter_settings,
            window_down.level,
            name_device,
            "Window open #30", reason=VENTILATION)
    except Exception as err:  # noqa: BLE001 - as in the original
        adapter.log.error(f"exception catch driveWindowLevel [{err}]")


def clear_window_level_timers(adapter: Any) -> None:
    """Clear all running wait timers and stop pending drives."""
    state = _state(adapter)
    state.unloaded = True

    for pending in list(state.timers.values()):
        adapter.clear_timeout(pending.timer)
        if not pending.resolve.done():
            pending.resolve.set_result(False)

    state.timers.clear()
