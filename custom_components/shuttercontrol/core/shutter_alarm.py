"""Wind, rain, frost and fire alarm (port of src/lib/shutterAlarm.ts)."""

from __future__ import annotations

from typing import Any

from .awning import ALARM_ACTIONS, LEVEL_TOLERANCE, active_alarm, enabled_awnings, is_awning, retracted_level
from .js import device_name, is_enabled, is_finite, js_str, loose_eq, parse_float, round_level, to_number, truthy
from .set_shutter import set_shutter_info, set_shutter_state
from .types import ShutterSettings, State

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
        return state.val, round_level(parse_float(state.val), self.adapter.config["shutterStateRound"])

    # ---- steps ------------------------------------------------------------------------------------
    def _save_position(self, *, after_close: bool) -> None:
        """Remember the position to drive back to when the alarm has ended."""
        source = "trigger" if after_close else "current"
        self.row["alarmTriggerLevel"] = self.row[f"{source}Height"]
        self.row["alarmTriggerAction"] = self.row[f"{source}Action"]

    def _set_target(self, level: Any, action: Any) -> None:
        row = self.row
        row["currentHeight"] = row["triggerHeight"] = level
        row["currentAction"] = row["triggerAction"] = action

    async def _drive(self, reason: str) -> None:
        await set_shutter_state(
            self.adapter, self.rows, self.row, parse_float(self.row["currentHeight"]), self.name_device, reason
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
        await set_shutter_info(self.adapter, self.rows, self.row, self.name_device)
        self.adapter.log.debug(
            f"shutter alarm {text} {self.name} already at: {js_str(self.row['currentHeight'])}% - "
            f"setting current action: {js_str(self.row['currentAction'])}"
        )

    async def _drive_back(self, title: str, text: str, reason: str, reason_trigger: str, *, fire_blocks: bool) -> None:
        """No other alarm is active: back to the position saved before the alarm."""
        row = self.row
        debug = self.adapter.log.debug
        if not has_alarm_trigger_level(row):
            # no position was saved before the alarm (e.g. shutter added while the alarm was active)
            debug(f"Alarm {title} ended for {self.name}: no saved position - shutter stays where it is")
        elif self.window_closed or row["triggerID"] == "":
            current = await self._read_level()
            if current is None:
                return
            level = current[1]
            saved = parse_float(row["alarmTriggerLevel"])
            ended = f"shutter alarm {text} endet and no other alarm is pending {self.name}"
            if level != saved and (not fire_blocks or self._off("alarmFire")):
                self._set_target(saved, row["alarmTriggerAction"])
                await self._drive(reason)
                debug(f"{ended} old height: {js_str(row['oldHeight'])}% new height: {js_str(row['currentHeight'])}%")
            elif level == saved:
                self._set_target(saved, row["alarmTriggerAction"])
                await set_shutter_info(self.adapter, self.rows, row, self.name_device)
                debug(
                    f"{ended} already at: {js_str(row['currentHeight'])}% - "
                    f"setting current action: {js_str(row['currentAction'])}"
                )
        elif self.after_close and await self._read_level() is not None:
            row["triggerHeight"] = parse_float(row["alarmTriggerLevel"])
            row["triggerAction"] = row["alarmTriggerAction"]
            row["currentHeight"] = row["triggerDrive"]
            row["currentAction"] = "triggered"
            await self._drive(reason_trigger)
            debug(f"save new trigger action: {js_str(row['triggerAction'])}")
            debug(f"save new trigger height: {js_str(row['triggerHeight'])}%")

    async def _drive_to_next_alarm(self, title: str, reason: str, *others: str) -> None:
        """Another alarm is still active. `others`: ascending priority, the last active one wins."""
        row = self.row
        self.adapter.log.info(f"Alarm {title} endet for ID: {self.name} driving to next highest alarm priority")
        if not self._off("alarmFire"):
            return
        for alarm_type in others:
            if not self._on(alarm_type):
                continue
            if alarm_type == "alarmFrost" and row["alarmTriggerAction"] not in ("down", "Xmas"):
                # frost only concerns closed shutters
                row["currentAction"] = row["alarmTriggerAction"]
                row["currentHeight"] = row["alarmTriggerLevel"]
            else:
                row["currentAction"] = _ACTIONS[alarm_type]
                row["currentHeight"] = self.levels[alarm_type]
        self._set_target(row["currentHeight"], row["currentAction"])
        await self._drive(reason)
        self.adapter.log.debug(
            f"shutter alarm {js_str(row['currentAction'])} {self.name} old height: {js_str(row['oldHeight'])}% "
            f"new height: {js_str(row['currentHeight'])}%"
        )

    # ---- alarm types ------------------------------------------------------------------------------
    async def wind1(self) -> None:
        if truthy(self.status["alarmWind1"]):
            await self._storm("alarmWind1", "wind 1", "Alarm #100", ("alarmWind2", "alarmRain", "alarmFrost"))
        elif not self.pending_alarm and self._off("alarmFrost"):
            await self._drive_back(
                "Wind 1", "wind 1", "Alarm Wind 1 ended", "#Shutter alarm wind1 end", fire_blocks=False
            )
        else:
            await self._drive_to_next_alarm(
                "Wind 1", "#Shutter alarm wind1 end", "alarmFrost", "alarmWind2", "alarmRain"
            )

    async def _storm(self, alarm_type: str, text: str, reason: str, others: tuple[str, ...]) -> None:
        """Wind 1 or rain alarm: always to the alarm level, unless there is a fire alarm."""
        current = await self._read_level()
        if current is None or not self._off("alarmFire"):
            return
        level = current[1]
        target = parse_float(self.levels[alarm_type])
        if self._off(*others):
            self._save_position(after_close=self.after_close)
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
                if self._off("alarmWind1", "alarmRain", "alarmFrost"):
                    self._save_position(after_close=self.after_close)
                await self._drive_to_alarm_level("alarmWind2", "#Shutter alarm wind2", "wind 2")
            elif level == target:
                # as in the original: neither wind 1 nor (for the action) a fire alarm is checked here
                if self._off("alarmRain", "alarmFrost", "alarmFire"):
                    self._save_position(after_close=self.after_close)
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
            await self._storm("alarmRain", "rain", "#Shutter alarm Rain", ("alarmWind1", "alarmWind2", "alarmFrost"))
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
        no_other_alarm = self._off("alarmWind1", "alarmWind2", "alarmRain")
        closed = self.window_closed or self.current_value == ""
        if level != target:
            if self.after_close:
                if no_other_alarm:
                    self._save_position(after_close=True)
                if self._below(row["triggerHeight"], target):
                    row["triggerHeight"] = target
                    row["triggerAction"] = "frost"
            elif loose_eq(raw, row["heightDown"]) and closed:
                if no_other_alarm:
                    self._save_position(after_close=False)
                if self._below(level, target):
                    await self._drive_to_alarm_level("alarmFrost", "#Shutter alarm frost", "frost")
        else:
            if (self.after_close or closed) and no_other_alarm:
                self._save_position(after_close=self.after_close)
            await self._already_at_alarm_level("alarmFrost", "frost")

    async def fire(self) -> None:
        if self._on("alarmFire"):
            current = await self._read_level()
            if current is None:
                return
            if self._off("alarmWind1", "alarmWind2", "alarmRain", "alarmFrost"):
                self._save_position(after_close=False)
            if current[1] != parse_float(self.levels["alarmFire"]):
                await self._drive_to_alarm_level("alarmFire", "#Shutter alarm fire", "fire")
            else:
                await self._already_at_alarm_level("alarmFire", "fire")
        elif self._off("alarmFire"):
            self.adapter.log.info(
                f"Alarm fire endet for ID: {self.name} fire alarm is not driving back! - "
                'please init shutters with button "open all"'
            )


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

    for selected in result:
        for row in shutter_settings:
            if row["shutterName"] != selected["shutterName"]:
                continue
            pending_alarm = await check_pending_alarm(adapter, row)
            status = {key: await _read_alarm(adapter, key) for key in _ENABLE_KEYS}
            # an alarm that is not enabled for the shutter does not move it. The fire alarm stays: it only blocks drives
            for key, enabled in _ENABLE_KEYS.items():
                if key != "alarmFire" and not loose_eq(row[enabled], True):
                    status[key] = False
            alarm = _ShutterAlarm(adapter, shutter_settings, row, levels, pending_alarm, status)
            await alarm.read_window()
            await _RUNS[alarm_type](alarm)
            await adapter.delay(drive_delay_ms)
    return shutter_settings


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
        await set_shutter_state(adapter, rows, row, retracted_level(row), device, "Awning alarm")
    elif row["currentAction"] == "fire":
        adapter.log.info(f"Alarm fire ended for {name} - please initialize the awning with a button")
    elif row["currentAction"] in ALARM_ACTIONS:
        closed = row["alarmTriggerAction"] in ("down", "middle")
        row["currentAction"] = row["triggerAction"] = "down" if closed else "up"
        adapter.log.info(f"Alarm ended for {name} - the awning stays retracted")
        await set_shutter_info(adapter, rows, row, device)


async def check_awning_alarms(adapter: Any, rows: list[ShutterSettings] | None) -> None:
    """Retract awnings that are extended during an alarm: after a restart or a travel that was not possible."""
    for row in enabled_awnings(rows):
        if await active_alarm(adapter, row) is None:
            continue
        state = await adapter.get_foreign_state(row["name"])
        level = None if state is None else parse_float(state.val)
        if (
            row["currentAction"] not in ALARM_ACTIONS
            or not is_finite(level)
            or abs(level - retracted_level(row)) > LEVEL_TOLERANCE
        ):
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
