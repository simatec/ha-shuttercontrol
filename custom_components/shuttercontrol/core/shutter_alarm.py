"""Wind, rain, frost and fire alarm (port of src/lib/shutterAlarm.ts)."""

from __future__ import annotations

from typing import Any

from .after_alarm import BUTTON, RETURN, SCHEDULE, forget_decision, is_held, is_moved_by_window, save_position
from .awning import ALARM_ACTIONS, active_alarm, enabled_awnings, is_awning, retracted_level, start_hold
from .blind import ventilates
from .due import note_due
from .js import device_name, is_enabled, is_finite, js_str, loose_eq, parse_float, to_number, truthy
from .level import shutter_level
from .permission import LOCKED, VENTILATION, WINDOW, is_closed_position, is_closing_locked, more_open, why_blocked
from .reasons import ALARM_END, ALARM_REASONS
from .set_shutter import set_shutter_info, set_shutter_state
from .types import ShutterSettings, State
from .waits import PERSON, is_void, start_wait
from .window import Window, read_window

# alarm type -> switch of the shutter row
_ENABLE_KEYS = {
    "alarmWind1": "enableAlarmWind1",
    "alarmWind2": "enableAlarmWind2",
    "alarmRain": "enableAlarmRain",
    "alarmFrost": "enableAlarmFrost",
    "alarmFire": "enableAlarmFire",
}
# alarm type -> currentAction while the alarm is active
_ACTIONS = {
    "alarmWind1": "wind1",
    "alarmWind2": "wind2",
    "alarmRain": "rain",
    "alarmFrost": "frost",
    "alarmFire": "fire",
}


async def _read_alarm(adapter: Any, alarm_type: str) -> Any:
    """Value of the alarm state, False when it is not configured or has no value."""
    state_id = adapter.config[alarm_type]
    state = await adapter.get_foreign_state(state_id) if state_id != "" else None
    return state.val if state is not None and state.val is not None else False


