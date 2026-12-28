"""Small host with virtual time for the tests of the sun protection and of the alarms."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import datetime, timedelta
import itertools
import logging
from typing import Any

from custom_components.shuttercontrol.core.host import Host
from custom_components.shuttercontrol.core.types import AdapterConfig, State

ALARMS_OFF = {"alarmWind1": "", "alarmWind2": "", "alarmRain": "", "alarmFrost": "", "alarmFire": ""}


class SunHost:
    """`states` are the foreign states, `own` the own states; a drive changes the state of the shutter at once.

    The time only passes in delay() and in wait(). Expired timers are called on the way.
    """

    on_drive = Host.on_drive
    get_condition = Host.get_condition
    is_available = Host.is_available

    def __init__(self, config: dict[str, Any], states: dict[str, Any], own: dict[str, Any] | None = None) -> None:
        self.config = AdapterConfig({"shutterStateRound": 1, "driveDelayUpAstro": 0, **ALARMS_OFF, **config})
        self.states = states
        self.own = own if own is not None else {}
        self.default_own: Any = None
        self.log = logging.getLogger("test.shuttercontrol")
        self.time = 0.0
        self.timers: list[tuple[float, int, Callable[[], Any]]] = []
        self.drives: list[tuple[str, Any]] = []
        self.written: list[tuple[str, Any, bool]] = []
        self.delays: list[float] = []
        self.reads: list[str] = []
        self.own_reads: list[str] = []
        self.on_delay: Callable[[float], None] | None = None
        self._start = datetime(2026, 6, 15, 12, 0).astimezone()
        self._seq = itertools.count()

    @property
    def values(self) -> list[Any]:
        """Driven values."""
        return [value for _, value in self.drives]

    def now(self) -> datetime:
        return self._start + timedelta(milliseconds=self.time)

    def now_ms(self) -> int:
        return int(self.now().timestamp() * 1000)

    def wait(self, ms: float) -> None:
        end = self.time + ms
        while due := [timer for timer in self.timers if timer[0] <= end]:
            timer = min(due, key=lambda item: item[:2])
            self.timers.remove(timer)
            self.time = timer[0]
            timer[2]()
        self.time = end

    async def delay(self, ms: float) -> None:
        self.delays.append(ms)
        self.wait(ms)
        if self.on_delay:
            self.on_delay(ms)
        await asyncio.sleep(0)

    def set_timeout(self, callback: Callable[[], Any], ms: float) -> Any:
        timer = (self.time + ms, next(self._seq), callback)
        self.timers.append(timer)
        return timer

    def clear_timeout(self, handle: Any) -> None:
        if handle in self.timers:
            self.timers.remove(handle)

    def create_task(self, coro: Any, name: str) -> Any:
        return asyncio.get_running_loop().create_task(coro, name=name)

    async def get_state(self, state_id: str) -> State | None:
        self.own_reads.append(state_id)
        # without a switch for the pause nothing is paused
        default = None if state_id == "control.pause" or state_id.startswith("shutters.pause.") else self.default_own
        value = self.own.get(state_id, default)
        return None if value is None else State(value, ack=True)

    async def set_state(self, state_id: str, val: Any, ack: bool = False) -> None:
        self.own[state_id] = val
        self.written.append((state_id, val, ack))

    async def get_foreign_state(self, state_id: str) -> State | None:
        self.reads.append(state_id)
        return State(self.states[state_id], ack=True) if state_id in self.states else None

    async def set_foreign_state(self, state_id: str, val: Any, ack: bool = False) -> None:
        self.drives.append((state_id, val))
        self.states[state_id] = val
