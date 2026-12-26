"""Small fake host for the unit tests of the core modules (counterpart of the adapter mocks of the original)."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import datetime
import logging
from typing import Any
from zoneinfo import ZoneInfo

from custom_components.shuttercontrol.core.host import Host
from custom_components.shuttercontrol.core.types import AdapterConfig, ShutterSettings, State

TZ = ZoneInfo("Europe/Berlin")


class FakeHost(Host):
    """Host with fixed state values; drive commands are collected in `writes` as (id, value)."""

    def __init__(
        self,
        config: dict[str, Any],
        *,
        states: dict[str, Any] | None = None,
        foreign: Callable[[str], State | None] | None = None,
        now: datetime | None = None,
        real_timers: bool = False,
    ) -> None:
        self.config = AdapterConfig(config)
        self.states = states or {}
        self.foreign = foreign or (lambda _id: None)
        self.fixed_now = now
        self.real_timers = real_timers
        self.writes: list[tuple[str, Any]] = []
        self.infos: list[str] = []
        self.errors: list[str] = []
        self.jobs: dict[str, tuple[str, Callable[[], Any]]] = {}
        self.tasks: list[asyncio.Task[Any]] = []
        self.delays: list[float] = []
        self.timers_started = 0
        self.timers_cleared = 0
        self.log = _Log(self)

    def now(self) -> datetime:
        return self.fixed_now or datetime.now(TZ)

    async def delay(self, ms: float) -> None:
        self.delays.append(ms)
        await asyncio.sleep(0)

    def set_timeout(self, callback: Callable[[], Any], ms: float) -> Any | None:
        self.timers_started += 1
        if not self.real_timers:
            return None
        return asyncio.get_running_loop().call_later(ms / 1000, callback)

    def clear_timeout(self, handle: Any | None) -> None:
        self.timers_cleared += 1
        if handle is not None:
            handle.cancel()

    def schedule_job(self, name: str, cron: str, callback: Callable[[], Any]) -> bool:
        self.jobs[name] = (cron, callback)
        return True

    def cancel_job(self, name: str) -> None:
        self.jobs.pop(name, None)

    def create_task(self, coro: Any, name: str) -> Any:
        task = asyncio.Task(coro, loop=asyncio.get_running_loop(), name=name, eager_start=True)
        self.tasks.append(task)
        return task

    async def run_job(self, name: str) -> None:
        """Run a scheduled job and wait for everything it started."""
        await self.jobs[name][1]()
        await self.settle()

    async def settle(self) -> None:
        done = 0
        while done < len(self.tasks):
            await self.tasks[done]
            done += 1

    async def get_state(self, state_id: str) -> State | None:
        value = self.states.get(state_id)
        if value is None:
            # keys ending in '.' stand for a whole channel
            value = next((v for k, v in self.states.items() if k.endswith(".") and state_id.startswith(k)), None)
        return None if value is None else State(value, True)

    async def set_state(self, state_id: str, val: Any, ack: bool = False) -> None:
        self.states[state_id] = val

    async def get_foreign_state(self, state_id: str) -> State | None:
        return self.foreign(state_id)

    async def set_foreign_state(self, state_id: str, val: Any, ack: bool = False) -> None:
        self.writes.append((state_id, val))

    def written(self, state_id: str) -> list[Any]:
        return [value for entity, value in self.writes if entity == state_id]

    def level(self, state_id: str, start: Any) -> Any:
        """The last value driven to, otherwise the start value."""
        values = self.written(state_id)
        return values[-1] if values else start

    def subscribe_states(self, pattern: str) -> None:
        """Not needed."""

    def subscribe_foreign_states(self, pattern: str) -> None:
        """Not needed."""

    async def create_state_object(self, state_id: str, common: dict[str, Any]) -> None:
        """Not needed."""

    async def get_state_objects(self, pattern: str) -> list[str]:
        return []

    def del_object(self, state_id: str) -> None:
        """Not needed."""

    async def update_config(self, changes: dict[str, Any]) -> None:
        self.config.update(changes)

    async def get_system_coordinates(self) -> tuple[Any, Any] | None:
        return None


class _Log(logging.LoggerAdapter):
    """Collects the info and error messages."""

    def __init__(self, host: FakeHost) -> None:
        super().__init__(logging.getLogger("test"), {})
        self.host = host

    def info(self, msg: Any, *args: Any, **kwargs: Any) -> None:
        self.host.infos.append(str(msg))

    def error(self, msg: Any, *args: Any, **kwargs: Any) -> None:
        self.host.errors.append(str(msg))


def row(base: dict[str, Any], **overrides: Any) -> ShutterSettings:
    """A shutter row: the base values with overrides."""
    return ShutterSettings({**base, **overrides})
