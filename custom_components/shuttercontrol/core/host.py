"""Interface between the ported core and its runtime.

`Host` is what the js-controller and node-schedule are for the original adapter. The Home Assistant
implementation lives in hass_host.py, the tests use a host with virtual time.

State ids: own states are relative ("control.autoAll", "shutters.autoUp.Kitchen"), foreign states are
Home Assistant entity ids (or arbitrary ids in the tests). Events always carry full ids
(f"{namespace}.control.autoAll" for own states).

Own states that the runtime creates, deletes and acknowledges: control.pause and shutters.pause.<device> (bool, no state
means off). The core only reads them and reacts to their events.

Fields the core stores in a shutter row and in shutters.currentStates, never part of the configuration: RUNTIME_FIELDS
and AWNING_RUNTIME_FIELDS (adapter.py, awning.py) plus sunProtectEndtimerid. New are dueAction, dueLevel, dueTime
(milliseconds), dueMissed and manualSince (milliseconds); they are only set while a function needs them.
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

    async def drive_blind(self, row: ShutterSettings, level: Any, tilt: int | float | None) -> None:
        """Drive a venetian blind and turn its slats afterwards, None: they are not touched.

        Everything that was requested for the slats before is void.
        """
        await self.set_foreign_state(row["name"], level, False)

    async def tilt_blind(self, row: ShutterSettings, tilt: int | float | None) -> bool:
        """Turn the slats of a blind that is at its position or on the way to it, None: they are not touched.

        Returns False if there is nothing to do, e.g. because they have this tilt already.
        """
        return False

    async def is_blind_at(self, row: ShutterSettings, level: int | float) -> bool:
        """The blind is at this level or was sent there, so it needs no command for the position."""
        state = await self.get_foreign_state(row["name"])
        return state is not None and parse_float(state.val) == level

    def blind_displaced(self, row: ShutterSettings, level: int | float, tilt: int | float | None) -> int | float | None:
        """Reported position of a blind that was sent to this level but is somewhere else now, None: it is there.

        Slats that were turned to this tilt by an own command have moved it a little, this is no other position.
        """
        return None

    def blind_tilt(self, row: ShutterSettings) -> int | float | None:
        """Reported tilt of the slats, None: not known."""
        return None

    def on_drive(self, row: ShutterSettings, level: int | float, reason: str) -> None:  # noqa: B027 - optional
        """The core has just sent a drive command: once per command, before level and action are written to the states.

        Also for a blind of which only the slats are turned.

        `reason` is one of reasons.REASONS, row["currentAction"] is the action of the drive. A drive of a person in the
        panel does not pass the core, the runtime reports it itself (reasons.PANEL).
        """

    def on_person_moved(self, row: ShutterSettings) -> None:  # noqa: B027 - optional
        """Called once per movement by a person that is no command of the panel, when the core has recognised it."""

    async def get_condition(self, entity_id: str) -> bool | None:
        """On/off value of a condition: sunConditionEntity, sleepEntity and pauseEntity.

        An entity that is unavailable or unknown has its last known value, None: it never had a value. The core
        subscribes to these entities with subscribe_foreign_states() and needs an event when the value changes.
        """
        state = await self.get_foreign_state(entity_id)
        if state is None or state.val is None:
            return None
        return state.val is True or state.val in (1, "1", "true", "on")

    def is_available(self, entity_id: str) -> bool:
        """Check if the entity has a value of its own right now, not only the last known one.

        Drives that were missed are made up for when the cover, the window contact and the alarms are available.
        """
        return True

    def last_alive_ms(self) -> int | None:
        """End of the run before this one (milliseconds), None if it is not known. Constant during a run.

        It is the value of the last store_alive() of that run; store_alive() of this run does not change it.
        """
        return None

    def last_level(self, entity_id: str) -> int | float | None:
        """Last position of a shutter in the run before this one, None if it is not known. Constant during a run.

        It is stored together with store_alive() and not rounded: the reported position, or the requested one if an own
        command has reached it (setting `tolerance`). A position that differs by no more than the tolerance of the row
        is the same one.
        """
        return None

    def store_alive(self, ms: int) -> None:  # noqa: B027 - optional
        """Remember permanently that the integration was running at this time.

        Called on every unload (the runtime has to store it then) and every 5 minutes while `catchUp` is on.
        """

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
