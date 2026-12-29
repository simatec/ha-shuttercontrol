"""Port of src/lib/triggerChange.ts: reaction to a change of a window trigger state."""

from __future__ import annotations

from typing import Any

from .after_alarm import BUTTON as BUTTON_DRIVE, RETURN
from .awning import extends_upwards, is_awning
from .blind import OPEN_ACTIONS, is_blind, slats, turns, ventilates
from .due import note_due, note_missed
from .js import device_name, is_enabled, js_str, loose_eq, parse_float, parse_int, to_number, truthy
from .level import shutter_level
from .permission import (
    LOCKED,
    MAKE_UP,
    OFF,
    PAUSE,
    WINDOW,
    is_closed_position,
    is_closing_locked,
    is_paused,
    more_open,
    why_blocked,
)
from .reasons import WINDOW_CLOSED, WINDOW_OPEN
from .schedule import for_each
from .set_shutter import set_shutter_info, set_shutter_state
from .shutter_alarm import check_pending_alarm
from .shutter_state import shutter_state
from .types import ShutterSettings
from .waits import ALARM, BUTTON, KINDS, PAUSE as PAUSED, PERSON, is_void, start_wait
from .window import read_window


async def trigger_change(res_trigger_change: str, adapter: Any, shutter_settings: list[Any]) -> list[Any] | None:
    """React to a change of the window trigger `res_trigger_change`."""
    if shutter_settings is None:
        return None

    async def handle(row: ShutterSettings) -> None:
        await _TriggerChange(adapter, shutter_settings, row).run()
        await adapter.delay(1000)

    selected = [row for row in shutter_settings if row["triggerID"] == res_trigger_change and is_enabled(row)]
    await for_each(shutter_settings, selected, handle)
    return shutter_settings


# triggerHeight is only written some seconds after a drive of a person
_HEIGHT_FOLLOWS = 10000


async def return_from_window(adapter: Any, rows: list[ShutterSettings], row: ShutterSettings) -> None:
    """The way back after closing the window is missing: it was closed in a pause or while the integration was down."""
    row.return_after_pause = False
    window = await read_window(adapter, row)
    if is_enabled(row) and window.configured and window.closed:
        await _TriggerChange(adapter, rows, row).run()


