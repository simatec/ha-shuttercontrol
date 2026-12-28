"""Interface between the ported core and its runtime.

`Host` is what the js-controller and node-schedule are for the original adapter. The Home Assistant
implementation lives in hass_host.py, the tests use a host with virtual time.

State ids: own states are relative ("control.autoAll", "shutters.autoUp.Kitchen"), foreign states are
Home Assistant entity ids (or arbitrary ids in the tests). Events always carry full ids
(f"{namespace}.control.autoAll" for own states).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable, Coroutine
from datetime import datetime
import logging
from typing import Any

from .js import is_finite, parse_float
from .types import AdapterConfig, ShutterSettings, State

NAMESPACE = "shuttercontrol.0"
# difference (percent) of an awning that is no movement: tilting changes the position of some covers a little
LEVEL_TOLERANCE = 3


class Host(ABC):
    """Runtime services of the core."""

    namespace: str = NAMESPACE
    config: AdapterConfig
    log: logging.Logger | logging.LoggerAdapter

    # ---- time -------------------------------------------------------------------------------------
    @abstractmethod
    def now(self) -> datetime:
        """Current time, timezone aware, in the LOCAL time zone (new Date())."""

    def now_ms(self) -> int:
        """Date.now()."""
        return int(self.now().timestamp() * 1000)

    @abstractmethod
    async def delay(self, ms: float) -> None:
        """adapter.delay(): never returns once the host was unloaded (task is cancelled)."""

    @abstractmethod
    def set_timeout(self, callback: Callable[[], Any], ms: float) -> Any | None:
        """adapter.setTimeout(): returns a handle or None while unloading."""

    @abstractmethod
    def clear_timeout(self, handle: Any | None) -> None:
        """adapter.clearTimeout()."""

    # ---- node-schedule ----------------------------------------------------------------------------
    @abstractmethod
    def schedule_job(self, name: str, cron: str, callback: Callable[[], Awaitable[None] | None]) -> bool:
        """schedule.scheduleJob(name, cron, callback) in local time.

        Supports 5 fields (minute hour * * *) and 6 fields (second minute hour * * *), each field a
        number, '*' or '*/n'. An invalid expression schedules nothing and returns False (no
        exception). A job with an existing name must be cancelled by the caller first; scheduling
        a name twice keeps the first job and returns False, as node-schedule does.
        """

    @abstractmethod
    def cancel_job(self, name: str) -> None:
        """schedule.cancelJob(name); unknown names are ignored."""

    # ---- tasks ------------------------------------------------------------------------------------
    @abstractmethod
    def create_task(self, coro: Coroutine[Any, Any, Any], name: str) -> Any:
        """Start a background task EAGERLY (runs synchronously up to its first real suspension, like a
        JavaScript async function). Exceptions are logged as f"{name} failed: ..."; cancelled on unload.
        """

    # ---- states -----------------------------------------------------------------------------------
    @abstractmethod
    async def get_state(self, state_id: str) -> State | None:
        """getStateAsync(): own state by relative id."""

    @abstractmethod
    async def set_state(self, state_id: str, val: Any, ack: bool = False) -> None:
        """setStateAsync(): own state by relative id, written with from_ = f"system.adapter.{namespace}".

        A stateChange event is delivered later (never re-entrant) when the id is subscribed.
        """

    @abstractmethod
    async def get_foreign_state(self, state_id: str) -> State | None:
        """getForeignStateAsync(): entity id, or full id of an own state."""

    @abstractmethod
    async def set_foreign_state(self, state_id: str, val: Any, ack: bool = False) -> None:
        """setForeignStateAsync(): drive command for an entity, or an own state by full id."""

    async def drive_awning(self, row: ShutterSettings, level: Any, action: Any) -> None:
        """Drive an awning. A runtime that can tilt it travels with the middle tilt and tilts for the action then."""
        await self.set_foreign_state(row["name"], level, False)

    async def tilt_awning(self, row: ShutterSettings, action: Any) -> None:  # noqa: B027 - optional
        """Tilt an awning that is already at its position for the action."""

    async def is_awning_at(self, row: ShutterSettings, level: int | float) -> bool:
        """The awning really is at this level or on its way to it."""
        state = await self.get_foreign_state(row["name"])
        return state is not None and is_finite(value := parse_float(state.val)) and abs(value - level) <= LEVEL_TOLERANCE

    @abstractmethod
    def subscribe_states(self, pattern: str) -> None:
        """subscribeStates(): relative id, a trailing '*' is a wildcard."""

    @abstractmethod
    def subscribe_foreign_states(self, pattern: str) -> None:
        """subscribeForeignStates()."""

    # ---- objects / configuration ------------------------------------------------------------------
    @abstractmethod
    async def create_state_object(self, state_id: str, common: dict[str, Any]) -> None:
        """setObjectNotExistsAsync() for an own state."""

    @abstractmethod
    async def get_state_objects(self, pattern: str) -> list[str]:
        """Relative ids of the existing own state objects, e.g. 'shutters.autoUp.*'."""

    @abstractmethod
    def del_object(self, state_id: str) -> None:
        """delObject(): removes an own state (relative id) and its entity."""

    @abstractmethod
    async def update_config(self, changes: dict[str, Any]) -> None:
        """updateConfig(): store changed settings permanently (without a restart)."""

    @abstractmethod
    async def get_system_coordinates(self) -> tuple[Any, Any] | None:
        """(latitude, longitude) of the system configuration."""
