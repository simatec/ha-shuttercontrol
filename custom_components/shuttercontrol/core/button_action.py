"""Port of src/lib/buttonAction.ts: open / close / sun protect / auto buttons."""

from __future__ import annotations

from typing import Any

from .after_alarm import BUTTON as BY, decide
from .areas import own_area_button
from .awning import is_awning, is_closed_for_the_day
from .blind import SUN_ACTIONS, action_at, is_blind
from .due import person_moved
from .js import device_name, is_enabled, js_str, loose_eq, parse_float
from .level import shutter_level
from .permission import more_open
from .reasons import BUTTON as BY_BUTTON
from .schedule import drive_delay
from .set_shutter import set_shutter_info, set_shutter_state
from .shutter_alarm import active_shutter_alarm, check_frost_alarm, is_fire_alarm
from .sun_protect import protection_applies
from .types import ShutterSettings
from .waits import BUTTON, PERSON, is_void, mark, start_wait
from .window import read_window, store_drive

# button -> action and area ("" = all shutters)
_BUTTONS = {
    f"{action}{suffix}": (action, area)
    for action in ("open", "close", "sunProtect")
    for suffix, area in (
        ("" if action == "sunProtect" else "All", ""),
        ("Living", "living"),
        ("Sleep", "sleep"),
        ("Children", "children"),
    )
} | {"autoAll": ("auto", "")}


def _selected(rows: list[ShutterSettings], action: str, area: str) -> list[ShutterSettings]:
    """Shutters of the button."""
    if area:
        key = "typeUp" if action == "open" else "typeDown"
        return [row for row in rows if row[key] in (area, f"{area}-auto")]
    key = "typeDown" if action in ("close", "sunProtect") else "typeUp"
    return [row for row in rows if row[key] != "manual-only"]


async def button_action(adapter: Any, button_state: str, shutter_settings: list[Any]) -> list[Any] | None:
    """Execute a button action for the shutters of the selected area."""
    adapter.log.debug("start buttonAction")
    if shutter_settings is None:
        return None

    action, area = own_area_button(adapter.config, button_state) or _BUTTONS[button_state]
    result = [row for row in _selected(shutter_settings, action, area) if is_enabled(row)]
    if action != "auto":
        # drives that still wait for their turn, also the ones of an older button, are void from now on
        for row in result:
            mark(row, BUTTON)
    wait = start_wait()

    # escape routes stay open: no button closes a shutter during a fire alarm. A shutter that takes part in the alarm
    # gets the position afterwards
    fire = action in ("close", "sunProtect") and await is_fire_alarm(adapter)
    if fire:
        adapter.log.warning(f"Button {button_state} is ignored: there is a fire alarm")
        result = [row for row in result if not is_awning(row) and loose_eq(row["enableAlarmFire"], True)]

    delay = drive_delay(adapter, "driveDelayUpLiving")
    for selected in result:
        for row in shutter_settings:
            if row["shutterName"] == selected["shutterName"]:
                if is_void(row, wait, PERSON, BUTTON):
                    adapter.log.debug(f"{js_str(row['shutterName'])}: there was a newer command")
                    continue
                await _Button(adapter, shutter_settings, row, button_state).run(action)
        if not fire:
            await adapter.delay(delay)
    adapter.log.debug("Shuttercontrol save all shutter states")
    return shutter_settings