class _ShutterAlarm:
    """One shutter in one run of an alarm."""

    def __init__(
        self,
        adapter: Any,
        rows: list[ShutterSettings],
        row: ShutterSettings,
        levels: dict[str, Any],
        pending_alarm: bool,
        status: dict[str, Any],
    ) -> None:
        self.adapter = adapter
        self.rows = rows
        self.row = row
        self.name = js_str(row["shutterName"])
        self.name_device = device_name(self.name)
        self.convert_shutter = parse_float(row["heightDown"]) > parse_float(row["heightUp"])
        self.levels = levels
        self.pending_alarm = pending_alarm
        self.status = status
        self.current_value = ""
        self.window_closed = False

    async def read_window(self) -> None:
        row = self.row
        state = await self.adapter.get_foreign_state(row["triggerID"]) if row["triggerID"] != "" else None
        self.current_value = js_str(state.val) if state is not None and state.val is not None else ""
        must_value = js_str(row["triggerState"]) if truthy(row["triggerState"]) else ""
        if row["triggerStateTilted"] == "none":
            must_value_tilted = js_str(row["triggerState"])
        else:
            must_value_tilted = js_str(row["triggerStateTilted"]) if truthy(row["triggerStateTilted"]) else ""
        self.window_closed = self.current_value in (must_value, must_value_tilted)

    @property
    def after_close(self) -> bool:
        """The window is open and the drive is made up for after closing it."""
        return self.current_value != "" and not self.window_closed and loose_eq(self.row["driveAfterClose"], True)

    def _off(self, *alarm_types: str) -> bool:
        """All given alarms are inactive (== false)."""
        return all(loose_eq(self.status[alarm_type], False) for alarm_type in alarm_types)

    def _on(self, alarm_type: str) -> bool:
        return loose_eq(self.status[alarm_type], True)

    async def _read_level(self) -> tuple[Any, int | float] | None:
        """Current level of the shutter: raw value and rounded value. None when it has no value."""
        state = await self.adapter.get_foreign_state(self.row["name"])
        if state is None or state.val is None:
            return None
        return state.val, shutter_level(self.adapter, self.row, state.val)

    # ---- steps ------------------------------------------------------------------------------------
    def _save_position(self, level: float, *, after_close: bool) -> None:
        """Remember the position to drive back to when the alarm has ended, see after_alarm.py."""
        save_position(
            self.row, level, after_close=after_close, fire=self._on("alarmFire"), contact=self.current_value
        )

    def _set_target(self, level: Any, action: Any) -> None:
        row = self.row
        row["currentHeight"] = row["triggerHeight"] = level
        row["currentAction"] = row["triggerAction"] = action

    async def _drive(self, text: str) -> None:
        await set_shutter_state(
            self.adapter, self.rows, self.row, parse_float(self.row["currentHeight"]), self.name_device, text,
            reason=ALARM_REASONS.get(self.row["currentAction"], ALARM_END),
        )

    async def _drive_to_alarm_level(self, alarm_type: str, reason: str, text: str) -> None:
        self._set_target(parse_float(self.levels[alarm_type]), _ACTIONS[alarm_type])
        await self._drive(reason)
        self.adapter.log.debug(
            f"shutter alarm {text} {self.name} old height: {js_str(self.row['oldHeight'])}% "
            f"new height: {js_str(self.row['currentHeight'])}%"
        )

    async def _already_at_alarm_level(self, alarm_type: str, text: str) -> None:
        self._set_target(parse_float(self.levels[alarm_type]), _ACTIONS[alarm_type])
        await set_shutter_info(
            self.adapter, self.rows, self.row, self.name_device, reason=ALARM_REASONS[_ACTIONS[alarm_type]]
        )
        self.adapter.log.debug(
            f"shutter alarm {text} {self.name} already at: {js_str(self.row['currentHeight'])}% - "
            f"setting current action: {js_str(self.row['currentAction'])}"
        )

    async def _drive_back(self, title: str, text: str, reason: str, reason_trigger: str, *, fire_blocks: bool) -> None:
        """No other alarm is active: back to the position that applies without the alarm."""
        row = self.row
        debug = self.adapter.log.debug
        if not has_alarm_trigger_level(row):
            # no position was saved before the alarm (e.g. shutter added while the alarm was active)
            debug(f"Alarm {title} ended for {self.name}: no saved position - shutter stays where it is")
        elif row.manual_pending or (not is_held(row) and row.after_alarm is None):
            debug(f"Alarm {title} ended for {self.name}: it was not moved or a person has moved it - nothing to do")
        elif not fire_blocks or self._off("alarmFire"):
            await self._go_to(
                parse_float(row["alarmTriggerLevel"]), row["alarmTriggerAction"], reason, reason_trigger,
                f"shutter alarm {text} endet and no other alarm is pending {self.name}",
            )

    async def _go_to(self, target: int | float, action: Any, reason: str, reason_trigger: str, ended: str) -> None:
        """The alarm does not hold the shutter any more: to the target, as far as the window allows it."""
        row = self.row
        debug = self.adapter.log.debug
        current = await self._read_level()
        if current is None:
            return
        level = current[1]
        if (
            (is_closed_position(row, target, action) or target == parse_float(self.levels["alarmFrost"]))
            and row.after_alarm != BUTTON
            and more_open(row, level, target)
            and await is_closing_locked(self.adapter, row)
        ):
            self.adapter.log.info(f"Alarm ended for {self.name}, but the closing is locked - nothing sent")
            self._set_target(level, "none")
            forget_decision(row)
            row.stored_drive = None
            await set_shutter_info(self.adapter, self.rows, row, self.name_device, reason=ALARM_END)
            note_due(self.adapter, row, "down", target, LOCKED)
            return
        window = await read_window(self.adapter, row)
        before, decided, waited = row.before_alarm, row.after_alarm, row.stored_drive

        if (for_window := await self._window_level(window, target, action)) is not None:
            row["triggerHeight"], row["triggerAction"] = target, action
            row["currentHeight"], row["currentAction"] = for_window, "triggered"
            if level == for_window:
                await set_shutter_info(self.adapter, self.rows, row, self.name_device, reason=ALARM_END)
            else:
                await self._drive(reason_trigger)
            # a drive that waited for the window or would have done so still waits
            waits = decided if loose_eq(row["driveAfterClose"], True) else None
            row.stored_drive = waited or waits
        elif self._may_go(window, level, target):
            self._set_target(target, action)
            if level != target:
                await self._drive(reason)
                debug(f"{ended} old height: {js_str(row['oldHeight'])}% new height: {js_str(row['currentHeight'])}%")
            else:
                await set_shutter_info(self.adapter, self.rows, row, self.name_device, reason=ALARM_END)
                debug(
                    f"{ended} already at: {js_str(row['currentHeight'])}% - "
                    f"setting current action: {js_str(row['currentAction'])}"
                )
        else:
            # the position to return to when the window is closed
            row["triggerHeight"], row["triggerAction"] = target, action
            if waited is None and decided is None and (before is None or before[0] == target):
                waited = RETURN
            elif waited is None and loose_eq(row["driveAfterClose"], True):
                waited = decided or SCHEDULE
            if before is not None and more_open(row, before[0], level):
                row["currentHeight"], row["currentAction"] = before
                await self._drive(reason)
            else:
                row["currentHeight"] = level
                if row["currentAction"] in ALARM_ACTIONS:
                    row["currentAction"] = "triggered"
                self.adapter.log.info(f"Alarm ended for {self.name}, but the window / door is open - nothing sent")
                await set_shutter_info(self.adapter, self.rows, row, self.name_device, reason=ALARM_END)
            row.stored_drive = waited
            debug(f"save new trigger action: {js_str(row['triggerAction'])}")
            debug(f"save new trigger height: {js_str(row['triggerHeight'])}%")

    def _may_go(self, window: Window, level: float, target: float) -> bool:
        """The window does not block the way to the target."""
        row = self.row
        if not window.configured or window.closed or level == target:
            return True
        decided = row.after_alarm is not None
        if row.stored_drive is not None and not decided and not (window.released and row["triggerChange"] == "off"):
            # it waited for the window before the alarm
            return False
        opening = more_open(row, target, level)
        returns = not decided and (row.before_alarm is None or row.before_alarm[0] == target)
        return (opening and returns) or window.released or window.allows(opening=opening)

    async def _window_level(self, window: Window, target: float, action: Any) -> int | float | None:
        """Position the open or tilted window needs now, None: it needs none."""
        row = self.row
        if self.current_value == "" or not window.configured or window.closed:
            return None
        level = parse_float(row["triggerDriveTildet" if window.released else "triggerDrive"])
        if not is_finite(level):
            return None
        only_slats = level == target and ventilates(row, target, action)
        # the window had moved the shutter before the alarm and nothing else was decided since then
        moved = (
            row.after_alarm is None and row.before_alarm is not None and is_moved_by_window(row.before_alarm[1])
        )
        # a window that has not changed since then does not raise the shutter, it did not do so without the alarm
        changed = row.before_window is None or row.before_window != self.current_value
        if row["triggerChange"] in ("onlyUp", "upDown") and (
            moved or changed and await why_blocked(self.adapter, row, WINDOW, opening=True) is None
        ):
            return level if more_open(row, level, target) or only_slats else None
        if moved:
            return level
        if (
            row["useOpenWindowLevel"] is True
            and action in ("down", "middle", "Xmas")
            and (window.released or row["autoDrive"] not in ("onlyUp", "off"))
            and (level != target or only_slats)
            and await why_blocked(self.adapter, row, VENTILATION, opening=True) is None
        ):
            return level
        return None

    async def _drive_to_next_alarm(self, title: str, reason: str, *others: str) -> None:
        """Another alarm is still active. `others`: ascending priority, the last active one wins."""
        row = self.row
        self.adapter.log.info(f"Alarm {title} endet for ID: {self.name} driving to next highest alarm priority")
        if not self._off("alarmFire"):
            return
        current = await self._read_level()
        active = [alarm_type for alarm_type in others if self._on(alarm_type)]
        if current is None or not active:
            return
        if active != ["alarmFrost"]:
            alarm_type = active[-1]
            self._save_position(current[1], after_close=self.after_close)
            self._set_target(self.levels[alarm_type], _ACTIONS[alarm_type])
            await self._drive(reason)
            self.adapter.log.debug(
                f"shutter alarm {js_str(row['currentAction'])} {self.name} old height: {js_str(row['oldHeight'])}% "
                f"new height: {js_str(row['currentHeight'])}%"
            )
            return
        if not has_alarm_trigger_level(row) or (not is_held(row) and row.after_alarm is None):
            return
        target, action = parse_float(row["alarmTriggerLevel"]), row["alarmTriggerAction"]
        if action in ("down", "Xmas"):
            # frost only concerns closed shutters
            target, action = parse_float(self.levels["alarmFrost"]), "frost"
        await self._go_to(target, action, reason, reason, f"shutter alarm {js_str(action)} {self.name}")

    # ---- alarm types ------------------------------------------------------------------------------
    async def wind1(self) -> None:
        if truthy(self.status["alarmWind1"]):
            await self._storm("alarmWind1", "wind 1", "Alarm #100")
        elif not self.pending_alarm and self._off("alarmFrost"):
            await self._drive_back(
                "Wind 1", "wind 1", "Alarm Wind 1 ended", "#Shutter alarm wind1 end", fire_blocks=False
            )
        else:
            await self._drive_to_next_alarm(
                "Wind 1", "#Shutter alarm wind1 end", "alarmFrost", "alarmWind2", "alarmRain"
            )

    async def _storm(self, alarm_type: str, text: str, reason: str) -> None:
        """Wind 1 or rain alarm: always to the alarm level, unless there is a fire alarm."""
        current = await self._read_level()
        if current is None or not self._off("alarmFire"):
            return
        level = current[1]
        target = parse_float(self.levels[alarm_type])
        self._save_position(level, after_close=self.after_close)
        if level != target:
            await self._drive_to_alarm_level(alarm_type, reason, text)
        else:
            await self._already_at_alarm_level(alarm_type, text)

    async def wind2(self) -> None:
        if truthy(self.status["alarmWind2"]):
            current = await self._read_level()
            if current is None:
                return
            level = current[1]
            target = parse_float(self.levels["alarmWind2"])
            if level != target and self._off("alarmFire"):
                self._save_position(level, after_close=self.after_close)
                await self._drive_to_alarm_level("alarmWind2", "#Shutter alarm wind2", "wind 2")
            elif level == target:
                # as in the original: neither wind 1 nor (for the action) a fire alarm is checked here
                self._save_position(level, after_close=self.after_close)
                await self._already_at_alarm_level("alarmWind2", "wind 2")
        elif self._off("alarmWind2"):
            if not self.pending_alarm and self._off("alarmFrost"):
                await self._drive_back(
                    "Wind 2", "wind 2", "Alarm Wind 2 end", "#Shutter alarm wind 2 end", fire_blocks=True
                )
            else:
                await self._drive_to_next_alarm(
                    "Wind 2", "#Shutter alarm wind 2 end", "alarmFrost", "alarmWind1", "alarmRain"
                )

    async def rain(self) -> None:
        if self._on("alarmRain"):
            await self._storm("alarmRain", "rain", "#Shutter alarm Rain")
        elif self._off("alarmRain"):
            if not self.pending_alarm and self._off("alarmFrost"):
                await self._drive_back("rain", "rain", "Alarm rain end", "#Shutter alarm rain end", fire_blocks=False)
            else:
                await self._drive_to_next_alarm(
                    "Rain", "#Shutter alarm rain end", "alarmFrost", "alarmWind1", "alarmWind2"
                )

    async def frost(self) -> None:
        if self._on("alarmFrost"):
            await self._frost_started()
        elif self._off("alarmFrost"):
            if not self.pending_alarm:
                await self._drive_back(
                    "frost", "frost", "Alarm frost ended", "#Shutter alarm frost end", fire_blocks=False
                )
            else:
                await self._drive_to_next_alarm(
                    "frost", "#Shutter alarm frost end", "alarmWind1", "alarmWind2", "alarmRain"
                )

    def _below(self, level: Any, target: float) -> bool:
        """The level is more closed than the target."""
        number = to_number(level)
        return number > target if self.convert_shutter else number < target

    async def _frost_started(self) -> None:
        """Frost: only a closed shutter is opened a little, so it does not freeze to the ground."""
        current = await self._read_level()
        if current is None or not self._off("alarmFire"):
            return
        raw, level = current
        row = self.row
        target = parse_float(self.levels["alarmFrost"])
        closed = self.window_closed or self.current_value == ""
        if level != target:
            if self.after_close:
                self._save_position(level, after_close=True)
                if self._below(row["triggerHeight"], target):
                    row["triggerHeight"] = target
                    row["triggerAction"] = "frost"
            elif loose_eq(raw, row["heightDown"]) and closed:
                self._save_position(level, after_close=False)
                if self._below(level, target):
                    await self._drive_to_alarm_level("alarmFrost", "#Shutter alarm frost", "frost")
        else:
            self._save_position(level, after_close=self.after_close)
            await self._already_at_alarm_level("alarmFrost", "frost")

    async def fire(self) -> None:
        if self._on("alarmFire"):
            current = await self._read_level()
            if current is None:
                return
            self._save_position(current[1], after_close=False)
            if current[1] != parse_float(self.levels["alarmFire"]):
                await self._drive_to_alarm_level("alarmFire", "#Shutter alarm fire", "fire")
            else:
                await self._already_at_alarm_level("alarmFire", "fire")
        elif self._off("alarmFire"):
            if self.row.after_alarm == BUTTON:
                await self._button_after_fire()
                return
            self.adapter.log.info(
                f"Alarm fire endet for ID: {self.name} fire alarm is not driving back! - "
                'please init shutters with button "open all"'
            )

    async def _button_after_fire(self) -> None:
        """A button was pressed during the fire alarm: this is the initialization the shutter waits for."""
        others = [key for key in ("alarmFrost", "alarmWind1", "alarmWind2", "alarmRain") if self._on(key)]
        if others:
            await self._drive_to_next_alarm("Fire", "#Shutter alarm fire end", *others)
        else:
            await self._drive_back("Fire", "fire", "Alarm fire ended", "#Shutter alarm fire end", fire_blocks=False)


