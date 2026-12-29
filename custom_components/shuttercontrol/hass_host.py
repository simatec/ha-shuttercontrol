"""Host of the core in Home Assistant: states, timers and services."""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Awaitable, Callable, Coroutine, Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime
import inspect
import json
import logging
from typing import Any

from homeassistant.components.cover import DOMAIN as COVER_DOMAIN, CoverState
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_ENTITY_ID, SERVICE_STOP_COVER
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, State as HassState, callback, valid_entity_id
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import (
    async_track_point_in_utc_time,
    async_track_state_change_event,
    async_track_state_report_event,
    async_track_time_change,
)
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .awning_driver import AwningDriver
from .blind_driver import TILT_SHIFT, BlindDriver, goal_of, has_position
from .const import (
    CONF_EVENTS,
    CONTROL_PAUSE,
    DOMAIN,
    SHUTTER_PAUSE,
    SIGNAL_HOLDS,
    SIGNAL_RUNTIME,
    SIGNAL_STATE,
    STORAGE_VERSION,
)
from .contacts import ContactCombiner, WindowContact, is_contact
from .core.awning import is_awning, tilt_target
from .core.blind import is_blind, slats
from .core.host import LEVEL_TOLERANCE, Host
from .core.is_summer_time import to_bool
from .core.js import device_name, is_finite, parse_float, round_level, strict_eq
from .core.level import level_tolerance
from .core.reasons import PANEL
from .core.types import ShutterSettings, State
from .foreign import DriveCommand, convert_text, drive_command, is_cover, is_moving, state_value
from .holidays import HolidayProvider
from .movement import async_report_movement
from .scheduler import CronTime
from .settings import device_ids, restore_contact_states, row_name, runtime_config, shutter_ids, strip_runtime_fields
from .states import default_states, is_deleted_area_state
from .tilt import tilt_axis

_LOGGER = logging.getLogger(__package__)

# state of the core with the runtime values of all devices as JSON
_CURRENT_STATES = "shutters.currentStates"

# A cover that is still "opening"/"closing" after this time, or that still reports the old position after a
# command, is not waited for any longer (seconds).
MOVING_TIMEOUT = 180
# Covers often report their final position shortly after they stopped (seconds) ...
STOP_SETTLE = 5
# ... and some report positions while driving without the state "opening"/"closing" (seconds).
REPORT_SETTLE = 10

# A blind reported another position, but no other tilt yet: it follows in this time (seconds) if the slats were turned
TURN_REPORT = 5
# slats with an entity of their own have been turned just now (seconds)
TURNED_JUST_NOW = 30

# Delay of the store after a change (seconds). Sensor values are only needed after a restart.
SAVE_DELAY_OWN = 10
SAVE_DELAY_FOREIGN = 300

# own states of the pause switches of the devices
PAUSE_PREFIX = f"shutters.{SHUTTER_PAUSE}."

# reason of the sensor for a movement by a person outside of the panel, it is no reason of the core
MANUAL_REASON = "manual"

FROM_HASS = "system.adapter.homeassistant.0"
FROM_USER = "system.adapter.admin.0"


@dataclass(slots=True)
class _Job:
    """A scheduled job."""

    name: str
    cron: CronTime
    callback: Callable[[], Awaitable[None] | None]
    unsub: CALLBACK_TYPE | None = None


@dataclass(slots=True)
class _Drive:
    """A drive of a shutter that is not finished yet."""

    # level before the command and the requested level; both None for a drive that was started elsewhere
    previous: Any = None
    target: Any = None
    commanded: bool = False
    # the cover was seen driving
    moved: bool = False
    # the cover did not finish in time: every report is taken over until it stops
    timed_out: bool = False
    # a person has stopped it in the panel
    stopped: bool = False
    # not a drive: waits whether the slats of a blind were turned
    settling: bool = False
    deadline: float = 0
    # position that is held back until the timer ends
    held: Any = None
    timer: asyncio.TimerHandle | None = field(default=None, repr=False)

    def cancel_timer(self) -> None:
        """Stop the running timer."""
        if self.timer is not None:
            self.timer.cancel()
            self.timer = None


# previous level of a drive that was continued after a restart, until the entity reports for the first time
_UNKNOWN = object()


def _same(left: Any, right: Any) -> bool:
    return left is right or strict_eq(left, right)


def _state_to_dict(state: State) -> dict[str, Any]:
    return {"val": state.val, "ack": state.ack, "ts": state.ts, "lc": state.lc, "from": state.from_}


def _state_from_dict(data: dict[str, Any]) -> State:
    return State(data.get("val"), bool(data.get("ack")), data.get("ts", 0), data.get("lc", 0), data.get("from", ""))


