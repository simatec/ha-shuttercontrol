"""Travels of awnings: tilt to the middle, drive, tilt to the target. Each awning has at most one running sequence.

The rules:

* An awning that can be tilted never starts to travel before its tilt is in the middle position. Entities that do not
  tell their real tilt get the whole waiting time instead.
* If the middle is not reached after two attempts, the travel is skipped with a warning. Only an alarm that protects
  the awning (wind, rain, fire) retracts it nevertheless: an extended awning in a storm is the greater danger.
* No other tilt than the middle is sent before the awning has stopped at its target.
* A new command replaces the running sequence at once. Commands that were already sent cannot be taken back, so the
  new sequence takes into account what the previous one left behind.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from homeassistant.components.cover import (
    ATTR_CURRENT_POSITION,
    ATTR_CURRENT_TILT_POSITION,
    ATTR_POSITION,
    ATTR_TILT_POSITION,
    DOMAIN as COVER_DOMAIN,
    CoverEntityFeature,
    CoverState,
)
from homeassistant.const import (
    ATTR_ASSUMED_STATE,
    ATTR_ENTITY_ID,
    ATTR_SUPPORTED_FEATURES,
    SERVICE_SET_COVER_POSITION,
    SERVICE_SET_COVER_TILT_POSITION,
    STATE_UNAVAILABLE,
)
from homeassistant.core import HomeAssistant, State as HassState, callback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .core.awning import (
    FORCED_ACTIONS,
    LEVEL_TOLERANCE,
    awning_number,
    tilt_middle,
    tilt_target,
)
from .core.js import is_finite, js_round, js_str, norm, parse_float
from .core.types import ShutterSettings
from .foreign import is_cover, is_moving, state_value

if TYPE_CHECKING:
    from .hass_host import HassHost

# a tilt this close (percent of the range) to the requested one is the requested one
TILT_TOLERANCE = 3
TILT_ATTEMPTS = 2
# the target has to be reported this long: some covers report it before they tell that they are moving (seconds)
TRAVEL_SETTLE = 2
# a cover without positions pauses when it changes its direction (seconds)
STOP_SETTLE = 5
# stopped somewhere else, probably by the user (seconds)
INTERRUPTED = 10

# result of a check: nothing yet, or how long it has to last and what it means
type _Outcome = tuple[float, Any] | None


def _available(state: HassState | None) -> bool:
    return state is not None and state.state != STATE_UNAVAILABLE


def _features(state: HassState | None) -> int:
    return 0 if state is None else int(state.attributes.get(ATTR_SUPPORTED_FEATURES) or 0)


def _number(value: Any) -> float | None:
    return value if is_finite(value) else None


@dataclass(frozen=True, slots=True)
class TiltAxis:
    """How the tilt of an awning is read and set: tilt or position of a cover, or the value of a number."""

    entity_id: str
    kind: str

    def value(self, state: HassState | None) -> float | None:
        """Reported tilt."""
        if not _available(state):
            return None
        if self.kind == "number":
            return _number(state_value(state))
        attribute = ATTR_CURRENT_TILT_POSITION if self.kind == "tilt" else ATTR_CURRENT_POSITION
        return _number(state.attributes.get(attribute))

    def is_measured(self, state: HassState | None) -> bool:
        """The value comes from the device. A number entity repeats the setpoint, an assumed state is a guess."""
        return self.kind != "number" and self.value(state) is not None and not state.attributes.get(ATTR_ASSUMED_STATE)

    def near(self, state: HassState | None, target: float) -> bool:
        """The reported tilt is the target."""
        value = self.value(state)
        return value is not None and self.same(state, value, target)

    def same(self, state: HassState | None, left: float, right: float) -> bool:
        """Both are the same tilt."""
        attributes = {} if state is None else state.attributes
        low, high = _number(attributes.get("min")), _number(attributes.get("max"))
        span = high - low if self.kind == "number" and low is not None and high is not None else 100
        return abs(left - right) <= TILT_TOLERANCE * span / 100

    def command(self, value: float) -> tuple[str, str, dict[str, Any]]:
        """Service call for a tilt."""
        data: dict[str, Any] = {ATTR_ENTITY_ID: self.entity_id}
        if self.kind == "number":
            return self.entity_id.split(".", 1)[0], "set_value", {**data, "value": value}
        percent = max(0, min(100, int(js_round(value))))
        if self.kind == "tilt":
            return COVER_DOMAIN, SERVICE_SET_COVER_TILT_POSITION, {**data, ATTR_TILT_POSITION: percent}
        return COVER_DOMAIN, SERVICE_SET_COVER_POSITION, {**data, ATTR_POSITION: percent}


def tilt_axis(hass: HomeAssistant, row: ShutterSettings) -> TiltAxis | None:
    """Return the tilt of an awning, None if it cannot be tilted."""
    entity_id = row["awningTiltEntity"] or row["name"]
    state = hass.states.get(entity_id)
    if entity_id != row["name"]:
        if not is_cover(entity_id):
            return TiltAxis(entity_id, "number")
        # e.g. a second motor, whose position is the tilt
        return TiltAxis(entity_id, "tilt" if _features(state) & CoverEntityFeature.SET_TILT_POSITION else "position")
    if is_cover(entity_id) and _features(state) & CoverEntityFeature.SET_TILT_POSITION:
        return TiltAxis(entity_id, "tilt")
    return None


@dataclass(slots=True)
class _Run:
    """A running sequence."""

    row: ShutterSettings
    # None: only tilt
    level: Any
    tilt: float
    force: bool = False
    # the previous sequence was interrupted while it travelled, so the tilt is in the middle and the motor is on
    travelling: bool = False
    # "middle" -> "travel" -> "tilt"
    phase: str = "middle"
    # level before the command
    previous: Any = None
    task: asyncio.Task[Any] | None = field(default=None, repr=False)

    @property
    def entity_id(self) -> str:
        return self.row["name"]

    @property
    def name(self) -> str:
        return js_str(self.row["shutterName"])


@dataclass(slots=True)
class _SentTilt:
    """The last tilt that was sent to an entity."""

    value: float
    time: float
    call: asyncio.Task[bool]


class AwningDriver:
    """All sequences of a host."""

    def __init__(self, hass: HomeAssistant, host: HassHost) -> None:
        """Initialize without any sequence."""
        self.hass = hass
        self.host = host
        self._runs: dict[str, _Run] = {}
        self._sent: dict[str, _SentTilt] = {}
        self._stopped = False

    # ---- commands -----------------------------------------------------------------------------------

    @callback
    def drive(self, row: ShutterSettings, level: float, action: Any, previous: Any) -> None:
        """Drive an awning. `previous` is its level before this command."""
        if self._stopped:
            return
        force = action in FORCED_ACTIONS
        tilt = tilt_target(row, action)
        old = self._runs.get(row["name"])
        if old is not None and old.level == level and old.phase != "tilt":
            # on its way already: only what comes afterwards may be different, the waiting does not start again
            old.tilt, old.force = tilt, old.force or force
            return
        travelling = self._cancel(row["name"])
        if old is not None and old.level is not None and old.phase == "middle":
            previous = old.previous
        self._start(_Run(row, level, tilt, force, travelling, previous=previous))

    @callback
    def tilt(self, row: ShutterSettings, value: float) -> None:
        """Tilt an awning now, or at the end of the running travel."""
        if self._stopped or tilt_axis(self.hass, row) is None:
            return
        old = self._runs.get(row["name"])
        if old is not None and old.phase != "tilt":
            old.tilt = value
            return
        self._cancel(row["name"])
        self._start(_Run(row, None, value))

    @callback
    def holds(self, entity_id: str) -> bool:
        """The travel was requested but not sent yet: the reports of the entity are not the result of it."""
        run = self._runs.get(entity_id)
        return run is not None and run.level is not None and run.phase == "middle"

    @callback
    def interrupt(self, entity_id: str) -> None:
        """The user stops the awning: nothing else is sent, a travel that was not sent does not take place."""
        held, run = self.holds(entity_id), self._runs.get(entity_id)
        self._cancel(entity_id)
        if held:
            self.host.awning_skipped(entity_id, run.previous)

    @callback
    def stop(self) -> None:
        """Cancel everything. Travels that were not sent yet do not take place."""
        self._stopped = True
        for entity_id in list(self._runs):
            self.interrupt(entity_id)

    @callback
    def _start(self, run: _Run) -> None:
        self._runs[run.entity_id] = run
        run.task = self.host.create_task(self._execute(run), f"awning {run.entity_id}")
        if run.task is None or run.task.done():
            self._forget(run)

    @callback
    def _cancel(self, entity_id: str) -> bool:
        """End a sequence. Returns True if the awning is travelling because of it."""
        run = self._runs.pop(entity_id, None)
        if run is None:
            return False
        if run.task is not None:
            run.task.cancel()
        return run.phase == "travel" or (run.phase == "middle" and run.travelling)

    @callback
    def _forget(self, run: _Run) -> None:
        if self._runs.get(run.entity_id) is run:
            del self._runs[run.entity_id]

    # ---- sequence -----------------------------------------------------------------------------------

    async def _execute(self, run: _Run) -> None:
        try:
            if run.level is not None and not await self._travel(run):
                return
            await self._tilt(run)
        finally:
            self._forget(run)

    async def _travel(self, run: _Run) -> bool:
        """Travel with the middle tilt. Returns True if the awning is at its target and may be tilted."""
        log = self.host.log
        entity_id = run.entity_id
        if not await self._until_available(run):
            log.warning("%s: %s is not available - the travel to %s%% is skipped", run.name, entity_id, run.level)
            self._skip(run)
            return False
        if not run.travelling and self._is_there(run):
            run.phase = "tilt"
            self.host.awning_arrived(entity_id)
            return True
        if not await self._middle(run):
            if not run.force:
                log.warning(
                    "%s: the tilt does not reach the middle position %s - the travel to %s%% is skipped",
                    run.name,
                    tilt_middle(run.row),
                    run.level,
                )
                self._skip(run)
                return False
            log.warning(
                "%s: the tilt does not reach the middle position %s - the awning is retracted nevertheless "
                "because of the alarm",
                run.name,
                tilt_middle(run.row),
            )
        run.phase = "travel"
        if not self.host.awning_travel(entity_id, run.level):
            self._skip(run)
            return False
        if tilt_axis(self.hass, run.row) is None:
            return False  # nothing to do afterwards
        if not await self._until_arrived(run):
            log.warning("%s did not reach %s%% - the tilt stays in the middle position", run.name, run.level)
            return False
        run.phase = "tilt"
        return True

    @callback
    def _skip(self, run: _Run) -> None:
        self._forget(run)
        self.host.awning_skipped(run.entity_id, run.previous)

    async def _until_available(self, run: _Run) -> bool:
        """Wait for the entity. An alarm waits as long as necessary, the awning is still in danger."""

        def check() -> _Outcome:
            return (0, True) if _available(self.hass.states.get(run.entity_id)) else None

        if await self._until([run.entity_id], check, self._tilt_wait(run)):
            return True
        if not run.force:
            return False
        self.host.log.warning(
            "%s: %s is not available - the awning is retracted as soon as it is", run.name, run.entity_id
        )
        return bool(await self._until([run.entity_id], check, None))

    def _tilt_wait(self, run: _Run) -> float:
        return max(awning_number(run.row, "awningTiltWait"), 0)

    async def _middle(self, run: _Run) -> bool:
        """Bring the tilt into the middle position."""
        if (axis := tilt_axis(self.hass, run.row)) is None:
            return True
        middle, wait = tilt_middle(run.row), self._tilt_wait(run)
        states = self.hass.states
        state = states.get(axis.entity_id)
        if run.travelling and (axis.near(state, middle) or not axis.is_measured(state)):
            return True
        # another tilt may have been sent just now, then the entity still reports the old one
        uncertain = self._is_tilting(axis, middle, wait)
        if axis.near(state, middle) and not uncertain:
            age = (dt_util.utcnow() - state.last_changed).total_seconds()
            if axis.is_measured(state) or age >= wait:
                return True

        moved = False

        def check() -> _Outcome:
            nonlocal moved
            current = states.get(axis.entity_id)
            if not axis.is_measured(current):
                return None
            if not axis.near(current, middle):
                moved = True
                return None
            return (0, True) if moved or not uncertain else None

        for _ in range(TILT_ATTEMPTS):
            sent = self._send_tilt(axis, middle)
            if await self._until([axis.entity_id], check, wait):
                return True
            # the time is over: without a measured tilt this is all that can be known
            state = states.get(axis.entity_id)
            failed = sent.call.done() and not sent.call.result()
            if _available(state) and not failed and (axis.value(state) is None or axis.near(state, middle)):
                return True
        return False

    def _is_tilting(self, axis: TiltAxis, target: float, wait: float) -> bool:
        """A tilt to somewhere else was sent and it is not known whether it is finished."""
        sent = self._sent.get(axis.entity_id)
        if sent is None or self.hass.loop.time() - sent.time >= wait:
            return False
        state = self.hass.states.get(axis.entity_id)
        if axis.same(state, sent.value, target):
            return False
        return not (axis.is_measured(state) and axis.near(state, sent.value))

    def _is_there(self, run: _Run) -> bool:
        """The awning is known to be at the target already."""
        state = self.hass.states.get(run.entity_id)
        if state is None or is_moving(state) or state.attributes.get(ATTR_ASSUMED_STATE):
            return False
        if not is_cover(run.entity_id):
            age = (dt_util.utcnow() - state.last_changed).total_seconds()
            return state_value(state) == run.level and age >= self._travel_time(run)
        if _number(state.attributes.get(ATTR_CURRENT_POSITION)) is None:
            # "open" can be anywhere
            return state.state == CoverState.CLOSED and self._goal(run, state) == 0
        return state_value(state) == self._goal(run, state)

    @staticmethod
    def _goal(run: _Run, state: HassState) -> float:
        """Position the entity will report."""
        if is_cover(run.entity_id) and not _features(state) & CoverEntityFeature.SET_POSITION:
            return 100 if run.level >= 50 else 0
        return run.level

    def _travel_time(self, run: _Run) -> float:
        return max(awning_number(run.row, "awningTravelTime"), 0)

    async def _until_arrived(self, run: _Run) -> bool:
        """Wait for the end of the travel."""
        states = self.hass.states
        moved = False

        def known(state: HassState | None) -> bool:
            return (
                _available(state)
                and is_cover(run.entity_id)
                and _number(state.attributes.get(ATTR_CURRENT_POSITION)) is not None
                and not state.attributes.get(ATTR_ASSUMED_STATE)
            )

        def near(state: HassState) -> bool:
            rounding = parse_float(self.host.config["shutterStateRound"])
            tolerance = max(LEVEL_TOLERANCE, rounding) if is_finite(rounding) else LEVEL_TOLERANCE
            return abs(state_value(state) - self._goal(run, state)) <= tolerance

        def check() -> _Outcome:
            nonlocal moved
            state = states.get(run.entity_id)
            if not _available(state):
                return None
            if is_moving(state):
                moved = True
                return None
            if known(state):
                if near(state):
                    return TRAVEL_SETTLE, True
                return (INTERRUPTED, False) if moved else None
            return (STOP_SETTLE, True) if moved else None

        result = await self._until([run.entity_id], check, self._travel_time(run))
        if result is not None:
            return bool(result)
        state = states.get(run.entity_id)
        if not _available(state) or is_moving(state):
            return False
        # without a position the time is all that can be known
        return near(state) if known(state) else True

    async def _tilt(self, run: _Run) -> None:
        """Tilt to the target. The awning does not travel now."""
        run.phase = "tilt"
        if (axis := tilt_axis(self.hass, run.row)) is None:
            return
        states = self.hass.states

        def check() -> _Outcome:
            state = states.get(run.entity_id)
            return None if state is None or is_moving(state) else (0, True)

        # moved by somebody else
        if not await self._until([run.entity_id], check, self._travel_time(run)):
            self.host.log.warning("%s is still moving - it is not tilted", run.name)
            return
        state = states.get(axis.entity_id)
        if axis.near(state, run.tilt) and not self._is_tilting(axis, run.tilt, self._tilt_wait(run)):
            return
        if axis.value(state) is None and (sent := self._sent.get(axis.entity_id)) and sent.value == run.tilt:
            return
        self._send_tilt(axis, run.tilt)

    @callback
    def _send_tilt(self, axis: TiltAxis, value: float) -> _SentTilt:
        """Send a tilt. The call is not cancelled with the sequence, half a command helps nobody."""
        domain, service, data = axis.command(norm(value))
        self.host.log.debug("%s: tilt %s", axis.entity_id, value)

        async def call() -> bool:
            try:
                await self.hass.services.async_call(domain, service, data, blocking=True)
            except Exception as err:  # noqa: BLE001 - errors of any integration end up here
                self.host.log.error("%s cannot be tilted to %s: %s", axis.entity_id, value, err or type(err).__name__)
                return False
            return True

        task = self.hass.async_create_task(call(), f"{DOMAIN} tilt {axis.entity_id}")
        sent = self._sent[axis.entity_id] = _SentTilt(value, self.hass.loop.time(), task)
        return sent

    # ---- waiting ------------------------------------------------------------------------------------

    async def _until(self, entity_ids: Iterable[str], check: Callable[[], _Outcome], seconds: float | None) -> Any:
        """Wait until the check has a result for the time it demands. None: the seconds are over."""
        loop = self.hass.loop
        wake = asyncio.Event()
        expired = settled = False
        pending: _Outcome = None
        settle: asyncio.TimerHandle | None = None

        def on_expired() -> None:
            nonlocal expired
            expired = True
            wake.set()

        def on_settled() -> None:
            nonlocal settled
            settled = True
            wake.set()

        # every change is checked at once, a short movement must not be missed
        def on_change(_event: Any = None) -> None:
            nonlocal pending, settle, settled
            outcome = check()
            if outcome == pending:
                return
            pending, settled = outcome, False
            if settle is not None:
                settle.cancel()
                settle = None
            if outcome is not None:
                if outcome[0]:
                    settle = loop.call_later(outcome[0], on_settled)
                else:
                    on_settled()

        unsub = async_track_state_change_event(self.hass, entity_ids, callback(on_change))
        deadline = None if seconds is None else loop.call_later(seconds, on_expired)
        try:
            on_change()
            while True:
                if settled and pending is not None:
                    return pending[1]
                if expired:
                    return None
                wake.clear()
                await wake.wait()
        finally:
            unsub()
            for timer in (deadline, settle):
                if timer is not None:
                    timer.cancel()