_RUNS = {
    "alarmWind1": _ShutterAlarm.wind1,
    "alarmWind2": _ShutterAlarm.wind2,
    "alarmRain": _ShutterAlarm.rain,
    "alarmFrost": _ShutterAlarm.frost,
    "alarmFire": _ShutterAlarm.fire,
}


async def shutter_alarm(
    adapter: Any, alarm_type: str, shutter_settings: list[ShutterSettings] | None
) -> list[ShutterSettings] | None:
    """Drive the shutters of the given alarm type to the alarm level, or back when the alarm has ended.

    alarm_type is 'alarmWind1', 'alarmWind2', 'alarmRain', 'alarmFrost' or 'alarmFire'.
    """
    adapter.log.debug("start shutterAlarm")

    config = adapter.config
    levels = {key: config[f"{key}Level"] for key in _ENABLE_KEYS}
    delay_up = config["driveDelayUpAstro"]
    drive_delay_ms = 20 if loose_eq(delay_up, 0) else to_number(delay_up) * 1000

    if shutter_settings is None:
        return None

    enable_key = _ENABLE_KEYS[alarm_type]
    result = [row for row in shutter_settings if loose_eq(row[enable_key], True) and is_enabled(row)]
    # awnings are in danger, so they do not wait for the pauses between the shutters
    for row in enabled_awnings(result):
        await _awning_alarm(adapter, shutter_settings, row)
    result = [row for row in result if not is_awning(row)]

    wait = start_wait()
    for selected in result:
        for row in shutter_settings:
            if row["shutterName"] != selected["shutterName"]:
                continue
            if is_void(row, wait, PERSON) and not await active_shutter_alarm(adapter, row):
                adapter.log.debug(f"{js_str(row['shutterName'])} was moved by a person after the alarm")
                continue
            if row.catching_up and waits_for_alarm_end(row) and not truthy(await _read_alarm(adapter, alarm_type)):
                # directly after the start: a drive of the schedule that was missed may replace the way back
                continue
            pending_alarm = await check_pending_alarm(adapter, row)
            status = await _alarm_status(adapter, row)
            alarm = _ShutterAlarm(adapter, shutter_settings, row, levels, pending_alarm, status)
            await alarm.read_window()
            await _RUNS[alarm_type](alarm)
            await adapter.delay(drive_delay_ms)
    return shutter_settings


