"""Slats of venetian blinds: turned when the travel is over. Each blind has at most one running sequence.

The position is driven like the one of a shutter (hass_host.py). A travel changes the slats of most motors, so the tilt
is sent afterwards. The rules:

* The tilt waits until the blind stands still. The time of the setting `blindTiltWait` only decides for a blind that
  does not report its movement: one that is still moving then is waited for longer.
* A tilt of a person is carried out wherever the blind stops, the one of the automatic only at its position.
* A new command replaces what is left of the sequence. A blind that was stopped or sent somewhere else on its way is not
  tilted at all.
* Turning the slats changes the position a little, and some blinds tell that they open or close. As long as this lasts,
  it is no movement.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from homeassistant.components.cover import ATTR_CURRENT_POSITION, CoverEntityFeature, CoverState
from homeassistant.const import ATTR_ASSUMED_STATE
from homeassistant.core import HomeAssistant, State as HassState, callback

from .core.blind import travel_wait
from .core.host import LEVEL_TOLERANCE
from .core.js import is_finite, js_str, parse_float
from .core.level import level_tolerance
from .core.types import ShutterSettings
from .foreign import is_cover, is_moving, state_value
from .tilt import Outcome, SentTilt, TiltAxis, available, features, number, send_tilt, tilt_axis, wait_until

if TYPE_CHECKING:
    from .hass_host import HassHost

# the target has to be reported this long: some covers report it before they tell that they are moving (seconds)
TRAVEL_SETTLE = 2
# a blind that still moves after `blindTiltWait` is waited for this many times as long
LONGEST_WAIT = 5
# the same for a cover that is only close to its target and does not tell that it is moving
SILENT_SETTLE = 5
# a cover without positions pauses when it changes its direction (seconds)
STOP_SETTLE = 5
# stands still somewhere else, probably stopped by a person (seconds)
INTERRUPTED = 10

# longest time for turning the slats (seconds), and how often it is tried
TURN_TIME = 20
TURN_ATTEMPTS = 2
# the slats have the requested tilt: position and state may still change this long (seconds) ...
TURN_SETTLE = 3
# ... and if nobody knows whether the tilt is measured
GUESSED_SETTLE = 10
# turning the slats may change the position this much (percent)
TILT_SHIFT = 10

# a tilt that was not sent because of a restart is made up for this long (seconds)
RESUME_WITHIN = 900


def has_position(state: HassState | None) -> bool:
    """The cover reports a position, not only whether it is closed."""
    return state is not None and number(state.attributes.get(ATTR_CURRENT_POSITION)) is not None


def goal_of(level: float, state: HassState) -> float:
    """Position the entity will report for a level."""
    if not features(state) & CoverEntityFeature.SET_POSITION:
        return 100 if level >= 50 else 0
    return level


@dataclass(slots=True)
class _Run:
    """A running sequence."""

    row: ShutterSettings
    # requested position, None: the slats are turned wherever the blind stops
    level: Any
    # None: the slats are not touched
    tilt: float | None
    # the position was sent with it
    travels: bool = False
    # wait for the end of a travel, otherwise the slats are turned at once
    waits: bool = False
    call: asyncio.Task[bool] | None = field(default=None, repr=False)
    # "travel" -> "tilt"
    phase: str = "travel"
    # the tilt has changed during the travel, so the entity measures it
    turned: bool = False
    # other slats were requested just now, the reported tilt is not reliable
    uncertain: bool = False
    # position at the begin of the tilt
    position: Any = None
    # requested by a person: the blind may stop anywhere
    free: bool = False
    # a person has intervened: the tilt is not sent again
    once: bool = False
    # continued after a restart: the tilt was already sent
    resumed: bool = False
    task: asyncio.Task[Any] | None = field(default=None, repr=False)
    commanded: bool = False
    report: Callable[[], None] | None = field(default=None, repr=False)

    @property
    def entity_id(self) -> str:
        return self.row["name"]

    @property
    def name(self) -> str:
        return js_str(self.row["shutterName"])


class BlindDriver:
    """All sequences of a host."""

    def __init__(self, hass: HomeAssistant, host: HassHost) -> None:
        """Initialize without any sequence."""
        self.hass = hass
        self.host = host
        self._runs: dict[str, _Run] = {}
        # last tilt that was sent, forgotten with the next travel
        self._sent: dict[str, SentTilt] = {}
        # service call of the last travel
        self._calls: dict[str, asyncio.Task[bool]] = {}
        # position after the slats were turned by a command, and their tilt
        self._rests: dict[str, tuple[Any, float | None]] = {}
        self._warned: set[str] = set()
        # what the previous run left behind, and what this one leaves
        self._left: dict[str, dict[str, Any]] = {}
        self._stopped = False

    # ---- commands -----------------------------------------------------------------------------------

    @callback
    def drive(self, row: ShutterSettings, level: float, tilt: float | None, call: asyncio.Task[bool] | None) -> None:
        """The position was sent, `call`: its service call. The slats follow."""
        self.cancel(row["name"])
        if self._stopped or call is None:
            return
        self._calls[row["name"]] = call
        self._sent.pop(row["name"], None)
        self._rests.pop(row["name"], None)
        self._start(_Run(row, level, tilt, travels=True, waits=True, call=call, commanded=True))

    @callback
    def tilt(self, row: ShutterSettings, level: Any, value: float | None, *, free: bool = False) -> bool:
        """Turn the slats at this position, now or at the end of the travel. Returns False if nothing has to be done.

        `free`: a person wants it, wherever the blind stops. `level` is None if its target is not known.
        """
        entity_id = row["name"]
        if self._stopped:
            return False
        old = self._runs.get(entity_id)
        if old is not None and old.phase == "travel" and old.level == level:
            old.free = free
            changed = old.tilt != value
            old.tilt = value
            if changed:
                old.commanded, old.report = False, None
            return changed and value is not None and self._axis(row) is not None
        if value is None or (old is not None and old.tilt == value and not old.resumed):
            return False
        self.cancel(entity_id)
        run = _Run(row, level, value, waits=self.host.is_travelling(entity_id), uncertain=old is not None, free=free)
        self._start(run)
        return run.commanded or self._runs.get(entity_id) is run

    @callback
    def report_drive(self, entity_id: str, report: Callable[[], None]) -> None:
        """Call `report` when the movement requested last has begun: with the travel, or with the tilt without one."""
        run = self._runs.get(entity_id)
        if run is None or run.commanded:
            report()
        else:
            run.report = report

    @callback
    def cancel(self, entity_id: str) -> None:
        """End a sequence, a tilt that was not sent yet does not take place."""
        if (run := self._runs.pop(entity_id, None)) is not None and run.task is not None:
            run.task.cancel()

    @callback
    def interrupt(self, entity_id: str) -> None:
        """A person stops the blind. Slats that turn already are still watched."""
        if self.is_tilting(entity_id):
            self._runs[entity_id].once = True
        else:
            self.cancel(entity_id)

    @callback
    def is_refused(self, entity_id: str) -> bool:
        """The last travel was refused by the entity."""
        call = self._calls.get(entity_id)
        return call is not None and call.done() and not call.result()

    @callback
    def is_tilting(self, entity_id: str) -> bool:
        """The slats are turning: small changes of the position belong to it."""
        run = self._runs.get(entity_id)
        return run is not None and run.phase == "tilt" and (run.commanded or run.resumed)

    @callback
    def is_rest(self, entity_id: str, value: float, tilt: float | None, tolerance: float) -> bool:
        """The blind is where it was after its slats had been turned to this tilt."""
        position, turned = self._rests.get(entity_id, (None, None))
        return is_finite(position) and abs(value - position) <= tolerance and tilt in (None, turned)

    @callback
    def is_shift(self, entity_id: str, value: Any) -> bool:
        """A position that is reported while the slats turn is the result of it."""
        run = self._runs[entity_id]
        if not has_position(self.hass.states.get(entity_id)):
            # it only tells whether it is open, and it can be open because of its slats
            return True
        return not (is_finite(value) and is_finite(run.position)) or abs(value - run.position) <= TILT_SHIFT

    # ---- restart ------------------------------------------------------------------------------------

    @callback
    def stop(self) -> None:
        """Cancel everything, nothing is sent any more."""
        self._left = self.pending()
        self._stopped = True
        for entity_id in list(self._runs):
            self.cancel(entity_id)

    @callback
    def pending(self) -> dict[str, dict[str, Any]]:
        """Sequences that are not finished, for the next run."""
        if self._stopped:
            return self._left
        now = self.host.now_ms()
        return {
            entity_id: {"level": run.level, "tilt": run.tilt, "sent": run.phase == "tilt", "time": now}
            for entity_id, run in self._runs.items()
            if run.tilt is not None and run.level is not None
        }

    @callback
    def load(self, data: dict[str, dict[str, Any]]) -> None:
        """Sequences of the previous run."""
        self._left = dict(data)

    @callback
    def resume(self) -> None:
        """Continue after a restart. Called before the core starts, a new decision replaces it."""
        left, self._left = self._left, {}
        for entity_id, data in left.items():
            row = self.host.blind(entity_id)
            cached = self.host.foreign.get(entity_id)
            if row is None or cached is None or cached.val != data["level"]:
                continue
            if data["sent"]:
                # only wait until the position does not change any more
                self._start(_Run(row, data["level"], data["tilt"], phase="tilt", position=cached.val, resumed=True))
            elif self.host.now_ms() - data["time"] <= RESUME_WITHIN * 1000:
                self._start(_Run(row, data["level"], data["tilt"], waits=True, travels=True))

    # ---- sequence -----------------------------------------------------------------------------------

    @callback
    def _start(self, run: _Run) -> None:
        self._runs[run.entity_id] = run
        run.task = self.host.create_task(self._execute(run), f"blind {run.entity_id}")
        if run.task is None or run.task.done():
            self._forget(run)

    @callback
    def _forget(self, run: _Run) -> None:
        if self._runs.get(run.entity_id) is run:
            del self._runs[run.entity_id]

    async def _execute(self, run: _Run) -> None:
        if run.resumed:
            await self._until_turned(run)
        elif (run.waits and not await self._until_still(run)) or not await self._turn(run):
            self._forget(run)
            return
        self._forget(run)
        self._rests[run.entity_id] = (state_value(self.hass.states.get(run.entity_id)), run.tilt)
        self.host.blind_turned(run.entity_id)

    async def _until_still(self, run: _Run) -> bool:
        """Wait for the end of the travel. Returns True if the slats may be turned."""
        states = self.hass.states
        loop = self.hass.loop
        axis = tilt_axis(self.hass, run.row)
        entity_id = run.entity_id
        start = state_value(states.get(entity_id))
        start_tilt = None if axis is None else axis.value(states.get(axis.entity_id))
        driven = False
        last, last_change = start, loop.time()

        def check() -> Outcome:
            nonlocal driven, start_tilt, last, last_change
            if axis is not None and (tilt := axis.value(states.get(axis.entity_id))) is not None:
                run.turned = run.turned or (start_tilt is not None and tilt != start_tilt)
                start_tilt = tilt if start_tilt is None else start_tilt
            state = states.get(entity_id)
            if not available(state):
                return None
            value = state_value(state)
            if value != last:
                last, last_change = value, loop.time()
            if is_moving(state):
                driven = True
                return None
            if run.travels and not run.free and self.is_refused(entity_id):
                return 0, False, None
            if run.level is None:
                return TRAVEL_SETTLE if driven or value == start else SILENT_SETTLE, True, value
            if not self._is_known(state):
                return (STOP_SETTLE, True, None) if driven else None
            if self._is_near(run, state):
                exact = value == goal_of(run.level, state)
                return TRAVEL_SETTLE if driven or exact else SILENT_SETTLE, True, value
            if run.free and driven:
                return STOP_SETTLE, True, value
            return (INTERRUPTED, run.free, value) if driven or value != start else None

        def travels() -> bool:
            """The movement goes on, so its end will be reported."""
            state = states.get(entity_id)
            if not available(state):
                return False
            silent = self._is_known(state) and last != start and loop.time() - last_change < INTERRUPTED
            return is_moving(state) or silent

        entities = [entity_id] if axis is None else list({entity_id, axis.entity_id})
        seconds = travel_wait(run.row)
        result = await wait_until(self.hass, entities, check, seconds, run.call)
        if result is None and travels():
            result = await wait_until(self.hass, entities, check, seconds * (LONGEST_WAIT - 1), run.call)
        state = states.get(entity_id)
        if result is None:
            result = available(state)
            if run.free:
                pass
            elif result and is_moving(state):
                result = self._comes_closer(run, state)
            elif result and self._is_known(state) and not self._is_near(run, state):
                # a cover that does not tell that it is moving may still be on its way
                result = not driven and last != start and loop.time() - last_change < INTERRUPTED
        elif result and (run.free or self._is_known(state)):
            self.host.blind_arrived(entity_id)
        if not result and run.tilt is not None:
            self.host.log.debug("%s did not reach %s%% - the slats are not turned", run.name, run.level)
        return bool(result)

    async def _turn(self, run: _Run) -> bool:
        """Turn the slats. Returns False if nothing was sent."""
        if run.tilt is None or (axis := self._axis(run.row)) is None:
            return False
        states = self.hass.states
        state = states.get(axis.entity_id)
        if not available(state):

            def check() -> Outcome:
                return (0, True, None) if available(states.get(axis.entity_id)) else None

            if not await wait_until(self.hass, [axis.entity_id], check, travel_wait(run.row)):
                self.host.log.warning("%s: %s is not available - the slats are not turned", run.name, axis.entity_id)
                return False
            state = states.get(axis.entity_id)
        # it can have been replaced while the entity was not available
        if (wanted := run.tilt) is None:
            return False
        before = axis.value(state)
        if not run.uncertain:
            if before is None:
                # without a report only the last command tells the tilt
                sent = self._sent.get(run.entity_id)
                if sent is not None and sent.value == wanted and sent.confirmed:
                    return False
            elif axis.near(state, wanted) and (run.turned or not run.travels):
                if run.travels:
                    # requested during the travel, that has turned the slats already
                    self._commanded(run)
                return False

        run.phase = "tilt"
        run.position = state_value(states.get(run.entity_id))
        for _ in range(TURN_ATTEMPTS):
            sent = self._sent[run.entity_id] = send_tilt(self.hass, self.host.log, axis, wanted)
            self._commanded(run)
            if await self._until_turned(run, sent) is not None:
                break
            state = states.get(axis.entity_id)
            # Some motors ignore a command directly after a travel. Slats that have moved were turned by somebody else
            if run.once or not axis.is_measured(state) or axis.value(state) != before or self._is_moving(run):
                break
        return True

    async def _until_turned(self, run: _Run, sent: SentTilt | None = None) -> bool | None:
        """Wait until the slats have their tilt and the position does not change any more. None: the time is over."""
        states = self.hass.states
        axis = tilt_axis(self.hass, run.row)
        entities = list({run.entity_id} if axis is None else {run.entity_id, axis.entity_id})

        def check() -> Outcome:
            state = states.get(run.entity_id)
            if sent is not None and sent.call.done() and not sent.confirmed:
                return 0, False, None
            if not available(state) or is_moving(state):
                return None
            position = state_value(state)
            tilt_state = None if axis is None else states.get(axis.entity_id)
            if axis is None or not axis.is_measured(tilt_state):
                return GUESSED_SETTLE, True, position
            if not axis.near(tilt_state, run.tilt):
                return None
            return TURN_SETTLE, True, (position, axis.value(tilt_state))

        return await wait_until(self.hass, entities, check, TURN_TIME, None if sent is None else sent.call)

    @staticmethod
    @callback
    def _commanded(run: _Run) -> None:
        run.commanded = True
        if run.report is not None:
            report, run.report = run.report, None
            report()

    # ---- the entity ---------------------------------------------------------------------------------

    @callback
    def _axis(self, row: ShutterSettings) -> TiltAxis | None:
        """How the slats are turned. One warning for a blind that cannot be tilted."""
        axis = tilt_axis(self.hass, row)
        state = self.hass.states.get(row["name"] if axis is None else axis.entity_id)
        settable = CoverEntityFeature.SET_TILT_POSITION | CoverEntityFeature.SET_POSITION
        if axis is not None and state is not None and (axis.kind == "number" or features(state) & settable):
            return axis
        if not available(state) and state is not None:
            # the features may be missing as long as it has no state
            return axis
        entity_id = row["blindTiltEntity"] or row["name"]
        if entity_id not in self._warned:
            self._warned.add(entity_id)
            self.host.log.warning(
                "%s: %s %s - only the position of the blind is driven",
                js_str(row["shutterName"]),
                entity_id,
                "does not exist" if state is None else "cannot be tilted to a position",
            )
        return None

    def _is_moving(self, run: _Run) -> bool:
        state = self.hass.states.get(run.entity_id)
        return state is not None and is_moving(state)

    @staticmethod
    def _is_known(state: HassState | None) -> bool:
        """The entity reports its real position. A number repeats the requested one."""
        if not available(state) or not is_cover(state.entity_id) or state.attributes.get(ATTR_ASSUMED_STATE):
            return False
        # without a position only "closed" is one
        return has_position(state) or state.state == CoverState.CLOSED

    def _is_near(self, run: _Run, state: HassState) -> bool:
        rounding = parse_float(self.host.config["shutterStateRound"])
        tolerance = max(level_tolerance(run.row), LEVEL_TOLERANCE, rounding if is_finite(rounding) else 0)
        return abs(state_value(state) - goal_of(run.level, state)) <= tolerance

    def _comes_closer(self, run: _Run, state: HassState) -> bool:
        """A blind that moves the other way was sent somewhere else by a person."""
        if not has_position(state):
            return (state.state == CoverState.OPENING) == (run.level >= 50)
        value, goal = state_value(state), goal_of(run.level, state)
        return self._is_near(run, state) or (state.state == CoverState.OPENING) == (goal > value)