class _TriggerChange:
    """One shutter after a change of its window contact."""

    def __init__(self, adapter: Any, rows: list[ShutterSettings], row: ShutterSettings) -> None:
        self.adapter = adapter
        self.rows = rows
        self.row = row
        self.name = js_str(row["shutterName"])
        self.name_device = device_name(self.name)

    async def run(self) -> None:
        row = self.row
        if await check_pending_alarm(self.adapter, row):
            # the end of the alarm looks at the window
            self.adapter.log.debug(f"{self.name}: window changed during an alarm - nothing to do")
            return
        change = row["triggerChange"]
        after_close = loose_eq(row["driveAfterClose"], True)
        window = await read_window(self.adapter, row)
        if not window.closed and (change in ("onlyUp", "upDown") or (change == "off" and after_close)):
            await self._opened(change)
            window = await read_window(self.adapter, row)
        if change in ("onlyDown", "upDown"):
            if window.closed:
                await self._closed()
        elif (after_close or row.stored_drive == RETURN) and (window.released if change == "off" else window.closed and row.stored_drive is not None):
            await self._closed_afterwards()

    async def _level(self) -> int | float | None:
        """Rounded level of the shutter."""
        state = await self.adapter.get_foreign_state(self.row["name"])
        if state is None or state.val is None:
            return None
        return shutter_level(self.adapter, self.row, state.val)

    async def _wait(self, key: str) -> None:
        await self.adapter.delay(to_number(self.row[key]) * 1000 if truthy(self.row[key]) else 10)

    # ---- opened or tilted -------------------------------------------------------------------------
    def _remember(self, level: Any, action: Any) -> None:
        """Position to return to when the window is closed. A drive that already waits for this stays."""
        row = self.row
        if row["currentAction"] != "triggered" and row.stored_drive is None:
            row["triggerHeight"] = level
            row["triggerAction"] = action
        self.adapter.log.debug(
            f"save trigger height: {js_str(row['triggerHeight'])}% and action: {js_str(row['triggerAction'])} "
            f"for device {self.name}"
        )

    def _rises(self, level: float, target: float) -> bool:
        """The window needs the shutter more open than it is."""
        row = self.row
        converted = not (parse_int(row["heightDown"]) < parse_int(row["heightUp"]))
        if is_awning(row):
            converted = extends_upwards(row)
        return (
            (parse_float(row["triggerDriveTildet"]) == target and level != target and row["currentAction"] == "triggered")
            or (level < target and not converted)
            or (level > target and converted)
        )

    def _only_slats(self, level: Any, target: float) -> bool:
        """A blind is where the window needs it, but it ventilates with other slats."""
        row = self.row
        return level == target and not row.manual_pending and ventilates(row, level, row["currentAction"])

    async def _opened(self, change: Any) -> None:
        adapter, row = self.adapter, self.row
        if await why_blocked(adapter, row, WINDOW, opening=True) is not None:
            return
        window = await read_window(adapter, row)
        if window.closed:
            return
        target = parse_float(row["triggerDriveTildet" if window.released else "triggerDrive"])
        level = await self._level()
        if level is None:
            return
        if change == "off" or not (self._only_slats(level, target) or level != target and self._rises(level, target)):
            self._remember(level, row["currentAction"])
            await shutter_state(row["name"], adapter, self.rows, False)
            return

        wait = start_wait()
        await self._wait("trigDelyUp")
        # a newer decision with a higher priority. The window has a higher one than the schedule and the sun
        # protection: their drive in the meantime only changes the position to return to
        if is_void(row, wait, ALARM, PERSON, BUTTON, PAUSED):
            adapter.log.debug(f"{self.name}: alarm, pause or a newer drive - no drive because of the window")
            return
        if await check_pending_alarm(adapter, row) or await is_paused(adapter, row):
            return
        # opened further or tilted while the delay was running
        window = await read_window(adapter, row)
        target = parse_float(row["triggerDriveTildet" if window.released else "triggerDrive"])
        if is_void(row, wait):
            level = parse_float(row["currentHeight"])
            if not (self._only_slats(level, target) or level != target and self._rises(level, target)):
                self._remember(level, row["currentAction"])
                return
        self._remember(level, row["currentAction"])
        adapter.log.info(f"#1 Set ID: {self.name} value: {js_str(target)}%")

        if window.closed:
            return
        row["currentHeight"] = target
        row["currentAction"] = "triggered"
        try:
            await set_shutter_state(
                adapter, self.rows, row, target, self.name_device, "triggered #1", reason=WINDOW_OPEN
            )
        except Exception as err:  # noqa: BLE001 - .catch() of the original
            adapter.log.warning(f"#triggerChange 1: {err}")

    # ---- closed -----------------------------------------------------------------------------------
    async def _may_return(self, level: Any) -> bool:
        """Check whether the shutter may leave the position it has because of the window."""
        adapter, row = self.adapter, self.row
        if row.stored_drive == BUTTON_DRIVE:
            return True
        if row.stored_drive == RETURN and not (
            is_closed_position(row, row["triggerHeight"], row["triggerAction"]) and await is_closing_locked(adapter, row)
        ):
            return True
        trigger_height = parse_float(row["triggerHeight"])
        opening = level is not None and more_open(row, trigger_height, level)
        moves = level is not None and level != trigger_height
        if level == trigger_height and self._turns_back():
            moves = True
            opening = row.stored_drive == "schedule" and row["triggerAction"] in OPEN_ACTIONS
        # as in the original the way back needs autoDown, but an opening that was blocked needs autoUp
        by_direction = opening and row.stored_drive == "schedule"
        if not by_direction and row["ignoreTriggerAutoState"] is not True:
            switch = await adapter.get_state(f"shutters.autoDown.{self.name_device}")
            if switch is None or switch.val is not True:
                return False
        if not moves:
            return True
        moved = max(row.person_moves or 0, row.panel_drive or 0)
        if row["triggerAction"] == "Manu_Mode" and adapter.now_ms() - moved < _HEIGHT_FOLLOWS:
            # moved by a person a moment ago
            return False
        blocked = await why_blocked(adapter, row, MAKE_UP, opening=opening)
        if blocked == OFF and not by_direction:
            blocked = None
        if blocked is not None:
            adapter.log.debug(f"{self.name}: no drive after closing the window ({blocked})")
            if blocked == LOCKED:
                # it closes after the end of the lock, whoever wanted it
                note_due(adapter, row, "down", trigger_height, blocked)
            else:
                note_missed(row, blocked, opening=opening)
            row.return_after_pause = blocked == PAUSE and row["dueMissed"] != PAUSE
        return blocked is None

    def _turns_back(self) -> bool:
        """A blind is at the position of the way back already, but its slats have to be turned."""
        row = self.row
        if row.stored_drive is None and not turns(row, row["triggerAction"]):
            return False
        return is_blind(row) and slats(row, row["triggerAction"], row["triggerHeight"]) is not None

    async def _closed(self) -> None:
        """onlyDown, upDown: return to the position before the window was opened."""
        row = self.row
        level = await self._level()
        if not await self._may_return(level):
            return
        if level is None or row["triggerHeight"] is None:
            return
        if loose_eq(level, row["triggerHeight"]):
            await self._already_there()
        elif row.stored_drive is not None or (
            row["triggerAction"] is not None and level == parse_float(row["currentHeight"])
        ):
            await self._return("Window is still closed -> drive to last height:")

    async def _closed_afterwards(self) -> None:
        """driveAfterClose: make up for the drive that was blocked by the open window."""
        row = self.row
        level = await self._level()
        if not await self._may_return(level):
            return
        if level is None or row["triggerHeight"] is None:
            return
        if loose_eq(level, row["triggerHeight"]):
            await self._already_there()
        elif row.stored_drive is not None or not loose_eq(level, row["heightDown"]):
            await self._return("Window was closed -> change to last requested height:")

    async def _already_there(self) -> None:
        row = self.row
        # slats that the window has not changed stay as they are, also when a person has turned them
        tilt = self._turns_back()
        row["currentHeight"] = row["triggerHeight"]
        row["currentAction"] = row["triggerAction"]
        await set_shutter_info(self.adapter, self.rows, row, self.name_device, reason=WINDOW_CLOSED, tilt=tilt)
        self.adapter.log.debug(
            f"shutter trigger released {self.name} already in place: {js_str(row['triggerHeight'])}%, "
            f"action: {js_str(row['triggerAction'])}"
        )

    async def _return(self, text: str) -> None:
        adapter, row = self.adapter, self.row
        wait = start_wait()
        await self._wait("trigDelyDown")
        # a pause only blocks the drive, _may_return() notes that it was missed
        if is_void(row, wait, *(KINDS - {PAUSED})) or await check_pending_alarm(adapter, row):
            adapter.log.debug(f"{self.name}: alarm, pause or a newer drive - no drive because of the window")
            return
        if not await self._may_return(await self._level()):
            return
        if not (await read_window(adapter, row)).closed:
            return
        row["currentHeight"] = row["triggerHeight"]
        row["currentAction"] = row["triggerAction"]
        try:
            await set_shutter_state(
                adapter, self.rows, row, parse_float(row["triggerHeight"]), self.name_device, text,
                reason=WINDOW_CLOSED,
            )
        except Exception as err:  # noqa: BLE001 - .catch() of the original
            adapter.log.warning(f"#triggerChange 2: {err}")