async def _alarm_status(adapter: Any, row: ShutterSettings) -> dict[str, Any]:
    """Values of the alarms. One that is not enabled for the shutter does not concern it, the fire alarm included."""
    return {
        key: await _read_alarm(adapter, key) if loose_eq(row[enabled], True) else False
        for key, enabled in _ENABLE_KEYS.items()
    }


def waits_for_alarm_end(row: ShutterSettings) -> bool:
    """An alarm holds the shutter, or something was decided for the time after it."""
    return not is_awning(row) and (is_held(row) or row.after_alarm is not None)


async def missed_alarm_end(adapter: Any, rows: list[ShutterSettings], row: ShutterSettings) -> bool:
    """The end of an alarm while the integration was not running, the same as in shutter_alarm()."""
    if not waits_for_alarm_end(row):
        return False
    status = await _alarm_status(adapter, row)
    action = row["currentAction"] if row["currentAction"] in ALARM_ACTIONS else row["triggerAction"]
    held_by = next((key for key, name in _ACTIONS.items() if name == action), None)
    if held_by is None:
        # it was not moved yet, then every type ends in the same way. An alarm that is still active has its own end
        if await active_shutter_alarm(adapter, row) is not None or loose_eq(status["alarmFrost"], True):
            return False
        held_by = "alarmFrost"
    elif loose_eq(status[held_by], True) or (held_by == "alarmFire" and row.after_alarm != BUTTON):
        # the alarm goes on, or the shutter stays open after a fire alarm
        return False
    levels = {key: adapter.config[f"{key}Level"] for key in _ENABLE_KEYS}
    alarm = _ShutterAlarm(adapter, rows, row, levels, await check_pending_alarm(adapter, row), status)
    await alarm.read_window()
    await _RUNS[held_by](alarm)
    return True