class _Button:
    """One shutter after a button was pressed."""

    def __init__(self, adapter: Any, rows: list[ShutterSettings], row: ShutterSettings, button: str) -> None:
        self.adapter = adapter
        self.rows = rows
        self.row = row
        self.button = button
        self.name = js_str(row["shutterName"])
        self.name_device = device_name(self.name)

    async def run(self, action: str) -> None:
        row = self.row
        alarm = None if is_awning(row) else await active_shutter_alarm(self.adapter, row)
        if action == "auto":
            await self._auto(alarm)
            return
        if action == "open":
            level, name = row["heightUp"], "up"
        elif action == "close":
            level, name = parse_float(row["heightDown"]), "down"
        else:
            level, name = row["heightDownSun"], "manu_sunProtect"
        # position to return to after an alarm
        after_alarm = (level, name)
        if action == "close" and await self._frost():
            level, name = parse_float(self.adapter.config["alarmFrostLevel"]), "frost"

        current = await self._level()
        # an escape route may always be opened, also when the shutter missed the alarm
        if alarm is not None and not (alarm == "fire" and action == "open"):
            decide(row, *after_alarm, BY)
            person_moved(row)
            self.adapter.log.info(
                f"Button {self.button}: {self.name} is not moved during the alarm {alarm}, it drives to "
                f"{js_str(after_alarm[0])}% afterwards"
            )
            return
        if current is None:
            if action == "close":
                self._remember(*after_alarm)
            return
        if action != "open" and await self._locked_out(current, level, name):
            if row.stored_drive is not None:
                # frost only changes the position behind the window
                self._remember(*after_alarm)
            return
        self._remember(*after_alarm)
        await self._drive(current, level, name)

    def _remember(self, level: Any, action: str) -> None:
        self.row["alarmTriggerLevel"] = level
        self.row["alarmTriggerAction"] = action

    async def _frost(self) -> bool:
        """Frost only changes the closed position."""
        status = await check_frost_alarm(self.adapter, self.row)
        return loose_eq(status, True) and loose_eq(self.row["enableAlarmFrost"], True)

    async def _level(self) -> int | float | None:
        state = await self.adapter.get_foreign_state(self.row["name"])
        if state is None or state.val is None:
            return None
        return shutter_level(self.adapter, self.row, state.val)

    async def _locked_out(self, current: Any, level: Any, action: str) -> bool:
        """Lock-out protection: a window or door is open and autoDrive does not allow to close the shutter."""
        row = self.row
        target = parse_float(level)
        if is_awning(row) or not more_open(row, parse_float(current), target):
            return False
        window = await read_window(self.adapter, row)
        if not window.known or window.allows(opening=False):
            return False
        person_moved(row)
        if loose_eq(row["driveAfterClose"], True):
            store_drive(row, target, action, BY)
            self.adapter.log.info(
                f"Button {self.button}: Will close ID: {self.name} value: {js_str(level)}% after the window has been "
                "closed"
            )
        else:
            self.adapter.log.info(f"Button {self.button} not closing {self.name}: window / door is open")
        return True

    async def _drive(self, current: Any, level: Any, action: str) -> None:
        row = self.row
        row["currentHeight"] = row["triggerHeight"] = level
        row["currentAction"] = row["triggerAction"] = action
        if loose_eq(current, level):
            await set_shutter_info(self.adapter, self.rows, row, self.name_device, reason=BY_BUTTON)
        else:
            await set_shutter_state(
                self.adapter, self.rows, row, parse_float(level), self.name_device, f"Button {self.button}",
                reason=BY_BUTTON,
            )
        person_moved(row)
        self.adapter.log.debug(
            f"Button {self.button} {self.name} old height: {js_str(row['oldHeight'])}% new height: {js_str(level)}%"
        )

    async def _auto(self, alarm: str | None) -> None:
        """The automatic takes over: the action that belongs to the position, an unknown position is left upwards."""
        row = self.row
        current = await self._level()
        if current is None:
            return
        self.adapter.log.info(f"Set ID: {self.name} to Auto-Mode")
        if alarm is not None:
            # the shutter stays at the alarm position, only the position afterwards belongs to the automatic
            if row["alarmTriggerAction"] == "Manu_Mode":
                row["alarmTriggerAction"] = self._action_of(row["alarmTriggerLevel"]) or "none"
            return
        action = self._action_of(current, here=True)
        if (
            is_blind(row)
            and action == "sunProtect"
            and row["currentAction"] not in SUN_ACTIONS
            and loose_eq(current, row["heightDown"])
            and not await protection_applies(self.adapter, self.rows, row)
        ):
            # a closed blind with half open slats: without sun it would not be opened by the schedule
            action = "down"
        level = row[{"sunProtect": "heightDownSun", "down": "heightDown"}.get(action or "up", "heightUp")]
        self._remember(level, action or "up")
        marks = row.marks
        await self._drive(current, level, action or "up")
        # it only takes over the position: an older button that has not reached the shutter yet still counts
        row.marks = {**row.marks, BUTTON: marks.get(BUTTON, 0)}

    def _action_of(self, level: Any, *, here: bool = False) -> str | None:
        """Action that belongs to a position. `here`: it is the current one."""
        row = self.row
        if is_blind(row):
            return action_at(row, level, self.adapter.blind_tilt(row) if here else None, keep=here)
        if loose_eq(level, row["heightDownSun"]):
            return "sunProtect"
        if loose_eq(level, row["heightUp"]) and not is_closed_for_the_day(row):
            return "up"
        return "down" if loose_eq(level, row["heightDown"]) else None
