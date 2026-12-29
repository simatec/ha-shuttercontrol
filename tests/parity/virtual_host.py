"""Runs the Python core in virtual time, without Home Assistant.

Counterpart of recorder/sim.js, which runs the original adapter: same scenarios, same model of time, same trace.

Model: every state access is one entry of a FIFO queue. An entry is only processed when everything the previous one
triggered is done. Virtual time advances to the next timer when the queue is empty. Timers of the same instant run in
this order: scheduled jobs, timers of the core, outside world (devices, sensors, users).
"""

from __future__ import annotations

import asyncio
from bisect import bisect_left
from collections import deque
from collections.abc import Callable, Coroutine
import copy
from datetime import UTC, datetime, timedelta
import heapq
import importlib.util
import inspect
import json
import logging
import math
from pathlib import Path
import re
import sys
import types
from typing import Any
from zoneinfo import ZoneInfo

ROOT = Path(__file__).parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if importlib.util.find_spec("homeassistant") is None:
    # the package around the core needs Home Assistant, the core does not
    _package = types.ModuleType("custom_components.shuttercontrol")
    _package.__path__ = [str(ROOT / "custom_components" / "shuttercontrol")]
    sys.modules["custom_components.shuttercontrol"] = _package

from custom_components.shuttercontrol.core.host import Host  # noqa: E402
from custom_components.shuttercontrol.core.types import AdapterConfig, ShutterSettings, State  # noqa: E402

TZ = ZoneInfo("Europe/Berlin")
NS = "shuttercontrol.0"
OWN = f"system.adapter.{NS}"
DEVICE = "system.adapter.device.0"
WEB = "system.adapter.web.0"
DEFAULTS = json.loads((Path(__file__).parent / "defaults.json").read_text(encoding="utf-8"))
RUNTIME = (
    "currentAction",
    "currentHeight",
    "oldHeight",
    "triggerHeight",
    "triggerAction",
    "firstCompleteUp",
    "sunProtectEndtimerid",
    "alarmTriggerAction",
    "alarmTriggerLevel",
    "lastAutoAction",
)
_OWN_ID = re.compile(r"^(control|shutters|info)\.")


def _json(value: Any) -> Any:
    """What is left of a value after JSON.stringify: NaN becomes null, 50.0 becomes 50."""
    if isinstance(value, float):
        if not math.isfinite(value):
            return None
        if value.is_integer():
            return int(value)
    return value


def _same(left: Any, right: Any) -> bool:
    if isinstance(left, bool) != isinstance(right, bool):
        return False
    return bool(left == right)


# ---------------------------------------------------------------------------------------------- node-schedule
def parse_cron(expression: str) -> list[int | tuple[int] | None] | None:
    """Fields (second, minute, hour): number, (step,) or None for '*'. None if the expression is invalid."""
    fields = expression.split()
    if len(fields) == 5:
        fields.insert(0, "0")
    if len(fields) != 6 or fields[3:] != ["*", "*", "*"]:
        return None
    result: list[int | tuple[int] | None] = []
    for field, limit in zip(fields[:3], (59, 59, 23), strict=True):
        if field == "*":
            result.append(None)
        elif re.fullmatch(r"\*/[1-9]\d*", field):
            result.append((int(field[2:]),))
        elif re.fullmatch(r"\d+", field) and int(field) <= limit:
            result.append(int(field))
        else:
            return None
    return result