async def _awning_alarm(adapter: Any, rows: list[ShutterSettings], row: ShutterSettings) -> None:
    """Retract an awning while there is an alarm. Afterwards it stays retracted.

    The position before the alarm may be hours old, so nobody expects the awning to come out again. The sun protection
    extends it if its conditions are met.
    """
    name = js_str(row["shutterName"])
    device = device_name(name)
    if await active_alarm(adapter, row) is not None:
        if row["currentAction"] not in ALARM_ACTIONS:
            row["alarmTriggerLevel"] = row["currentHeight"]
            row["alarmTriggerAction"] = row["currentAction"]
        # also at the position already: a travel to it that only waits for the tilt becomes one of the alarm
        await set_shutter_state(adapter, rows, row, retracted_level(row), device, "Awning alarm", reason=ALARM_END)
    elif row["currentAction"] == "fire":
        adapter.log.info(f"Alarm fire ended for {name} - please initialize the awning with a button")
    elif row["currentAction"] in ALARM_ACTIONS:
        closed = row["alarmTriggerAction"] in ("down", "middle")
        row["currentAction"] = row["triggerAction"] = "down" if closed else "up"
        start_hold(adapter, row)
        adapter.log.info(f"Alarm ended for {name} - the awning stays retracted")
        await set_shutter_info(adapter, rows, row, device, reason=ALARM_END)