class HassHost(Host):
    """Runtime of one config entry."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the host with a private copy of the configuration."""
        self.hass = hass
        self.entry = entry
        self.log = _LOGGER
        self.config = runtime_config(entry.options)
        self.adapter: Any = None
        self.running = False

        self.states: dict[str, State] = {}
        self.objects: dict[str, dict[str, Any]] = {}
        self._foreign: dict[str, State] = {}
        # level that the entity reports -> level that was requested. "final": the drive is finished, positions within
        # the tolerance of the reported one are still the requested one
        self._aliases: dict[str, dict[str, Any]] = {}
        self._drives: dict[str, _Drive] = {}
        self._contacts = ContactCombiner(self)
        # reason of the last movement by device name
        self.reasons: dict[str, str] = {}
        # devices whose last drive led back to a position of a person, e.g. at the end of an alarm
        self._back_to_manual: set[str] = set()
        # time the previous run was alive, and what this run has stored
        self._last_alive: int | None = None
        # what the panel was told, see holds(), and the entities it depends on
        self._holds: dict[str, Any] = {}
        self._hold_entities = {
            self.config["pauseEntity"],
            *(
                row[key]
                for row in self.config[CONF_EVENTS]
                for key in ("pauseEntity", "sleepEntity", "closeLockEntity")
            ),
        } - {"", None}
        self._alive: int | None = None
        # positions of the devices at the end of the previous run
        self._last_levels: dict[str, int | float] = {}
        self._awnings = AwningDriver(hass, self)
        self._blinds = BlindDriver(hass, self)
        # tilt of the blinds when their position was taken over
        self._tilts: dict[str, float] = {}

        # the states contain the name of a device, everything that is kept belongs to its permanent id
        self.device_ids = device_ids(self.config)
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, storage_key(entry.entry_id))
        self._save_handle: asyncio.TimerHandle | None = None

        self._subscribed: set[str] = set()
        self._subscribed_prefixes: set[str] = set()
        self._tracked: dict[str, CALLBACK_TYPE] = {}
        self._unsubs: list[CALLBACK_TYPE] = []

        self._queue: deque[tuple[str, State]] = deque()
        self._drain_scheduled = False
        self._timers: set[asyncio.TimerHandle] = set()
        self._jobs: dict[str, _Job] = {}
        self._tasks: set[asyncio.Task[Any]] = set()
        self._unloading = False
        self._stopped = False
        self._stop_lock = asyncio.Lock()

        self._holidays = HolidayProvider(hass, self.config, self._write_holiday, self.log)

    # ---- life cycle ---------------------------------------------------------------------------------

    async def async_load(self) -> None:
        """Restore the states of the last run."""
        data = follow_names(await self._store.async_load() or {}, self.config)
        self.states = {key: _state_from_dict(value) for key, value in data.get("states", {}).items()}
        for state_id in [key for key in self.states if is_deleted_area_state(key, self.config)]:
            del self.states[state_id]
        self.objects = dict(data.get("objects", {}))
        self._foreign = {key: _state_from_dict(value) for key, value in data.get("foreign", {}).items()}
        self._aliases = dict(data.get("aliases", {}))
        self._blinds.load(data.get("blinds", {}))
        self._last_alive = data.get("alive")
        self._last_levels = {
            row["name"]: state.val
            for row in self.config[CONF_EVENTS]
            if (state := self._foreign.get(row["name"])) is not None and is_finite(state.val)
        }
        devices = shutter_ids(self.config)
        self.reasons = {device: reason for device, reason in data.get("reasons", {}).items() if device in devices}
        for state_id in [key for key in self.states if key.startswith(PAUSE_PREFIX)]:
            if state_id.removeprefix(PAUSE_PREFIX) not in devices:
                del self.states[state_id]
        contacts = {row["triggerID"] for row in self.config[CONF_EVENTS]}
        for state_id in [key for key in self._foreign if is_contact(key) and key not in contacts]:
            del self._foreign[state_id]

        # states without a value get their default value
        now = self.now_ms()
        defaults = {**default_states(self.config), **{f"{PAUSE_PREFIX}{device}": False for device in devices}}
        for state_id, value in defaults.items():
            if state_id not in self.states:
                self.states[state_id] = State(value, True, now, now, self._own_from)
        self._holds = self.holds()
        async_dispatcher_send(self.hass, SIGNAL_RUNTIME)

    async def async_start(self, factory: Callable[[Host], Any]) -> None:
        """Start the core. Home Assistant has to be running, so the entities have their values."""
        if self._unloading:
            return
        self._unsubs.append(async_track_time_change(self.hass, self._refresh_holidays, minute=0, second=1))
        if self._holidays.sources:
            self._unsubs.append(
                async_track_state_change_event(self.hass, self._holidays.entity_ids, self._holiday_entity_changed)
            )
            await self._holidays.async_refresh()
        if self._unloading:  # unloaded while waiting for a calendar
            return
        self._blinds.resume()
        self.adapter = factory(self)
        self.running = True
        async_dispatcher_send(self.hass, SIGNAL_RUNTIME)
        task = self.create_task(self.adapter.on_ready(), "onReady")
        if task is not None and not task.done():
            await asyncio.wait([task])

    async def async_stop(self) -> None:
        """Stop the core and store everything. Used for unloading and for the stop of Home Assistant."""
        async with self._stop_lock:
            if self._stopped:
                return
            self._unloading = True
            # before the core stores its states: a travel that was not sent does not take place
            self._awnings.stop()
            self._blinds.stop()
            if self.adapter is not None:
                try:
                    await self.adapter.on_unload()
                except Exception:
                    self.log.exception("onUnload failed")
            self._stopped = True
            self.running = False

            for name in list(self._jobs):
                self.cancel_job(name)
            for timer in self._timers:
                timer.cancel()
            self._timers.clear()
            for drive in self._drives.values():
                drive.cancel_timer()
            self._drives.clear()
            self._contacts.stop()
            for unsub in (*self._tracked.values(), *self._unsubs):
                unsub()
            self._tracked.clear()
            self._unsubs.clear()
            self._queue.clear()

            tasks = [task for task in self._tasks if task is not asyncio.current_task()]
            for task in tasks:
                task.cancel()
            if tasks:
                await asyncio.wait(tasks, timeout=5)

            if self._save_handle is not None:
                self._save_handle.cancel()
                self._save_handle = None
            await self._store.async_save(self._stored_data())
        async_dispatcher_send(self.hass, SIGNAL_RUNTIME)

    # ---- persistence --------------------------------------------------------------------------------

    @callback
    def _stored_data(self) -> dict[str, Any]:
        return {
            "states": {key: _state_to_dict(state) for key, state in self.states.items()},
            "objects": dict(self.objects),
            "foreign": {key: _state_to_dict(state) for key, state in self._foreign.items()},
            "aliases": {key: dict(alias) for key, alias in self._aliases.items()},
            "blinds": self._blinds.pending(),
            "reasons": dict(self.reasons),
            # the names in the states above
            "devices": {device_id: name for name, device_id in self.device_ids.items()},
            # a core that never started has not missed less than before
            "alive": self._last_alive if self._alive is None else self._alive,
        }

    def store_alive(self, ms: int) -> None:
        """Remember that the integration was running at this time."""
        self._alive = ms
        self._schedule_save(0)

    def last_alive_ms(self) -> int | None:
        """End of the previous run in milliseconds, None if there was none."""
        return self._last_alive

    def last_level(self, entity_id: str) -> int | float | None:
        """Position of a device at the end of the previous run, None if it is not known."""
        return self._last_levels.get(entity_id)

    @callback
    def _schedule_save(self, delay: float) -> None:
        """Store the data after the delay at the latest; further changes do not postpone it."""
        if self._stopped:
            return
        when = self.hass.loop.time() + delay
        if self._save_handle is not None:
            if self._save_handle.when() <= when:
                return
            self._save_handle.cancel()
        self._save_handle = self.hass.loop.call_at(when, self._save_now)

    @callback
    def _save_now(self) -> None:
        self._save_handle = None
        self._store.async_delay_save(self._stored_data, 0)

    # ---- time ---------------------------------------------------------------------------------------

    def now(self) -> datetime:
        """Return the current local time."""
        return dt_util.now()

    async def delay(self, ms: float) -> None:
        """Wait. After the unload the waiting task ends here."""
        if self._unloading:
            raise asyncio.CancelledError
        await asyncio.sleep(self._seconds(ms))

    @staticmethod
    def _seconds(ms: Any) -> float:
        # setTimeout uses 1 ms for everything that is no valid time
        return max(float(ms), 1) / 1000 if is_finite(ms) else 0.001

    def set_timeout(self, callback: Callable[[], Any], ms: float) -> asyncio.TimerHandle | None:
        """Call a function later."""
        if self._unloading:
            return None

        def run() -> None:
            self._timers.discard(handle)
            self._run_callback(callback, "timeout")

        handle = self.hass.loop.call_later(self._seconds(ms), run)
        self._timers.add(handle)
        return handle

    def clear_timeout(self, handle: asyncio.TimerHandle | None) -> None:
        """Cancel a function call."""
        if handle is not None:
            handle.cancel()
            self._timers.discard(handle)

    def _run_callback(self, function: Callable[[], Any], name: str) -> None:
        """Run a callback, which may be a coroutine function. Errors must not reach the event loop."""
        try:
            result = function()
        except Exception:
            self.log.exception("%s failed", name)
            return
        if inspect.iscoroutine(result):
            self.create_task(result, name)

    # ---- jobs ---------------------------------------------------------------------------------------

    def schedule_job(self, name: str, cron: str, callback: Callable[[], Awaitable[None] | None]) -> bool:
        """Schedule a job in local time."""
        if self._unloading or name in self._jobs:
            return False
        time = CronTime.parse(cron)
        if time is None:
            self.log.debug("job %s: invalid time '%s'", name, cron)
            return False
        self._jobs[name] = job = _Job(name, time, callback)
        self._arm_job(job, self.now())
        return True

    def cancel_job(self, name: str) -> None:
        """Remove a job."""
        job = self._jobs.pop(name, None)
        if job is not None and job.unsub is not None:
            job.unsub()
            job.unsub = None

    @callback
    def _arm_job(self, job: _Job, after: datetime) -> None:
        planned = job.cron.next_after(after)

        @callback
        def fire(_now: datetime) -> None:
            job.unsub = None
            # the next execution is planned before the callback, it may cancel or replace the job
            self._arm_job(job, max(planned, self.now()))
            self._run_callback(job.callback, job.name)

        job.unsub = async_track_point_in_utc_time(self.hass, fire, planned)

    def next_run(self, name: str) -> datetime | None:
        """Next execution of a job (for diagnostics and tests)."""
        job = self._jobs.get(name)
        return None if job is None else job.cron.next_after(self.now())

    # ---- tasks --------------------------------------------------------------------------------------

    def create_task(self, coro: Coroutine[Any, Any, Any], name: str) -> asyncio.Task[Any] | None:
        """Start a background task, it runs immediately until it has to wait."""
        if self._stopped:
            coro.close()
            return None

        async def guard() -> None:
            try:
                await coro
            except Exception as err:  # noqa: BLE001 - as runTask() of the original
                self.log.error("%s failed: %s", name, err, exc_info=err)

        task = self.hass.async_create_background_task(guard(), f"{DOMAIN} {name}", eager_start=True)
        if not task.done():
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)
        return task

    # ---- own states ---------------------------------------------------------------------------------

    @property
    def _own_from(self) -> str:
        return f"system.adapter.{self.namespace}"

    async def get_state(self, state_id: str) -> State | None:
        """Read an own state."""
        return self.states.get(state_id)

    async def set_state(self, state_id: str, val: Any, ack: bool = False) -> None:
        """Write an own state."""
        self._write_own(state_id, val, ack, self._own_from)

    @callback
    def async_user_command(self, state_id: str, val: Any) -> None:
        """Write an own state as command of the user (entity, sidebar panel)."""
        # the core only reads the pause switches, nothing else would acknowledge them
        self._write_own(state_id, val, self._is_pause(state_id), FROM_USER)

    @staticmethod
    def _is_pause(state_id: str) -> bool:
        return state_id == f"control.{CONTROL_PAUSE}" or state_id.startswith(PAUSE_PREFIX)

    @callback
    def _write_own(self, state_id: str, val: Any, ack: bool, from_: str) -> None:
        old = self.states.get(state_id)
        now = self.now_ms()
        changed = old is None or not _same(old.val, val)
        state = State(val, ack, now, now if changed else old.lc, from_)
        self.states[state_id] = state
        if changed and val == "Manu_Mode" and state_id.startswith("shutters.autoState."):
            device = state_id.split(".")[2]
            if device not in self._back_to_manual and self.reasons.get(device) != PANEL:
                self.reasons[device] = MANUAL_REASON
            self._back_to_manual.discard(device)
        if changed or old.ack != ack:
            self._schedule_save(SAVE_DELAY_OWN)
        async_dispatcher_send(self.hass, SIGNAL_STATE, state_id, state)
        self._emit(f"{self.namespace}.{state_id}", state)
        if self._is_pause(state_id):
            self._check_holds()

    # ---- pause and sleep ----------------------------------------------------------------------------

    def _condition(self, entity_id: str | None) -> bool | None:
        """Last known on/off value, None: never known."""
        state = self._foreign.get(entity_id) if entity_id else None
        if state is None or state.val is None:
            return None
        # a lock is on like a binary sensor for locks: it is not locked
        return state.val != "locked" if entity_id.startswith("lock.") else to_bool(state.val)

    async def get_condition(self, entity_id: str) -> bool | None:
        """On/off value of a condition, the last known one while the entity is not available."""
        self._track(entity_id)
        return self._condition(entity_id)

    def holds(self) -> dict[str, Any]:
        """What holds the automatic now, as the core decides it: of all devices and by device name."""

        def switched(state_id: str) -> bool:
            state = self.states.get(state_id)
            return state is not None and state.val is True

        paused = switched(f"control.{CONTROL_PAUSE}") or self._condition(self.config["pauseEntity"]) is True
        held = {}
        for row in self.config[CONF_EVENTS]:
            if device := device_name(row["shutterName"] or row["name"] or ""):
                held[device] = {
                    "paused": paused
                    or switched(f"{PAUSE_PREFIX}{device}")
                    or self._condition(row["pauseEntity"]) is True,
                    # the opening of an awning is to retract it, this is always allowed
                    "sleep": not is_awning(row) and self._condition(row["sleepEntity"]) is True,
                    "locked": not is_awning(row) and self._condition(row["closeLockEntity"]) is True,
                }
        return {"paused": paused, "held": held}

    @callback
    def _check_holds(self) -> None:
        if (holds := self.holds()) != self._holds:
            self._holds = holds
            async_dispatcher_send(self.hass, SIGNAL_HOLDS)

    def _relative(self, state_id: str) -> str | None:
        """Relative id of an own state, None for a foreign state."""
        prefix = f"{self.namespace}."
        return state_id[len(prefix) :] if state_id.startswith(prefix) else None

    # ---- foreign states -----------------------------------------------------------------------------

    async def get_foreign_state(self, state_id: str) -> State | None:
        """Read the cached state of an entity, or an own state by its full id."""
        if not state_id:
            return None
        if (relative := self._relative(state_id)) is not None:
            return self.states.get(relative)
        if is_contact(state_id):
            return self._contacts.read(state_id)
        self._track(state_id)
        return self._foreign.get(state_id)

    def is_available(self, entity_id: str) -> bool:
        """The entity has a value now. get_foreign_state() returns the last known one otherwise."""
        if is_contact(entity_id):
            return all(self.is_available(member) for member in WindowContact.from_id(entity_id).entity_ids)
        return state_value(self.hass.states.get(entity_id)) is not None

    async def set_foreign_state(self, state_id: str, val: Any, ack: bool = False) -> None:
        """Drive a shutter, or write an own state by its full id."""
        if not state_id:
            self.log.warning("no entity is configured - '%s' cannot be written", val)
            return
        if (relative := self._relative(state_id)) is not None:
            self._write_own(relative, val, ack, self._own_from)
            return
        self._command(state_id, val, ack, self._own_from)

    async def drive_awning(self, row: ShutterSettings, level: Any, action: Any) -> None:
        """Drive an awning: tilt to the middle, drive, tilt for the action."""
        self._command(row["name"], level, False, self._own_from, action)

    async def tilt_awning(self, row: ShutterSettings, action: Any) -> None:
        """Tilt an awning that is already at its position."""
        self._awnings.tilt(row, tilt_target(row, action))

    async def is_awning_at(self, row: ShutterSettings, level: float) -> bool:
        """The awning really is at this level or on its way to it, whatever was requested."""
        return self._awnings.is_at(row, level)

    async def drive_blind(self, row: ShutterSettings, level: Any, tilt: float | None) -> None:
        """Drive a venetian blind and turn its slats when it has arrived."""
        self._blinds.drive(row, level, tilt, self._command(row["name"], level, False, self._own_from))

    async def tilt_blind(self, row: ShutterSettings, tilt: float | None) -> bool:
        """Turn the slats of a blind that is at its position or on the way to it."""
        cached = self._foreign.get(row["name"])
        return self._blinds.tilt(row, None if cached is None else cached.val, tilt)

    async def is_blind_at(self, row: ShutterSettings, level: float) -> bool:
        """The blind is at this level or was sent there."""
        entity_id = row["name"]
        cached = self._foreign.get(entity_id)
        if cached is None or not _same(cached.val, level):
            return False
        if (drive := self._drives.get(entity_id)) is None:
            # not acknowledged: the blind never reported that it has arrived
            return cached.ack
        on_its_way = drive.commanded and not drive.timed_out and not self._blinds.is_refused(entity_id)
        return on_its_way and not self._is_stopped(entity_id) and _same(drive.target, level)

    def blind_displaced(self, row: ShutterSettings, level: float, tilt: float | None) -> float | None:
        """Reported position of a blind that was sent to this level but is somewhere else."""
        entity_id = row["name"]
        cached, state = self._foreign.get(entity_id), self.hass.states.get(entity_id)
        if (
            cached is None
            or not _same(cached.val, level)
            or state is None
            or not is_cover(entity_id)
            or not is_finite(value := state_value(state))
            or (not has_position(state) and 0 < level < 100)
        ):
            return None
        if self._is_stopped(entity_id):
            return value
        if entity_id in self._drives or is_moving(state) or not cached.ack or self._blinds.is_tilting(entity_id):
            return None
        goal = goal_of(level, state)
        if self._is_reached(entity_id, goal, goal, value):
            return None
        return None if self._blinds.is_rest(entity_id, value, tilt, level_tolerance(row)) else value

    def _is_stopped(self, entity_id: str) -> bool:
        """The last drive to a level was stopped by a person on its way."""
        drive, state = self._drives.get(entity_id), self.hass.states.get(entity_id)
        if drive is None or not drive.commanded or state is None or is_moving(state):
            return False
        if drive.stopped:
            return True
        goal = goal_of(drive.target, state) if is_finite(drive.target) else None
        return drive.moved and has_position(state) and not self._is_reached(entity_id, goal, goal, state_value(state))

    def blind_tilt(self, row: ShutterSettings) -> float | None:
        """Reported tilt of the slats."""
        axis = tilt_axis(self.hass, row)
        return None if axis is None else axis.value(self.hass.states.get(axis.entity_id))

    @callback
    def async_user_drive(self, entity_id: str, level: float, action: str | None = None) -> None:
        """Drive a shutter as the user does it in the overview, the core sees a manual drive.

        `action` is the alarm that is active for an awning.
        """
        self._person_drives(entity_id, level)
        self._command(entity_id, level, False, FROM_USER, action)
        for row in self.config[CONF_EVENTS]:
            if row["name"] == entity_id:
                self._report_movement(row, level, PANEL, action or "Manu_Mode")
                break

    @callback
    def _person_drives(self, entity_id: str, level: float | None = None) -> None:
        """Waiting drives of the automatic must not start any more, the device reports the movement much later."""
        if self.adapter is not None:
            self.adapter.on_person_drive(entity_id, level)

    # ---- reasons of the movements -------------------------------------------------------------------

    @callback
    def on_drive(self, row: ShutterSettings, level: Any, reason: str) -> None:
        """The core drives a device."""
        self._report_movement(row, level, reason, row["currentAction"])

    @callback
    def on_person_moved(self, row: ShutterSettings) -> None:
        """A person has moved the device, but not in the panel. The sensor shows it, also if the mode is the same."""
        device = device_name(row["shutterName"] or row["name"])
        self.reasons[device] = MANUAL_REASON
        self._schedule_save(SAVE_DELAY_OWN)
        state_id = f"shutters.autoState.{device}"
        if (state := self.states.get(state_id)) is not None:
            async_dispatcher_send(self.hass, SIGNAL_STATE, state_id, state)

    @callback
    def _report_movement(self, row: ShutterSettings, level: Any, reason: str, action: Any) -> None:
        """Called after the command. The sensor shows the reason at once, the event of an awning may follow later."""
        if self.hass.states.get(row["name"]) is None:
            return  # nothing was sent
        device = device_name(row["shutterName"] or row["name"])
        self.reasons[device] = reason
        if action == "Manu_Mode":
            self._back_to_manual.add(device)
        else:
            self._back_to_manual.discard(device)
        position = parse_float(level)

        def tilt() -> Any:
            if not (is_awning(row) or is_blind(row)) or tilt_axis(self.hass, row) is None:
                return None
            return tilt_target(row, action) if is_awning(row) else slats(row, action, level)

        def report() -> None:
            async_report_movement(
                self.hass,
                entry_id=self.entry.entry_id,
                entity_id=row["name"],
                name=row["shutterName"],
                device_id=self.device_ids.get(device),
                position=position if is_finite(position) else None,
                tilt=tilt(),
                reason=reason,
                action=action,
                logbook=self.config["logbook"] is True,
                slats=is_blind(row),
            )

        if is_awning(row):
            self._awnings.report_drive(row["name"], report)
        elif is_blind(row):
            self._blinds.report_drive(row["name"], report)
        else:
            report()

    @callback
    def async_user_tilt(self, row: ShutterSettings, value: float) -> None:
        """Tilt an awning or the slats of a blind as the user does it in the overview."""
        if is_blind(row):
            # the position stays, so the automatic goes on: the tilt lasts until its next drive
            drive = self._drives.get(row["name"])
            on_its_way = drive is not None and drive.commanded and not self._is_stopped(row["name"])
            self._blinds.tilt(row, drive.target if on_its_way else None, value, free=True)
            return
        self._person_drives(row["name"])
        self._awnings.tilt(row, value)

    @callback
    def async_user_stop(self, entity_id: str) -> None:
        """Stop an awning or a blind and the rest of its sequence."""
        if self.blind(entity_id) is None:
            self._person_drives(entity_id)
            self._awnings.interrupt(entity_id)
        else:
            if self.is_travelling(entity_id):
                self._person_drives(entity_id)
            self._blinds.interrupt(entity_id)
            if (drive := self._drives.get(entity_id)) is not None and not drive.timed_out:
                # it is over, wherever the blind is
                drive.stopped = True
                self._start_timer(entity_id, drive, STOP_SETTLE)

        async def stop() -> None:
            try:
                await self.hass.services.async_call(
                    COVER_DOMAIN, SERVICE_STOP_COVER, {ATTR_ENTITY_ID: entity_id}, blocking=True
                )
            except Exception as err:  # noqa: BLE001 - errors of any integration end up here
                self.log.error("%s cannot be stopped: %s", entity_id, err or type(err).__name__)

        self.hass.async_create_task(stop(), f"{DOMAIN} stop {entity_id}")

    def awning(self, entity_id: str) -> ShutterSettings | None:
        """Settings of the awning with this entity, None for a shutter."""
        return next((row for row in self.config[CONF_EVENTS] if row["name"] == entity_id and is_awning(row)), None)

    def blind(self, entity_id: str) -> ShutterSettings | None:
        """Settings of the blind with this entity, None for other devices."""
        return next((row for row in self.config[CONF_EVENTS] if row["name"] == entity_id and is_blind(row)), None)

    @callback
    def _command(
        self, entity_id: str, val: Any, ack: bool, from_: str, action: Any = None
    ) -> asyncio.Task[bool] | None:
        """Send a command. Returns the service call unless it is up to the sequence of an awning."""
        if isinstance(val, str):
            val = convert_text(val)
        self._track(entity_id)
        old = self._foreign.get(entity_id)
        if ack:
            self._write_foreign(entity_id, val, True, from_)
            return None
        # the slats belonged to the last command
        self._blinds.cancel(entity_id)
        if is_finite(val) and (row := self.awning(entity_id)) is not None:
            # the core expects the requested level as state at once, the command follows when the tilt allows it
            if not self._awnings.travels_to(entity_id, val):
                self._aliases.pop(entity_id, None)
                self._forget_drive(entity_id)
            self._write_foreign(entity_id, val, False, from_)
            self._awnings.drive(row, val, action, None if old is None else old.val)
            return None
        state = self.hass.states.get(entity_id)
        command = drive_command(entity_id, val, state, self.log)

        # the core expects the requested level as state at once
        self._aliases.pop(entity_id, None)
        if command is not None:
            # where it really is: the cached value is the requested one, also if a little more or less was reported
            previous = None if state is None or is_moving(state) else state_value(state)
            if previous is None and old is not None:
                previous = old.val
            self._expect(entity_id, val, command, previous)
        self._write_foreign(entity_id, val, False, from_)
        if command is None:
            return None
        # not cancelled by an unload: a command that was sent must reach the device
        return self.hass.async_create_task(self._call_service(entity_id, val, command), f"{DOMAIN} drive {entity_id}")

    @callback
    def _forget_drive(self, entity_id: str) -> None:
        if (drive := self._drives.pop(entity_id, None)) is not None:
            drive.cancel_timer()

    @callback
    def _expect(self, entity_id: str, val: Any, command: DriveCommand, previous: Any) -> None:
        """Wait for the end of the drive that is started with the command."""
        if command.reported is not None:
            self._aliases[entity_id] = {"reported": command.reported, "val": val}
        self._forget_drive(entity_id)
        self._drives[entity_id] = _Drive(
            previous=previous,
            target=val,
            commanded=True,
            deadline=self.hass.loop.time() + MOVING_TIMEOUT,
        )

    # ---- called by the sequence of an awning --------------------------------------------------------

    @callback
    def awning_travel(self, entity_id: str, val: Any) -> asyncio.Task[bool] | None:
        """Send the travel now. The task tells whether the entity accepted it, None: it cannot be sent."""
        state = self.hass.states.get(entity_id)
        command = drive_command(entity_id, val, state, self.log)
        if command is None:
            return None
        self._expect(entity_id, val, command, state_value(state))
        return self.hass.async_create_task(self._call_service(entity_id, val, command), f"{DOMAIN} drive {entity_id}")

    @callback
    def awning_arrived(self, entity_id: str) -> None:
        """The awning was at the requested level already."""
        if (cached := self._foreign.get(entity_id)) is not None:
            self._write_foreign(entity_id, cached.val, True, FROM_HASS)

    @callback
    def awning_skipped(self, entity_id: str, previous: Any, pending: tuple[float, Any] | None = None) -> None:
        """The travel does not take place: the awning is where it was. This must not look like a manual drive.

        `pending` is a retraction that has to be made up for after the next start.
        """
        self._forget_drive(entity_id)
        value = state_value(self.hass.states.get(entity_id))
        if value is None:
            value = previous
        if value is None:
            return
        if self.adapter is not None:
            self.adapter.on_drive_skipped(entity_id, value, pending)
        self._write_foreign(entity_id, value, True, FROM_HASS)

    # ---- called by the sequence of a blind ----------------------------------------------------------

    @callback
    def is_travelling(self, entity_id: str) -> bool:
        """The blind is on its way, because of a command or of somebody else."""
        state = self.hass.states.get(entity_id)
        return entity_id in self._drives or (
            state is not None and is_moving(state) and not self._blinds.is_tilting(entity_id)
        )

    @callback
    def blind_arrived(self, entity_id: str) -> None:
        """The blind stands still. Changes of the position that follow come from the slats."""
        value = state_value(self.hass.states.get(entity_id))
        if entity_id in self._drives and value is not None:
            self._finish_drive(entity_id, value)

    @callback
    def blind_turned(self, entity_id: str) -> None:
        """The slats have their tilt. The position is still the requested one, also if a little more is reported."""
        state = self.hass.states.get(entity_id)
        cached = self._foreign.get(entity_id)
        if state is None or cached is None or (value := state_value(state)) is None:
            return
        known = is_finite(value) and is_finite(cached.val)
        if known and not is_moving(state) and (not has_position(state) or self._shift(entity_id, value) <= TILT_SHIFT):
            self._forget_drive(entity_id)
            if value == cached.val:
                self._aliases.pop(entity_id, None)
            else:
                self._aliases[entity_id] = {"reported": value, "val": cached.val, "final": True}
            self._note_tilt(entity_id)
            if not cached.ack:
                self._write_foreign(entity_id, cached.val, True, FROM_HASS)
            self._schedule_save(SAVE_DELAY_OWN)
            return
        self._report(state)

    def _shift(self, entity_id: str, value: float) -> float:
        """Difference to the last position that was taken over."""
        cached, alias = self._foreign[entity_id].val, self._aliases.get(entity_id)
        return abs(value - (alias["reported"] if alias and _same(alias["val"], cached) else cached))

    @callback
    def _note_tilt(self, entity_id: str) -> None:
        """Remember the tilt that belongs to the position."""
        if (row := self.blind(entity_id)) is not None and (tilt := self.blind_tilt(row)) is not None:
            self._tilts[entity_id] = tilt

    def _is_turned(self, entity_id: str, value: Any) -> bool:
        """Somebody else has turned the slats of a blind, this has changed the position a little. It is no drive."""
        cached = self._foreign.get(entity_id)
        if (
            (row := self.blind(entity_id)) is None
            or cached is None
            or not (is_finite(cached.val) and is_finite(value))
            or not is_cover(entity_id)
            or (axis := tilt_axis(self.hass, row)) is None
            or (before := self._tilts.get(entity_id)) is None
        ):
            return False
        state = self.hass.states.get(axis.entity_id)
        if (tilt := axis.value(state)) is None or axis.same(state, tilt, before):
            return False
        age = dt_util.utcnow().timestamp() - state.last_updated_timestamp
        if axis.entity_id != entity_id and age > TURNED_JUST_NOW:
            return False
        return self._shift(entity_id, value) <= TILT_SHIFT or not has_position(self.hass.states.get(entity_id))

    def _awaits_tilt(self, entity_id: str, value: Any) -> bool:
        """A small change of the position whose reason is not known yet, the tilt can be reported after it."""
        cached = self._foreign.get(entity_id)
        if (
            (row := self.blind(entity_id)) is None
            or cached is None
            or not (is_finite(cached.val) and is_finite(value))
            or not is_cover(entity_id)
            or self.blind_tilt(row) is None
            or self._is_turned(entity_id, value)
        ):
            return False
        near = _same(self._unalias(entity_id, value), cached.val) or self._stays(entity_id, value)
        return not near and self._shift(entity_id, value) <= TILT_SHIFT

    def _stays(self, entity_id: str, value: Any) -> bool:
        """The position of a blind only changed by its tolerance. The slats do that, also a little later."""
        cached = self._foreign.get(entity_id)
        return (
            cached is not None
            and is_finite(cached.val)
            and is_finite(value)
            and is_cover(entity_id)
            and (row := self.blind(entity_id)) is not None
            and tilt_axis(self.hass, row) is not None
            and self._shift(entity_id, value) <= level_tolerance(row)
        )

    @callback
    def _wait_for_tilt(self, entity_id: str) -> None:
        drive = self._drives[entity_id] = _Drive(settling=True, deadline=self.hass.loop.time() + TURN_REPORT)
        self._start_timer(entity_id, drive, TURN_REPORT)

    async def _call_service(self, entity_id: str, val: Any, command: DriveCommand) -> bool:
        try:
            await self.hass.services.async_call(command.domain, command.service, dict(command.data), blocking=True)
        except Exception as err:  # noqa: BLE001 - errors of any integration end up here
            self.log.error("%s cannot be driven to %s%%: %s", entity_id, val, err or type(err).__name__)
            return False
        return True

    @callback
    def _write_foreign(self, state_id: str, val: Any, ack: bool, from_: str) -> None:
        old = self._foreign.get(state_id)
        now = self.now_ms()
        if old is None or not _same(old.val, val):
            state = State(val, ack, now, now, from_)
            self._schedule_save(SAVE_DELAY_FOREIGN if from_ == FROM_HASS else SAVE_DELAY_OWN)
        else:
            # ts == lc means "changed" for the core, so a refresh in the same millisecond must differ
            state = State(val, ack, max(now, old.lc + 1), old.lc, from_)
        self._foreign[state_id] = state
        self._emit(state_id, state)
        self._contacts.changed(state_id)
        if state_id in self._hold_entities:
            self._check_holds()

    # ---- called by the combined window contacts -----------------------------------------------------

    @property
    def foreign(self) -> dict[str, State]:
        """Last known values of the entities."""
        return self._foreign

    @callback
    def track(self, entity_id: str) -> None:
        """Follow an entity."""
        self._track(entity_id)

    @callback
    def write_contact(self, contact_id: str, value: str) -> None:
        """Write a new combined state. It is a change for the core, also with the same value."""
        now = self.now_ms()
        self._foreign[contact_id] = state = State(value, True, now, now, FROM_HASS)
        self._schedule_save(SAVE_DELAY_OWN)
        self._emit(contact_id, state)

    # ---- reports of the entities --------------------------------------------------------------------

    @callback
    def _track(self, entity_id: str) -> None:
        """Follow an entity and take over its current value."""
        if is_contact(entity_id):
            self._contacts.track(entity_id)
            return
        if entity_id in self._tracked or self._stopped or not valid_entity_id(entity_id):
            return
        unsub_change = async_track_state_change_event(self.hass, entity_id, self._state_changed)
        unsub_report = async_track_state_report_event(self.hass, entity_id, self._state_reported)

        @callback
        def unsub() -> None:
            unsub_change()
            unsub_report()

        self._tracked[entity_id] = unsub
        self._note_tilt(entity_id)

        cached = self._foreign.get(entity_id)
        age = 0 if cached is None else (self.now_ms() - cached.ts) / 1000
        pending = cached is not None and not cached.ack
        if pending and 0 <= age < MOVING_TIMEOUT:
            # restarted between a command and the end of the drive: go on waiting for the requested level
            self._drives[entity_id] = _Drive(
                previous=_UNKNOWN,
                target=cached.val,
                commanded=True,
                deadline=self.hass.loop.time() + MOVING_TIMEOUT - age,
            )

        state = self.hass.states.get(entity_id)
        if state is None or (value := state_value(state)) is None:
            return
        if entity_id not in self._foreign:
            # first contact: the time of the last change is known, but there is no change to be reported
            # (the position of a cover is an attribute, last_changed only follows open/closed)
            changed = state.last_updated if is_cover(entity_id) else state.last_changed
            self._foreign[entity_id] = State(
                value,
                True,
                int(state.last_reported.timestamp() * 1000),
                int(changed.timestamp() * 1000),
                FROM_HASS,
            )
            self._schedule_save(SAVE_DELAY_FOREIGN)
            if entity_id in self._hold_entities:
                self._check_holds()
        elif pending or is_moving(state) or not _same(cached.val, self._unalias(entity_id, value)):
            # changed while the integration was not running, or the result of a drive is still open
            self._report(state)

    @callback
    def _state_changed(self, event: Event[Any]) -> None:
        self._report(event.data["new_state"])

    @callback
    def _state_reported(self, event: Event[Any]) -> None:
        self._report(event.data["new_state"])

    def _unalias(self, entity_id: str, value: Any) -> Any:
        alias = self._aliases.get(entity_id)
        if alias is None:
            return value
        if _same(alias["reported"], value) or (
            alias.get("final") and self._is_reached(entity_id, alias["reported"], alias["val"], value)
        ):
            return alias["val"]
        return value

    def _is_reached(self, entity_id: str, position: Any, target: Any, value: Any) -> bool:
        """The reported value only differs from the position by the tolerance, or not at all after the rounding.

        `position` is the target at the end of a drive, later the position the drive has ended at.
        """
        row = next((row for row in self.config[CONF_EVENTS] if row["name"] == entity_id), None)
        if row is None or is_awning(row) or not (is_finite(position) and is_finite(target) and is_finite(value)):
            return False
        tolerance = level_tolerance(row)
        if tolerance > 0 and abs(value - position) <= tolerance:
            return True
        step = self.config["shutterStateRound"]
        return is_finite(step) and step > 1 and round_level(value, step) == round_level(target, step)

    @callback
    def _settle(self, entity_id: str, target: Any, value: Any) -> None:
        """An own command is finished. A position close to the requested one is the requested one from now on."""
        if self._is_reached(entity_id, target, target, value):
            self._aliases[entity_id] = {"reported": value, "val": target, "final": True}

    @callback
    def _report(self, state: HassState | None) -> None:
        """Handle a state of an entity. An entity without a value keeps the last one."""
        if state is None or (value := state_value(state)) is None:
            return
        entity_id = state.entity_id
        if self._awnings.holds(entity_id):
            return
        drive = self._drives.get(entity_id)
        if drive is None and self._blinds.is_tilting(entity_id):
            if self._blinds.is_shift(entity_id, value):
                return
            # a person drives it
            self._blinds.cancel(entity_id)

        if is_moving(state):
            self._report_moving(state, value, drive)
            return
        if drive is None:
            if (cached := self._foreign.get(entity_id)) is not None and not cached.ack:
                # the end of the drive was not seen, e.g. because of a longer restart
                self._settle(entity_id, cached.val, value)
            elif self._awaits_tilt(entity_id, value):
                self._wait_for_tilt(entity_id)
                return
            self._accept(entity_id, value)
            return

        if not drive.commanded or drive.timed_out:
            if drive.settling and self._awaits_tilt(entity_id, value):
                return
            self._finish_drive(entity_id, value)
            return
        reported, value = value, self._unalias(entity_id, value)
        if drive.previous is _UNKNOWN:
            drive.previous = value
        if _same(value, drive.target):
            self._finish_drive(entity_id, reported)
        elif not drive.moved and self.hass.loop.time() >= drive.deadline:
            self._finish_drive(entity_id, reported)
        elif drive.timer is None or drive.held is None or not _same(drive.held, value):
            drive.held = value
            if drive.moved or drive.stopped:
                # stopped, but the final position may follow
                seconds: float = STOP_SETTLE
            elif _same(value, drive.previous):
                # the command did not reach the motor yet
                seconds = drive.deadline - self.hass.loop.time()
            else:
                seconds = REPORT_SETTLE
            self._start_timer(entity_id, drive, seconds)

    @callback
    def _report_moving(self, state: HassState, value: Any, drive: _Drive | None) -> None:
        """Hold back the positions of a driving cover until it stops."""
        entity_id = state.entity_id
        now = self.hass.loop.time()
        if drive is not None and drive.timed_out:
            self._accept(entity_id, value, travelled=True)
            return
        if drive is None or (not drive.moved and now >= drive.deadline):
            # not caused by a command, or by one that is long gone
            if drive is not None:
                drive.cancel_timer()
            drive = self._drives[entity_id] = _Drive(deadline=now + MOVING_TIMEOUT)
        drive.held = None
        if not drive.moved:
            if drive.commanded:
                alias = self._aliases.get(entity_id)
                goal = drive.target if alias is None else alias["reported"]
                # still driving in the other direction: this stop is not the end of the requested drive
                drive.moved = value <= goal if state.state == CoverState.OPENING else value >= goal
            else:
                drive.moved = True
            if drive.moved:
                drive.deadline = now + MOVING_TIMEOUT
        self._start_timer(entity_id, drive, max(drive.deadline - now, 0))

    @callback
    def _start_timer(self, entity_id: str, drive: _Drive, seconds: float) -> None:
        drive.cancel_timer()
        drive.timer = self.hass.loop.call_later(seconds, self._drive_timeout, entity_id, drive)

    @callback
    def _drive_timeout(self, entity_id: str, drive: _Drive) -> None:
        """Take over what the entity reports now."""
        drive.timer = None
        if self._drives.get(entity_id) is not drive:
            return
        state = self.hass.states.get(entity_id)
        value = state_value(state)
        moving = state is not None and is_moving(state)
        if moving:
            self.log.debug("%s is still %s after %s s", entity_id, state.state, MOVING_TIMEOUT)
            drive.timed_out = True
        else:
            del self._drives[entity_id]
        if value is not None:
            if drive.commanded and not moving:
                self._settle(entity_id, drive.target, value)
            self._accept(entity_id, value, travelled=drive.commanded or drive.timed_out)

    @callback
    def _finish_drive(self, entity_id: str, value: Any) -> None:
        """Take over the reported value as the end of the drive."""
        drive = self._drives.get(entity_id)
        commanded = drive is not None and drive.commanded
        if commanded:
            self._settle(entity_id, drive.target, value)
        self._forget_drive(entity_id)
        if drive is not None and not commanded and not drive.settling and self._awaits_tilt(entity_id, value):
            self._wait_for_tilt(entity_id)
            return
        self._accept(entity_id, value, travelled=commanded)

    @callback
    def _accept(self, entity_id: str, value: Any, *, travelled: bool = False) -> None:
        """Take over a position. `travelled`: at the end of an own drive, slats that have turned do not explain it."""
        if not travelled and self._is_turned(entity_id, value):
            # the position before, the next turn is compared with the one of now
            cached = self._foreign[entity_id].val
            self._aliases[entity_id] = {"reported": value, "val": cached, "final": True}
            self._note_tilt(entity_id)
            self._write_foreign(entity_id, cached, True, FROM_HASS)
            return
        self._note_tilt(entity_id)
        value = self._unalias(entity_id, value)
        if not travelled and self._stays(entity_id, value):
            value = self._foreign[entity_id].val
        alias = self._aliases.get(entity_id)
        if alias is not None and not _same(alias["val"], value):
            del self._aliases[entity_id]
        if self._is_tilt_only(entity_id, value):
            value = self._foreign[entity_id].val
        self._write_foreign(entity_id, value, True, FROM_HASS)

    def _is_tilt_only(self, entity_id: str, value: Any) -> bool:
        """The position only changed a little, as it happens when an awning is tilted. This is no manual drive."""
        old = self._foreign.get(entity_id)
        return (
            old is not None
            and is_cover(entity_id)
            and is_finite(old.val)
            and is_finite(value)
            and abs(value - old.val) <= LEVEL_TOLERANCE
            and (row := self.awning(entity_id)) is not None
            and tilt_axis(self.hass, row) is not None
        )

    # ---- holidays -----------------------------------------------------------------------------------

    @callback
    def _write_holiday(self, state_id: str, value: bool) -> None:
        old = self._foreign.get(state_id)
        if not self._stopped and (old is None or old.val is not value):
            self._write_foreign(state_id, value, True, FROM_HASS)

    @callback
    def _refresh_holidays(self, _now: datetime | None = None) -> None:
        if self._holidays.sources and not self._unloading:
            self.create_task(self._holidays.async_refresh(), "refresh of the holidays")

    @callback
    def _holiday_entity_changed(self, _event: Event[Any]) -> None:
        self._refresh_holidays()

    # ---- events -------------------------------------------------------------------------------------

    def subscribe_states(self, pattern: str) -> None:
        """Subscribe to own states."""
        self.subscribe_foreign_states(f"{self.namespace}.{pattern}")

    def subscribe_foreign_states(self, pattern: str) -> None:
        """Subscribe to foreign states."""
        if not pattern:
            return
        if pattern.endswith("*"):
            self._subscribed_prefixes.add(pattern[:-1])
            return
        self._subscribed.add(pattern)
        if self._relative(pattern) is None:
            self._track(pattern)

    def _is_subscribed(self, state_id: str) -> bool:
        return state_id in self._subscribed or any(state_id.startswith(prefix) for prefix in self._subscribed_prefixes)

    @callback
    def _emit(self, state_id: str, state: State) -> None:
        """Deliver an event, but never within the call that caused it."""
        if self.adapter is None or self._unloading or not self._is_subscribed(state_id):
            return
        self._queue.append((state_id, replace(state)))
        if not self._drain_scheduled:
            self._drain_scheduled = True
            self.hass.loop.call_soon(self._drain)

    @callback
    def _drain(self) -> None:
        self._drain_scheduled = False
        # only the events of this round, the others follow with the next one
        for _ in range(len(self._queue)):
            if self._unloading or not self._queue:
                return
            state_id, state = self._queue.popleft()
            self.create_task(self.adapter.on_state_change(state_id, state), "onStateChange")
        if self._queue and not self._drain_scheduled:
            self._drain_scheduled = True
            self.hass.loop.call_soon(self._drain)

    # ---- objects / configuration --------------------------------------------------------------------

    async def create_state_object(self, state_id: str, common: dict[str, Any]) -> None:
        """Create an own state unless it exists."""
        if state_id not in self.objects:
            self.objects[state_id] = dict(common)
            self._schedule_save(SAVE_DELAY_OWN)

    async def get_state_objects(self, pattern: str) -> list[str]:
        """Return the ids of the own states."""
        if pattern.endswith("*"):
            return [state_id for state_id in self.objects if state_id.startswith(pattern[:-1])]
        return [pattern] if pattern in self.objects else []

    def del_object(self, state_id: str) -> None:
        """Delete an own state."""
        state_id = self._relative(state_id) or state_id
        self.objects.pop(state_id, None)
        self.states.pop(state_id, None)
        self._schedule_save(SAVE_DELAY_OWN)
        async_dispatcher_send(self.hass, SIGNAL_STATE, state_id, None)

    async def update_config(self, changes: dict[str, Any]) -> None:
        """Store changed settings. The running core already uses them, so there is no reload."""
        changes = dict(changes)
        if changes.get(CONF_EVENTS) is not None:
            changes[CONF_EVENTS] = restore_contact_states(
                [strip_runtime_fields(row) for row in changes[CONF_EVENTS]], self.entry.options.get(CONF_EVENTS)
            )
        self.hass.config_entries.async_update_entry(self.entry, options={**self.entry.options, **changes})

    async def get_system_coordinates(self) -> tuple[Any, Any] | None:
        """Return the location of Home Assistant."""
        return self.hass.config.latitude, self.hass.config.longitude