def next_fire(fields: list[int | tuple[int] | None], after_ms: int) -> int:
    """Next time of a cron expression after the given time, as cron-parser calculates it in local time."""
    second, minute, hour = fields
    base = datetime.fromtimestamp(after_ms // 1000, TZ)
    if hour is None:
        # every hour: real time counts, also when the clock is changed
        assert second == 0
        candidate = datetime.fromtimestamp(after_ms // 60000 * 60, UTC)
        while True:
            candidate += timedelta(minutes=1)
            local = candidate.astimezone(TZ)
            if minute is None or (
                local.minute % minute[0] == 0 if isinstance(minute, tuple) else local.minute == minute
            ):
                return int(candidate.timestamp() * 1000)
    assert isinstance(hour, int)
    assert isinstance(minute, int)
    assert isinstance(second, int)
    candidate = base.replace(hour=hour, minute=minute, second=second, microsecond=0)
    if candidate.replace(tzinfo=None) <= base.replace(tzinfo=None, microsecond=0):
        candidate = (candidate + timedelta(days=1)).replace(fold=0)
    # a time that is skipped by the change to summer time runs one hour later (fold=0 of zoneinfo does this)
    return int(candidate.timestamp() * 1000)


class VirtualLoop(asyncio.SelectorEventLoop):
    """Event loop that only runs what is ready."""

    def run_ready(self) -> None:
        """Run all callbacks that are ready and the ones they cause."""
        while self._ready:  # type: ignore[attr-defined]
            self.call_soon(self.stop)
            self.run_forever()


class _TraceLog(logging.Handler):
    def __init__(self, world: World) -> None:
        super().__init__()
        self.world = world

    def emit(self, record: logging.LogRecord) -> None:
        level = {"WARNING": "warn"}.get(record.levelname, record.levelname.lower())
        if level != "debug" or self.world.scenario.get("debug"):
            self.world.log("L", level, record.getMessage())


class World:
    """States, devices and time."""

    def __init__(self, scenario: dict[str, Any], *, immediate: bool = False) -> None:
        self.scenario = scenario
        self.immediate = immediate
        self.start = round(datetime.fromisoformat(scenario["start"]).timestamp() * 1000)
        self.now = self.start
        self.loop = VirtualLoop()
        self.timers: list[tuple[int, int, int, list[Callable[[], Any]]]] = []
        self.seq = 0
        self.ops: deque[Callable[[], None]] = deque()
        self.states: dict[str, State] = {}
        self.objects: set[str] = set()
        self.trace: list[list[Any]] = []
        self.host: VirtualHost | None = None
        self.adapter: Any = None
        self.moves: dict[str, list[list[Callable[[], Any]]]] = {}
        self.position: dict[str, Any] = {}
        self.shutter_ids: set[str] = set()
        self.saved_config: dict[str, Any] = {}
        # not part of the trace, the original has nothing like it: drives with their reason, last known values of the
        # conditions, last moment an instance was running
        self.reasons: list[tuple[int, str, Any, str]] = []
        self.conditions: dict[str, bool] = {}
        self.alive: int | None = scenario.get("alive")
        self.levels: dict[str, Any] = {}
        # values by time, the real position of a device is "<id>.real"
        self.history: dict[str, list[tuple[int, Any]]] = {}

    def log(self, kind: str, *entry: Any) -> None:
        self.trace.append([kind, self.now - self.start, *entry])

    def add_timer(self, ms: float, prio: int, callback: Callable[[], Any]) -> list[Callable[[], Any]]:
        self.seq += 1
        cell = [callback]
        delay = math.floor(ms) if ms > 0 else 0
        heapq.heappush(self.timers, (self.now + delay, prio, self.seq, cell))
        return cell

    def _remember(self, state_id: str, value: Any) -> None:
        name = state_id.removeprefix(f"{NS}.")
        self.history.setdefault(name, []).append((self.now, value))
        if state_id in self.position:
            self.history.setdefault(f"{name}.real", []).append((self.now, self.position[state_id]))

    # ---- states
    def write(self, state_id: str, val: Any, ack: bool, from_: str) -> None:
        old = self.states.get(state_id)
        value = _json(val)
        lc = self.now if old is None or not _same(old.val, value) else old.lc
        self.states[state_id] = State(value, ack, self.now, lc, from_)
        self._remember(state_id, value)
        host = self.host
        if host is not None and host.wants(state_id):
            state = State(value, ack, self.now, lc, from_)

            def deliver() -> None:
                if not host.dead:
                    host.create_task(self.adapter.on_state_change(state_id, state), "stateChange")

            self.ops.append(deliver)

    def drive(self, state_id: str, target: Any) -> None:
        """Move a device: positions on the way, then the target."""
        config = self.scenario.get("device") or {}
        device = {"run": 20, "steps": 0, "off": 0, **config.get("*", {}), **config.get(state_id, {})}
        if device.get("dead"):
            return
        for cell in self.moves.get(state_id, []):
            cell.clear()
        to = float(target) + device["off"]
        start = float(self.position.get(state_id) or 0)
        ms = device["run"] * 1000 + 137
        steps = device["steps"]
        cells = []

        def report(pos: Any) -> Callable[[], None]:
            def callback() -> None:
                self.position[state_id] = pos
                self.write(state_id, pos, True, DEVICE)

            return callback

        for n in range(1, steps + 1):
            pos = math.floor(start + (to - start) * n / (steps + 1) + 0.5)
            cells.append(self.add_timer(ms * n // (steps + 1), 2, report(pos)))
        cells.append(self.add_timer(ms, 2, report(_json(to))))
        self.moves[state_id] = cells

    def external(self, event: dict[str, Any]) -> None:
        """Something happens outside of the adapter."""
        if "set" in event:
            state_id, val, *rest = event["set"]
            opt = rest[0] if rest else {}
            own = bool(_OWN_ID.match(state_id))
            if state_id in self.shutter_ids:
                self.position[state_id] = val
                for cell in self.moves.get(state_id, []):
                    cell.clear()
            self.write(
                f"{NS}.{state_id}" if own else state_id,
                val,
                opt.get("ack", not own),
                opt.get("from") or (WEB if own else DEVICE),
            )
        elif "move" in event:
            state_id, level = event["move"]
            self.write(state_id, level, False, WEB)
            self.drive(state_id, level)

    # ---- run
    def settle(self) -> None:
        self.loop.run_ready()
        while self.ops:
            operation = self.ops.popleft()
            self.loop.call_soon(operation)
            self.loop.run_ready()

    def start_instance(self) -> None:
        from custom_components.shuttercontrol.core.adapter import Shuttercontrol

        config = AdapterConfig(copy.deepcopy(self.saved_config))
        if "events" in config:
            config["events"] = [ShutterSettings(row) for row in config["events"]]
        self.shutter_ids = {row["name"] for row in config["events"] or [] if row["name"]}
        self.host = VirtualHost(self, config)
        self.adapter = Shuttercontrol(self.host)
        self.host.create_task(self.adapter.on_ready(), "ready")

    def stop_instance(self) -> None:
        host = self.host
        assert host is not None
        host.stopping = True
        task = host.create_task(self.adapter.on_unload(), "unload")
        self.loop.run_ready()
        while not task.done() and self.ops:
            self.loop.call_soon(self.ops.popleft())
            self.loop.run_ready()
        host.kill()
        self.loop.run_ready()

    def restart(self, change: dict[str, Any]) -> None:
        self.stop_instance()
        self.saved_config.update(copy.deepcopy(change.get("config") or {}))
        if "shutters" in change:
            self.saved_config["events"] = rows(change["shutters"])
        self.add_timer(change.get("down", 5) * 1000, 2, lambda: self.loop.call_soon(self.start_instance))

    def run(self) -> dict[str, Any]:
        scenario = self.scenario
        old = self.now - 86400000
        for state_id, default in DEFAULTS["states"].items():
            self.states[f"{NS}.{state_id}"] = State(default, True, old, old, OWN)
        for state_id, value in (scenario.get("states") or {}).items():
            own = bool(_OWN_ID.match(state_id))
            full = f"{NS}.{state_id}" if own else state_id
            state = value if isinstance(value, dict) else {"val": value}
            changed = round(self.now - state.get("ago", 86400) * 1000)
            self.states[full] = State(
                state["val"], state.get("ack", True), changed, changed, state.get("from") or (OWN if own else DEVICE)
            )
            self.position[state_id] = state["val"]
            self._remember(full, state["val"])
            if state_id.startswith("shutters.auto"):
                self.objects.add(state_id)
        self.saved_config = {
            **copy.deepcopy(DEFAULTS["native"]),
            **copy.deepcopy(scenario.get("config") or {}),
            "events": rows(scenario.get("shutters") or []),
        }
        if scenario.get("noEvents"):
            del self.saved_config["events"]
        for event in scenario.get("timeline") or []:
            if "restart" in event:
                self.add_timer(event["t"] * 1000, 2, lambda change=event["restart"]: self.restart(change))
            else:
                self.add_timer(event["t"] * 1000, 2, lambda ev=event: self.external(ev))
        self.loop.call_soon(self.start_instance)
        end = self.start + scenario["duration"] * 1000
        while True:
            self.settle()
            while self.timers and not self.timers[0][3]:
                heapq.heappop(self.timers)
            host = self.host
            assert host is not None
            job = host.jobs[0] if host.jobs and not host.dead else None
            timer = self.timers[0] if self.timers else None
            if job and (timer is None or job[0] <= timer[0]):
                if job[0] > end:
                    break
                self.now = max(self.now, job[0])
                self.loop.call_soon(host.run_job)
            elif timer:
                if timer[0] > end:
                    break
                heapq.heappop(self.timers)
                self.now = max(self.now, timer[0])
                callback = timer[3].pop()
                if timer[1] == 2:
                    callback()
                else:
                    self.loop.call_soon(callback)
            else:
                break
        final = {}
        for row in self.adapter.shutter_settings or []:
            entry = {}
            for key in RUNTIME:
                value = row.get(key)
                if value is not None:
                    entry[key] = "timer" if not isinstance(value, (str, int, float)) else _json(value)
            final[row["shutterName"]] = entry
        states = {
            state_id[len(NS) + 1 :]: [state.val, state.ack]
            for state_id, state in sorted(self.states.items())
            if state_id.startswith(f"{NS}.")
        }
        host.kill()
        self.loop.run_ready()
        self.loop.close()
        return {"name": scenario.get("name"), "trace": self.trace, "final": final, "states": states}


class VirtualHost(Host):
    """Runtime of one adapter instance."""

    def __init__(self, world: World, config: AdapterConfig) -> None:
        self.world = world
        self.config = config
        self.namespace = NS
        self.dead = False
        self.stopping = False
        self.last_alive = world.alive
        self.last_levels = dict(world.levels)
        self.tasks: set[asyncio.Task[Any]] = set()
        self.cells: list[list[Callable[[], Any]]] = []
        self.jobs: list[tuple[int, str, Any, Any]] = []
        self.exact: set[str] = set()
        self.wild: list[str] = []
        logger = logging.Logger("parity")
        logger.addHandler(_TraceLog(world))
        logger.setLevel(logging.DEBUG)
        self.log = logger

    def wants(self, state_id: str) -> bool:
        return not self.dead and (state_id in self.exact or any(state_id.startswith(p) for p in self.wild))

    def kill(self) -> None:
        self.dead = True
        self.jobs.clear()
        for cell in self.cells:
            cell.clear()
        for task in list(self.tasks):
            task.cancel()

    # ---- time
    def now(self) -> datetime:
        return datetime.fromtimestamp(self.world.now / 1000, TZ)

    def now_ms(self) -> int:
        return self.world.now

    async def delay(self, ms: float) -> None:
        future = self.world.loop.create_future()
        self.set_timeout(lambda: future.done() or future.set_result(None), ms)
        await future

    def set_timeout(self, callback: Callable[[], Any], ms: float) -> Any | None:
        if self.stopping:
            return None

        def run() -> None:
            result = callback()
            if inspect.isawaitable(result):
                self.create_task(result, "timeout")  # type: ignore[arg-type]

        if len(self.cells) > 500:
            self.cells = [cell for cell in self.cells if cell]
        cell = self.world.add_timer(ms if ms == ms else 0, 1, run)
        self.cells.append(cell)
        return cell

    def clear_timeout(self, handle: Any | None) -> None:
        if handle:
            handle.clear()

    # ---- node-schedule: a new job runs before the ones already planned for the same instant
    def _plan(self, fire: int, name: str, fields: Any, callback: Any) -> None:
        self.jobs.insert(bisect_left(self.jobs, fire, key=lambda job: job[0]), (fire, name, fields, callback))

    def schedule_job(self, name: str, cron: str, callback: Any) -> bool:
        fields = parse_cron(cron)
        if fields is None or any(job[1] == name for job in self.jobs):
            return False
        self._plan(next_fire(fields, self.world.now), name, fields, callback)
        return True

    def cancel_job(self, name: str) -> None:
        self.jobs = [job for job in self.jobs if job[1] != name]

    def run_job(self) -> None:
        fire, name, fields, callback = self.jobs.pop(0)
        self._plan(next_fire(fields, fire), name, fields, callback)
        result = callback()
        if inspect.isawaitable(result):
            self.create_task(result, name)  # type: ignore[arg-type]

    # ---- tasks
    def create_task(self, coro: Coroutine[Any, Any, Any], name: str) -> asyncio.Task[Any]:
        async def run() -> Any:
            try:
                return await coro
            except Exception as err:
                if not self.dead:
                    self.world.log("E", name, f"{type(err).__name__}: {err}")
                    if self.world.scenario.get("raise"):
                        raise

        task = asyncio.Task(run(), loop=self.world.loop, name=name, eager_start=True)
        if not task.done():
            self.tasks.add(task)
            task.add_done_callback(self.tasks.discard)
        return task

    # ---- states
    async def _op(self, operation: Callable[[], Any]) -> Any:
        """One round trip to the state database."""
        if self.world.immediate:
            return operation()
        future = self.world.loop.create_future()

        def process() -> None:
            if self.dead or future.done():
                return
            try:
                future.set_result(operation())
            except ValueError as err:
                future.set_exception(err)

        self.world.ops.append(process)
        return await future

    async def get_foreign_state(self, state_id: str) -> State | None:
        def read() -> State | None:
            state = self.world.states.get(state_id)
            return copy.copy(state) if state else None

        return await self._op(read)

    async def get_state(self, state_id: str) -> State | None:
        return await self.get_foreign_state(f"{self.namespace}.{state_id}")

    async def set_foreign_state(self, state_id: str, val: Any, ack: bool = False) -> None:
        def write() -> None:
            world = self.world
            if not state_id:
                raise ValueError('Error: invalid id ""')
            if state_id.endswith("."):
                return  # refused by the js-controller: a shutter without a name
            if state_id.startswith(f"{NS}."):
                relative = state_id[len(NS) + 1 :]
                world.log("W", relative, _json(val), ack)
                value = val
                if val is None and not relative.startswith("control."):
                    # undefined: the js-controller keeps the value
                    old = world.states.get(state_id)
                    value = old.val if old else None
                world.write(state_id, value, ack, OWN)
            else:
                world.log("D", state_id, _json(val))
                world.write(state_id, val, ack, OWN)
                if state_id in world.shutter_ids:
                    world.drive(state_id, val)

        await self._op(write)

    async def set_state(self, state_id: str, val: Any, ack: bool = False) -> None:
        await self.set_foreign_state(f"{self.namespace}.{state_id}", val, ack)

    def on_drive(self, row: ShutterSettings, level: int | float, reason: str) -> None:
        self.world.reasons.append((self.world.now, row["shutterName"], _json(level), reason))

    async def get_condition(self, entity_id: str) -> bool | None:
        value = await super().get_condition(entity_id) if self.is_available(entity_id) else None
        if value is not None:
            self.world.conditions[entity_id] = value
        return self.world.conditions.get(entity_id)

    def is_available(self, entity_id: str) -> bool:
        state = self.world.states.get(entity_id)
        return state is not None and state.val not in (None, "unavailable", "unknown")

    def last_alive_ms(self) -> int | None:
        return self.last_alive

    def store_alive(self, ms: int) -> None:
        self.world.alive = ms
        self.world.levels = {name: self.world.states[name].val for name in self.world.shutter_ids if name in self.world.states}

    def last_level(self, entity_id: str) -> int | float | None:
        return self.last_levels.get(entity_id)

    def subscribe_foreign_states(self, pattern: str) -> None:
        if pattern.endswith("*"):
            self.wild.append(pattern[:-1])
        else:
            self.exact.add(pattern)

    def subscribe_states(self, pattern: str) -> None:
        self.subscribe_foreign_states(f"{self.namespace}.{pattern}")

    # ---- objects
    async def create_state_object(self, state_id: str, common: dict[str, Any]) -> None:
        self.world.objects.add(state_id)

    async def get_state_objects(self, pattern: str) -> list[str]:
        prefix = pattern.rstrip("*")
        return sorted(state_id for state_id in self.world.objects if state_id.startswith(prefix))

    def del_object(self, state_id: str) -> None:
        self.world.log("X", state_id)
        self.world.objects.discard(state_id)
        self.world.states.pop(f"{NS}.{state_id}", None)

    async def update_config(self, changes: dict[str, Any]) -> None:
        self.world.log("C", list(changes))
        self.world.saved_config.update(json.loads(json.dumps(changes)))

    async def get_system_coordinates(self) -> tuple[Any, Any] | None:
        system = self.world.scenario.get("system")
        return (system.get("latitude"), system.get("longitude")) if system else None


def rows(shutters: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Shutter rows with the defaults of a new shutter; null removes a setting."""
    return [
        {key: value for key, value in {**DEFAULTS["row"], **row}.items() if value is not None}
        for row in copy.deepcopy(shutters)
    ]


def run_scenario(scenario: dict[str, Any], *, immediate: bool = False) -> dict[str, Any]:
    """Run one scenario and return its trace.

    immediate: state accesses return at once instead of one round trip after the other, as in Home Assistant.
    """
    return World(scenario, immediate=immediate).run()