async def check_awning_alarms(adapter: Any, rows: list[ShutterSettings] | None) -> None:
    """Retract awnings that are extended during an alarm: after a restart or a command that got lost."""
    for row in enabled_awnings(rows):
        if await active_alarm(adapter, row) is None:
            continue
        if row["currentAction"] not in ALARM_ACTIONS or not await adapter.is_awning_at(row, retracted_level(row)):
            await _awning_alarm(adapter, rows or [], row)


def _uses_alarms(shutter: ShutterSettings) -> bool:
    return any(loose_eq(shutter[key], True) for key in _ENABLE_KEYS.values())


async def check_pending_alarm(adapter: Any, shutter: ShutterSettings) -> bool:
    """Check if an alarm is currently pending for the shutter (frost alarm excluded)."""
    if _uses_alarms(shutter):
        adapter.log.debug(
            "Start pendingAlarm to check whether an alarm is currently pending (except in the event of frost)"
        )

    # all states are read before the decision, as in the original
    status = {key: await _read_alarm(adapter, key) for key in ("alarmWind1", "alarmWind2", "alarmRain", "alarmFire")}
    pending = (
        any(loose_eq(value, True) and loose_eq(shutter[_ENABLE_KEYS[key]], True) for key, value in status.items())
        or shutter["currentAction"] == "fire"
        # frost only changes the closed position of a shutter, but an awning must not be extended
        or (is_awning(shutter) and await active_alarm(adapter, shutter) is not None)
    )

    if _uses_alarms(shutter):
        adapter.log.debug(f"status alarm pending for {js_str(shutter['name'])}: {js_str(pending)}")
    return pending