def storage_key(entry_id: str) -> str:
    """Name of the store of a config entry."""
    return f"{DOMAIN}.{entry_id}"


def follow_names(data: dict[str, Any], config: Mapping[str, Any]) -> dict[str, Any]:
    """Stored data with the current names of the devices: a renamed device keeps its states."""
    before: dict[str, str] = data.get("devices") or {}
    names = {device_id: name for name, device_id in device_ids(config).items()}
    renamed = {old: names[device_id] for device_id, old in before.items() if names.get(device_id, old) != old}
    # a deleted device whose name is used by another one now
    replaced = {old for device_id, old in before.items() if device_id not in names} & set(names.values())
    if not renamed and not replaced:
        return data

    def follow(values: Mapping[str, Any], prefix: str = "") -> dict[str, Any]:
        result = {}
        for key, value in values.items():
            head, name = key, None
            if not prefix:
                head, name = "", key
            elif key.startswith(prefix) and key.count(".") >= 2:
                channel, name = key.removeprefix(prefix).split(".", 1)
                head = f"{prefix}{channel}."
            if name is None:
                result[key] = value
            elif name in renamed:
                result[f"{head}{renamed[name]}"] = value
            elif name not in replaced:
                result[key] = value
        return result

    data = {**data, "reasons": follow(data.get("reasons", {}))}
    for key in ("states", "objects"):
        data[key] = follow(data.get(key, {}), "shutters.")
    if stored := data["states"].get(_CURRENT_STATES):
        full = {row_name(row): row["shutterName"] for row in config[CONF_EVENTS]}
        try:
            rows = follow(json.loads(stored["val"]))
            rows = {name: {**row, "shutterName": full.get(name, row.get("shutterName"))} for name, row in rows.items()}
        except (TypeError, ValueError, AttributeError):
            return data
        data["states"][_CURRENT_STATES] = {**stored, "val": json.dumps(rows)}
    return data


async def async_remove_store(hass: HomeAssistant, entry_id: str) -> None:
    """Delete the stored states of a config entry."""
    await Store(hass, STORAGE_VERSION, storage_key(entry_id)).async_remove()
