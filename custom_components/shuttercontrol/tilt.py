"""Tilt of awnings and venetian blinds: how it is read and set, and waiting for the entities."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterable
from dataclasses import dataclass
import logging
from typing import Any

from homeassistant.components.cover import (
    ATTR_CURRENT_POSITION,
    ATTR_CURRENT_TILT_POSITION,
    ATTR_POSITION,
    ATTR_TILT_POSITION,
    DOMAIN as COVER_DOMAIN,
    CoverEntityFeature,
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

from .const import DOMAIN
from .core.blind import is_blind
from .core.js import is_finite, js_round, norm
from .core.types import ShutterSettings
from .foreign import is_cover, state_value

# a tilt this close (percent of the range) to the requested one is the requested one
TILT_TOLERANCE = 3

# result of a check: nothing yet, or how long it has to last, what it means and what restarts the time
type Outcome = tuple[float, Any, Any] | None


def available(state: HassState | None) -> bool:
    return state is not None and state.state != STATE_UNAVAILABLE


def features(state: HassState | None) -> int:
    return 0 if state is None else int(state.attributes.get(ATTR_SUPPORTED_FEATURES) or 0)


def number(value: Any) -> float | None:
    return value if is_finite(value) else None


@dataclass(frozen=True, slots=True)
class TiltAxis:
    """How the tilt of an awning or a blind is read and set: tilt or position of a cover, or the value of a number."""

    entity_id: str
    kind: str

    def value(self, state: HassState | None) -> float | None:
        """Reported tilt."""
        if not available(state):
            return None
        if self.kind == "number":
            return number(state_value(state))
        attribute = ATTR_CURRENT_TILT_POSITION if self.kind == "tilt" else ATTR_CURRENT_POSITION
        return number(state.attributes.get(attribute))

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
        low, high = number(attributes.get("min")), number(attributes.get("max"))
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
    """Return the tilt of an awning or a blind, None if it cannot be tilted."""
    entity_id = row["blindTiltEntity" if is_blind(row) else "awningTiltEntity"] or row["name"]
    state = hass.states.get(entity_id)
    if entity_id != row["name"]:
        if not is_cover(entity_id):
            return TiltAxis(entity_id, "number")
        # e.g. a second motor, whose position is the tilt
        return TiltAxis(entity_id, "tilt" if features(state) & CoverEntityFeature.SET_TILT_POSITION else "position")
    if is_cover(entity_id) and features(state) & CoverEntityFeature.SET_TILT_POSITION:
        return TiltAxis(entity_id, "tilt")
    return None


@dataclass(slots=True)
class SentTilt:
    """The last tilt that was sent to an entity."""

    value: float
    time: float
    call: asyncio.Task[bool]

    @property
    def confirmed(self) -> bool:
        """The entity accepted the command."""
        return self.call.done() and self.call.result()


@callback
def send_tilt(hass: HomeAssistant, log: logging.Logger, axis: TiltAxis, value: float) -> SentTilt:
    """Send a tilt. The call is not cancelled with the sequence, half a command helps nobody."""
    domain, service, data = axis.command(norm(value))
    log.debug("%s: tilt %s", axis.entity_id, value)

    async def call() -> bool:
        try:
            await hass.services.async_call(domain, service, data, blocking=True)
        except Exception as err:  # noqa: BLE001 - errors of any integration end up here
            log.error("%s cannot be tilted to %s: %s", axis.entity_id, value, err or type(err).__name__)
            return False
        return True

    task = hass.async_create_task(call(), f"{DOMAIN} tilt {axis.entity_id}")
    return SentTilt(value, hass.loop.time(), task)


async def wait_until(
    hass: HomeAssistant,
    entity_ids: Iterable[str],
    check: Callable[[], Outcome],
    seconds: float | None,
    call: asyncio.Task[bool] | None = None,
) -> Any:
    """Wait until the check has a result for the time it demands. None: the seconds are over.

    The check is repeated when an entity changes and at the end of the service call.
    """
    loop = hass.loop
    wake = asyncio.Event()
    expired = settled = False
    pending: Outcome = None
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

    unsub = async_track_state_change_event(hass, entity_ids, callback(on_change))
    deadline = None if seconds is None else loop.call_later(seconds, on_expired)
    if call is not None:
        call.add_done_callback(on_change)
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
        if call is not None:
            call.remove_done_callback(on_change)
        for timer in (deadline, settle):
            if timer is not None:
                timer.cancel()