def alarm_entities(adapter: Any, row: ShutterSettings) -> list[str]:
    """Alarms the shutter takes part in."""
    return [adapter.config[key] for key, enabled in _ENABLE_KEYS.items() if row[enabled] is True and adapter.config[key]]


async def active_shutter_alarm(adapter: Any, row: ShutterSettings) -> str | None:
    """Action of the wind, rain or fire alarm that holds the shutter right now, None without one."""
    for alarm_type in ("alarmFire", "alarmRain", "alarmWind2", "alarmWind1"):
        if loose_eq(row[_ENABLE_KEYS[alarm_type]], True) and loose_eq(await _read_alarm(adapter, alarm_type), True):
            return _ACTIONS[alarm_type]
    return None


async def is_fire_alarm(adapter: Any) -> bool:
    """Check if there is a fire alarm."""
    return loose_eq(await _read_alarm(adapter, "alarmFire"), True)


async def check_frost_alarm(adapter: Any, shutter: ShutterSettings) -> Any:
    """Value of the frost alarm state, False when it has no value."""
    if _uses_alarms(shutter):
        adapter.log.debug("start checking frost alarm")
    frost_alarm = await _read_alarm(adapter, "alarmFrost")
    if _uses_alarms(shutter):
        adapter.log.debug(f"status frost alarm for {js_str(shutter['name'])}: {js_str(frost_alarm)}")
    return frost_alarm


def is_alarm_state_changed(state: State | None) -> bool:
    """Check whether an alarm state has really changed its value.

    A state that is only refreshed with the same value gets a new timestamp (ts) but keeps the time of its
    last change (lc). Such a refresh must not be handled as a new alarm or as the end of an alarm - otherwise
    every refresh of "false" drives the shutters back to the saved position.
    """
    if state is None:
        return False
    return state.lc is None or state.ts == state.lc


def has_alarm_trigger_level(shutter: ShutterSettings) -> bool:
    """Check whether a usable position (a number) was saved before the alarm started."""
    return is_finite(parse_float(shutter["alarmTriggerLevel"]))
