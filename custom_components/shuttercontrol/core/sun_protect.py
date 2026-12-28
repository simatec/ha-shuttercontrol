"""Sun protection by temperature, light and direction (port of src/lib/sunProtect.ts).

Note on `sunProtectEndtimerid`: the shutter row keeps either '' (no end delay running), '0' (end delay
has expired) or the handle of the running end delay timer in this field. The values '' and '0' are never
passed to clear_timeout.

Every sun protection type has its own check function. They look alike, but differ on purpose in details:
the order in which sensors are read, which end conditions exist, whether the end delay is reset and
whether the auto state is written. The steps that are common to all types are methods of `_ShutterCheck`,
their parameters name the differences.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from .awning import extends_upwards, is_awning, is_held
from .js import (
    device_name,
    is_enabled,
    is_finite,
    js_str,
    loose_eq,
    norm,
    parse_float,
    parse_int,
    round_level,
    to_number,
    truthy,
)
from .set_shutter import get_drive_count, set_shutter_state
from .shutter_alarm import check_pending_alarm
from .types import ShutterSettings


def _hysteresis(percent: Any, value: Any) -> int | float:
    """parseFloat((((100 - percent) / 100) * value).toFixed(2)): switch-off value of a sensor limit."""
    number = ((100 - to_number(percent)) / 100) * to_number(value)
    if not is_finite(number):
        return number
    # toFixed rounds the exact binary value, halves away from zero
    return norm(float(Decimal(number).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)))


class _SensorCache:
    """Temperature and light sensors are shared by many shutters, so each one is read only once per run.

    After a drive the run waits, and the sensors may have changed in the meantime - the cache is
    cleared after every wait.
    """

    def __init__(self, adapter: Any) -> None:
        self._adapter = adapter
        self._values: dict[str, Any] = {}

    def clear(self) -> None:
        self._values.clear()

    async def read(self, state_id: str | None) -> int | float:
        """Value of the sensor, 0 when there is no sensor or no value."""
        if not state_id:
            return 0
        if state_id not in self._values:
            state = await self._adapter.get_foreign_state(state_id)
            self._values[state_id] = state.val if state else None
        value = self._values[state_id]
        return parse_float(value) if truthy(value) else 0


class _ShutterCheck:
    """One shutter in one run of the sun protection."""

    def __init__(self, adapter: Any, rows: list[ShutterSettings], row: ShutterSettings, v_round: Any) -> None:
        self.adapter = adapter
        self.rows = rows
        self.row = row
        self.v_round = v_round
        self.name = js_str(row["shutterName"])
        self.name_device = device_name(self.name)
        self.height_down_sun = row["heightDownSun"]
        self.pending_alarm = False
        # a shutter with inverted levels (0 = open, 100 = closed)
        self.convert_shutter = parse_float(row["heightDown"]) > parse_float(row["heightUp"])
        if is_awning(row):
            self.convert_shutter = extends_upwards(row)
        self.window_closed = False
        # only set by the types that use the direction
        self.range_minus: int | float = 0
        self.range_plus: int | float = 0

    # ---- window -----------------------------------------------------------------------------------
    async def read_window(self) -> None:
        """Read the window sensor. "Closed" means the state in which the shutter may be driven."""
        row = self.row
        state = await self.adapter.get_foreign_state(row["triggerID"]) if row["triggerID"] != "" else None
        must_value = js_str(row["triggerState"])
        must_value_tilted = must_value if row["triggerStateTilted"] == "none" else js_str(row["triggerStateTilted"])
        current_value = js_str(state.val) if state and state.val is not None else ""
        self.window_closed = current_value in (must_value, must_value_tilted)

    def may_drive(self, *blocked: str) -> bool:
        """True with a closed window, without a window sensor or when autoDrive is none of `blocked`."""
        return self.window_closed or self.row["autoDrive"] not in blocked or self.row["triggerID"] == ""

    @property
    def after_close(self) -> bool:
        """The window is open and the drive is made up for after closing it."""
        return not self.window_closed and loose_eq(self.row["driveAfterClose"], True)

    # ---- conditions -------------------------------------------------------------------------------
    @property
    def has_light_sensor(self) -> bool:
        return self.row["lightSensor"] != ""

    def bright(self, sun_light: float) -> bool:
        """Bright enough for the sun protection (always without a light sensor)."""
        return not self.has_light_sensor or to_number(self.row["valueLight"]) < sun_light

    def outside_warm_and_bright(self, outside_temp: float, sun_light: float) -> bool:
        return to_number(self.row["tempOutside"]) < outside_temp and self.bright(sun_light)

    def inside_warm(self, inside_temp: float) -> bool:
        return inside_temp > to_number(self.row["tempInside"])

    def set_direction_range(self) -> None:
        direction = parse_int(self.row["direction"])
        direction_range = parse_int(self.row["directionRange"])
        self.range_minus = direction - direction_range
        self.range_plus = direction + direction_range

    def in_direction(self, azimuth: float) -> bool:
        return self.range_minus < azimuth and self.range_plus > azimuth

    def not_protected(self, key: str, heat_active: bool = False) -> bool:
        """The sun protection is not active yet and the shutter was not moved manually."""
        action = self.row[key]
        return (action != "sunProtect" or heat_active) and action not in ("OpenInSunProtect", "Manu_Mode")

    def dark_after_delay(self, hysteresis_light: float, sun_light: float) -> bool:
        """It is too dark and the end delay has expired."""
        return self.has_light_sensor and hysteresis_light > sun_light and self.row["sunProtectEndtimerid"] == "0"

    # ---- steps ------------------------------------------------------------------------------------
    def _is_hot(self, outside_temp: float) -> bool:
        row = self.row
        if is_awning(row):  # a closed shutter keeps the heat out, a retracted awning does not
            return False
        return loose_eq(row["heatProtection"], True) and to_number(row["tempHeatProtection"]) < outside_temp

    def heat_protection(self, outside_temp: float) -> bool:
        """The shutter may move on from the sun protection height to heightDown.

        currentAction is kept: if the shutter is not driven in this run (e.g. cloudy), the sun protection
        must still be able to end later (#794).
        """
        row = self.row
        if self._is_hot(outside_temp) and not loose_eq(row["currentHeight"], row["heightDown"]):
            self.height_down_sun = row["heightDown"]
            self.adapter.log.debug(f"Heat Protection for {self.name} is active")
            return True
        self.height_down_sun = row["heightDownSun"]
        return False

    def reset_end_delay_when_bright(self, sun_light: float) -> None:
        """Bright again: stop a running end delay and also reset an expired one ('0').

        Otherwise the next time it gets darker the sun protection ends without any delay.
        """
        row = self.row
        timer = row["sunProtectEndtimerid"]
        if not loose_eq(timer, "") and self.has_light_sensor and to_number(row["valueLight"]) < sun_light:
            if not loose_eq(timer, "0"):
                self.adapter.log.debug(f"Stopping sunprotect delay for {self.name}")
                self.adapter.clear_timeout(timer)
            else:
                self.adapter.log.debug(f"Reset expired sunprotect delay for {self.name}")
            row["sunProtectEndtimerid"] = ""

    def start_end_delay(self, number: int, hysteresis_light: float, sun_light: float) -> None:
        """It got dark: the sun protection ends after the end delay, unless it gets bright before."""
        row = self.row
        if not (
            row["sunProtectEndtimerid"] == ""
            and self.has_light_sensor
            and hysteresis_light > sun_light
            and (
                row["currentAction"] == "sunProtect"
                or (row["currentAction"] == "triggered" and row["lastAutoAction"] == "down_Sunprotect")
            )
            and row["KeepSunProtect"] is False
        ):
            return
        adapter = self.adapter
        name = self.name
        adapter.log.debug(
            f"#{number} Started sunprotect end delay for {name} with {js_str(row['sunProtectEndDely'])} minutes"
        )

        def expired() -> None:
            adapter.log.debug(f"#{number}.1 End sunprotect delay for {name}")
            row["sunProtectEndtimerid"] = "0"

        delay = to_number(row["sunProtectEndDely"]) * 60000
        # setTimeout(.., NaN) fires at once
        row["sunProtectEndtimerid"] = adapter.set_timeout(expired, delay if is_finite(delay) else 1)

    async def _read_level(self) -> tuple[Any, int | float] | None:
        """Current level of the shutter: raw value and rounded value. None when it has no value."""
        state = await self.adapter.get_foreign_state(self.row["name"])
        if state is None or state.val is None:
            return None
        return state.val, round_level(parse_float(state.val), self.v_round)

    def _above_sun_height(self, level: float) -> bool:
        """The shutter is more open than the sun protection height."""
        target = parse_float(self.height_down_sun)
        return level < target if self.convert_shutter else level > target

    def _log_basis(self, raw: Any, suffix: str = "") -> None:
        row = self.row
        height = js_str(round_level(raw, self.v_round))
        current = js_str(row["currentHeight"])
        self.adapter.log.debug(
            f"{self.name}: Check basis for sunprotect. Height:{height} > HeightDownSun: "
            f"{js_str(self.height_down_sun)} AND Height:{height} == currentHeight:{current} AND "
            f"currentHeight:{current} == heightUp:{js_str(row['heightUp'])}{suffix}"
        )

    async def _publish_auto_state(self) -> None:
        await self.adapter.set_state(f"shutters.autoState.{self.name_device}", self.row["currentAction"], True)

    def _hold_start_for_alarm(self) -> None:
        """An alarm is active: go to the sun protection height when it ends."""
        row = self.row
        row["alarmTriggerLevel"] = parse_float(self.height_down_sun)
        row["alarmTriggerAction"] = "sunProtect"
        self.adapter.log.info(
            f"SunProtect not moving down now due to active alarm: {self.name} value: {js_str(self.height_down_sun)}%"
        )

    def _hold_end_for_alarm(self, action: str = "up") -> None:
        """An alarm is active: open the shutter when it ends."""
        row = self.row
        if row["alarmTriggerAction"] == "sunProtect":
            row["sunProtectEndtimerid"] = ""
            row["alarmTriggerLevel"] = parse_float(row["heightUp"])
            row["alarmTriggerAction"] = action
            self.adapter.log.info(
                f"SunProtect not moving up now due to active alarm: {self.name} value: {js_str(row['heightUp'])}%"
            )

    def _alarm_holds_start(self) -> bool:
        """There is an alarm, or there was one a short time ago and the awning waits."""
        row = self.row
        if self.pending_alarm:
            # an awning that was closed for the day stays closed after the alarm
            if not self._closed_awning(row["currentAction"]) and not self._closed_awning(row["alarmTriggerAction"]):
                self._hold_start_for_alarm()
            return True
        return is_held(self.adapter, row)

    def _closed_awning(self, action: Any) -> bool:
        """The awning was closed for the day. Open and closed can be the same position, so only the action tells."""
        return is_awning(self.row) and action in ("down", "middle")

    async def start(
        self,
        reason: str,
        details: str | None,
        *,
        outside_temp: float | None = None,
        log_basis: bool = True,
        publish_open_in_sun_protect: bool = True,
    ) -> None:
        """Start the sun protection (the conditions of the type are fulfilled).

        outside_temp is only given for the types with heat protection.
        """
        if self._alarm_holds_start():
            return
        current = await self._read_level()
        if current is None:
            return
        raw, level = current
        row = self.row
        if self._closed_awning(row["currentAction"]):
            return
        debug = self.adapter.log.debug
        if log_basis:
            self._log_basis(raw)
        at_current_height = level == parse_float(row["currentHeight"])
        if (
            self._above_sun_height(level)
            and at_current_height
            and (
                loose_eq(row["currentHeight"], row["heightUp"])
                or (outside_temp is not None and self._is_hot(outside_temp))
            )
        ):
            row["currentAction"] = "sunProtect"
            row["lastAutoAction"] = "down_Sunprotect"
            row["currentHeight"] = self.height_down_sun
            await set_shutter_state(
                self.adapter, self.rows, row, parse_float(self.height_down_sun), self.name_device, reason
            )
            debug(f"Sunprotect for {self.name} is active")
            if details is not None:
                debug(details)
            debug(f"last automatic Action for {self.name}: {row['lastAutoAction']}")
            debug(
                f"Sunprotect {self.name} old height: {js_str(row['oldHeight'])}% "
                f"new height: {js_str(self.height_down_sun)}%"
            )
        elif (
            level == parse_float(row["heightDown"])
            and at_current_height
            and not loose_eq(row["currentHeight"], row["heightUp"])
            and row["currentAction"] not in ("down", "middle", "Xmas")
            and loose_eq(row["firstCompleteUp"], True)
        ):
            # check currentAction != down here. If the shutter is already closed, sunProtect must not be set.
            # Otherwise the shutter will be opened again when the sun protection ends!
            # Shutter closed: if it is opened automatically, it can be opened to heightDownSun directly
            row["currentAction"] = "OpenInSunProtect"
            if publish_open_in_sun_protect:
                await self._publish_auto_state()
            debug(
                f"Set sunprotect mode for {self.name}. Currently closed. "
                "Set to sunprotect if shutter will be opened automatically"
            )
        elif (
            level == parse_float(self.height_down_sun)
            and at_current_height
            and not loose_eq(row["currentHeight"], row["heightUp"])
            and not loose_eq(row["currentHeight"], row["heightDown"])
            and row["currentAction"] == ""
        ):
            # Shutter is in the sun protection position, but sunProtect is not set (maybe a restart):
            # set sunProtect again
            row["currentAction"] = "sunProtect"
            await self._publish_auto_state()
            debug(
                f"{self.name}: Shutter is in position sunProtect. Reset mode sunProtect to cancel sunProtect "
                f"automatically. Height:{js_str(round_level(raw, self.v_round))} "
                f"HeightDownSun:{js_str(self.height_down_sun)}"
            )

    async def start_after_close(self, *, log_trigger_action: bool = False) -> None:
        """The window is open: remember the sun protection until it is closed."""
        if self._alarm_holds_start():
            return
        current = await self._read_level()
        if current is None:
            return
        raw, level = current
        row = self.row
        if self._closed_awning(row["currentAction"]) or self._closed_awning(row["triggerAction"]):
            return
        self._log_basis(
            raw, f" AND triggerAction:{js_str(row['triggerAction'])} != down " if log_trigger_action else ""
        )
        if (
            self._above_sun_height(level)
            and level == parse_float(row["currentHeight"])
            and loose_eq(row["currentHeight"], row["heightUp"])
            and row["triggerAction"] != "down"
            and row["currentAction"] not in ("middle", "Xmas")
        ):
            row["triggerHeight"] = parse_float(self.height_down_sun)
            row["triggerAction"] = "sunProtect"
            height = js_str(self.height_down_sun)
            self.adapter.log.info(
                f" Will sunprotect ID: {self.name} value: {height}% after the window has been closed "
            )
            self.adapter.log.debug(f"save new trigger height: {height}%")
            self.adapter.log.debug(f"save new trigger action: {row['triggerAction']}")

    async def end(self, reason: str, details: str | None, *, reset_delay: bool, reset_delay_when_closed: bool) -> None:
        """End the sun protection (the end conditions of the type are fulfilled)."""
        if self.pending_alarm:
            self._hold_end_for_alarm()
            return
        current = await self._read_level()
        if current is None:
            return
        level = current[1]
        row = self.row
        debug = self.adapter.log.debug
        if (
            row["currentAction"] == "sunProtect"
            and row["KeepSunProtect"] is False
            and (level == parse_float(self.height_down_sun) or level == parse_float(row["currentHeight"]))
        ):
            if reset_delay:
                row["sunProtectEndtimerid"] = ""
            await self._drive_up(reason)
            debug(f"Sunprotect for {self.name} is not active")
            if details is not None:
                debug(details)
            debug(f"last automatic Action for {self.name}: {row['lastAutoAction']}")
            debug(
                f"Sunprotect {self.name} old height: {js_str(row['oldHeight'])}% new height: {js_str(row['heightUp'])}%"
            )
        elif row["currentAction"] == "OpenInSunProtect":
            if reset_delay_when_closed:
                row["sunProtectEndtimerid"] = ""
            row["currentAction"] = "none"
            await self._publish_auto_state()
            debug(f"OpenInSunProtect for {self.name} is not longer active")

    async def _drive_up(self, reason: str) -> None:
        row = self.row
        row["currentAction"] = "up"
        row["currentHeight"] = row["heightUp"]
        row["lastAutoAction"] = "up_Sunprotect_end"
        await set_shutter_state(self.adapter, self.rows, row, parse_float(row["heightUp"]), self.name_device, reason)

    async def end_after_close(
        self,
        number: int,
        details: str | None = None,
        *,
        reset_delay: bool = False,
        reset_delay_when_closed: bool,
    ) -> None:
        """The window is open: remember the end of the sun protection until it is closed."""
        if self.pending_alarm:
            self._hold_end_for_alarm()
            return
        current = await self._read_level()
        if current is None:
            return
        level = current[1]
        row = self.row
        log = self.adapter.log
        protected = row["triggerAction"] == "sunProtect" and row["KeepSunProtect"] is False
        trigger_height = parse_float(row["triggerHeight"])
        height_up = parse_float(row["heightUp"])
        if protected and (
            trigger_height == parse_float(self.height_down_sun) or level == parse_float(row["currentHeight"])
        ):
            row["triggerHeight"] = height_up
            row["triggerAction"] = "up"
            if reset_delay:
                row["sunProtectEndtimerid"] = ""
            self._log_end_after_close()
            if details is not None:
                log.debug(details)
        elif protected and (trigger_height == height_up or level == height_up):
            row["triggerHeight"] = height_up
            row["triggerAction"] = "up"
            log.info(
                f"#{number} Will end sunprotect ID: {self.name} value: {js_str(row['triggerHeight'])}% "
                "after is the value for up"
            )
            self._log_trigger()
        elif row["currentAction"] == "OpenInSunProtect":
            if reset_delay_when_closed:
                row["sunProtectEndtimerid"] = ""
            row["triggerAction"] = "none"
            log.debug(f"OpenInSunProtect for {self.name} is not longer active")

    def _log_trigger(self) -> None:
        self.adapter.log.debug(f"save new trigger height: {js_str(self.row['triggerHeight'])}%")
        self.adapter.log.debug(f"save new trigger action: {self.row['triggerAction']}")

    def _log_end_after_close(self) -> None:
        self.adapter.log.info(
            f" Will end sunprotect ID: {self.name} value: {js_str(self.height_down_sun)}% "
            "after the window has been closed "
        )
        self.adapter.log.debug(f"Sunprotect for {self.name} is not active anymore")
        self._log_trigger()

    async def end_by_elevation(self) -> None:
        """The sun is at the end elevation of the sun protection."""
        row = self.row
        if self.may_drive("onlyDown", "off"):
            self._stop_end_delay()
            if self.pending_alarm:
                self._hold_end_for_alarm("none")
            elif (current := await self._read_level()) is not None:
                level = current[1]
                if (
                    row["currentAction"] in ("sunProtect", "manu_sunProtect")
                    and row["KeepSunProtect"] is False
                    and (level == parse_float(self.height_down_sun) or level == parse_float(row["currentHeight"]))
                ):
                    row["sunProtectEndtimerid"] = ""
                    await self._drive_up("Sunprotect #422")
                    self.adapter.log.debug(f"Sunprotect for {self.name} is completed")
                    self.adapter.log.debug(f"last automatic Action for {self.name}: {row['lastAutoAction']}")
                    self.adapter.log.debug(f"save current height: {js_str(row['currentHeight'])}% from {self.name}")

        if self.after_close:
            self._stop_end_delay()
            if self.pending_alarm:
                self._hold_end_for_alarm("none")
            elif (current := await self._read_level()) is not None:
                if (
                    row["triggerAction"] in ("sunProtect", "manu_sunProtect")
                    and row["KeepSunProtect"] is False
                    and (
                        parse_float(row["triggerHeight"]) == parse_float(self.height_down_sun)
                        or current[1] == parse_float(row["currentHeight"])
                    )
                ):
                    row["triggerHeight"] = parse_float(row["heightUp"])
                    row["triggerAction"] = "up"
                    row["sunProtectEndtimerid"] = ""
                    self._log_end_after_close()

    def _stop_end_delay(self) -> None:
        timer = self.row["sunProtectEndtimerid"]
        if not loose_eq(timer, "") and not loose_eq(timer, "0"):
            self.adapter.log.debug(f"Stopping sunprotect delay for {self.name}")
            self.adapter.clear_timeout(timer)
            self.row["sunProtectEndtimerid"] = ""


# ---- in- & outside temperature and light sensor ---------------------------------------------------------


async def _in_and_outside_temperature(check: _ShutterCheck, sensors: _SensorCache, azimuth: float) -> None:
    row = check.row
    await check.read_window()
    if row["tempSensor"] == "" or not check.may_drive("off"):
        return

    inside_temp = await sensors.read(row["tempSensor"])
    outside_temp = await sensors.read(row["outsideTempSensor"])
    sun_light = await sensors.read(row["lightSensor"])
    heat_active = check.heat_protection(outside_temp)
    if heat_active:
        check.adapter.log.debug(f"currentAction {js_str(row['currentAction'])}")
    check.reset_end_delay_when_bright(sun_light)

    if (
        check.may_drive("onlyUp")
        and check.inside_warm(inside_temp)
        and check.outside_warm_and_bright(outside_temp, sun_light)
        and check.not_protected("currentAction", heat_active)
    ):
        await check.start(
            "Sunprotect #410",
            _inside_start_details(row, inside_temp, outside_temp, sun_light),
            outside_temp=outside_temp,
        )

    if (
        check.after_close
        and check.inside_warm(inside_temp)
        and check.outside_warm_and_bright(outside_temp, sun_light)
        and check.not_protected("triggerAction")
    ):
        await check.start_after_close(log_trigger_action=True)

    def ended(hysteresis_light: float) -> str | None:
        hysteresis_outside = _hysteresis(row["hysteresisOutside"], row["tempOutside"])
        hysteresis_inside = _hysteresis(row["hysteresisInside"], row["tempInside"])
        if (
            inside_temp < hysteresis_inside
            or hysteresis_outside > outside_temp
            or check.dark_after_delay(hysteresis_light, sun_light)
        ):
            return (
                f"Temperature inside: {js_str(inside_temp)} < {js_str(hysteresis_inside)} OR ( Temperature outside: "
                f"{js_str(outside_temp)} < {js_str(hysteresis_outside)} OR Light: {js_str(sun_light)} < "
                f"{js_str(hysteresis_light)} )"
            )
        return None

    if check.may_drive("onlyDown"):
        hysteresis_light = _hysteresis(row["hysteresisLight"], row["valueLight"])
        check.start_end_delay(1, hysteresis_light, sun_light)
        if (details := ended(hysteresis_light)) is not None:
            await check.end("Sunprotect #411", details, reset_delay=True, reset_delay_when_closed=True)

    if check.after_close:
        hysteresis_light = _hysteresis(row["hysteresisLight"], row["valueLight"])
        check.start_end_delay(2, hysteresis_light, sun_light)
        if (details := ended(hysteresis_light)) is not None:
            await check.end_after_close(1, details, reset_delay_when_closed=True)


def _inside_start_details(row: ShutterSettings, inside_temp: float, outside_temp: float, sun_light: float) -> str:
    return (
        f"Temperature inside: {js_str(inside_temp)} > {js_str(row['tempInside'])} AND ( Temperatur outside: "
        f"{js_str(outside_temp)} > {js_str(row['tempOutside'])} AND Light: {js_str(sun_light)} > "
        f"{js_str(row['valueLight'])} )"
    )


# ---- in- & outside temperature, light sensor and direction ----------------------------------------------


async def _in_and_outside_temperature_and_direction(
    check: _ShutterCheck, sensors: _SensorCache, azimuth: float
) -> None:
    row = check.row
    check.set_direction_range()
    await check.read_window()
    if row["tempSensor"] == "" or not check.may_drive("off"):
        return

    inside_temp = await sensors.read(row["tempSensor"])
    outside_temp = await sensors.read(row["outsideTempSensor"])
    heat_active = check.heat_protection(outside_temp)
    sun_light = await sensors.read(row["lightSensor"])
    check.reset_end_delay_when_bright(sun_light)

    if (
        check.may_drive("onlyUp")
        and check.in_direction(azimuth)
        and check.inside_warm(inside_temp)
        and check.outside_warm_and_bright(outside_temp, sun_light)
        and check.not_protected("currentAction", heat_active)
    ):
        # the original does not write the auto state 'OpenInSunProtect' for this type
        await check.start(
            "Sunprotect #412",
            _inside_start_details(row, inside_temp, outside_temp, sun_light),
            outside_temp=outside_temp,
            publish_open_in_sun_protect=False,
        )

    if (
        check.after_close
        and check.in_direction(azimuth)
        and check.inside_warm(inside_temp)
        and check.outside_warm_and_bright(outside_temp, sun_light)
        and check.not_protected("triggerAction")
    ):
        await check.start_after_close(log_trigger_action=True)

    def ended(hysteresis_light: float) -> str | None:
        hysteresis_outside = _hysteresis(row["hysteresisOutside"], row["tempOutside"])
        hysteresis_inside = _hysteresis(row["hysteresisInside"], row["tempInside"])
        if (
            inside_temp < hysteresis_inside
            or check.range_plus < azimuth
            or hysteresis_outside > outside_temp
            or check.dark_after_delay(hysteresis_light, sun_light)
        ):
            return (
                f"Range: {js_str(check.range_plus)} < {js_str(azimuth)} OR Temperature inside: {js_str(inside_temp)} < "
                f"{js_str(hysteresis_inside)} OR ( Temperature outside: {js_str(outside_temp)} < "
                f"{js_str(hysteresis_outside)} OR Light: {js_str(sun_light)} < {js_str(hysteresis_light)})"
            )
        return None

    if check.may_drive("onlyDown"):
        hysteresis_light = _hysteresis(row["hysteresisLight"], row["valueLight"])
        check.start_end_delay(3, hysteresis_light, sun_light)
        if (details := ended(hysteresis_light)) is not None:
            await check.end("Sunprotect #413", details, reset_delay=True, reset_delay_when_closed=True)

    if check.after_close:
        hysteresis_light = _hysteresis(row["hysteresisLight"], row["valueLight"])
        check.start_end_delay(4, hysteresis_light, sun_light)
        if (details := ended(hysteresis_light)) is not None:
            await check.end_after_close(2, details, reset_delay_when_closed=False)


# ---- outside temperature, light sensor and direction ----------------------------------------------------


async def _outside_temperature_and_direction(check: _ShutterCheck, sensors: _SensorCache, azimuth: float) -> None:
    row = check.row
    check.set_direction_range()
    await check.read_window()
    if not check.may_drive("off"):
        return

    outside_temp = await sensors.read(row["outsideTempSensor"])
    heat_active = check.heat_protection(outside_temp)
    sun_light = await sensors.read(row["lightSensor"])
    check.reset_end_delay_when_bright(sun_light)

    if (
        check.may_drive("onlyUp")
        and check.in_direction(azimuth)
        and check.outside_warm_and_bright(outside_temp, sun_light)
        and check.not_protected("currentAction", heat_active)
    ):
        await check.start(
            "Sunprotect #414",
            f"Temperatur outside: {js_str(outside_temp)} > {js_str(row['tempOutside'])} AND Light: "
            f"{js_str(sun_light)} > {js_str(row['valueLight'])}",
            outside_temp=outside_temp,
        )

    if (
        check.after_close
        and check.in_direction(azimuth)
        and check.outside_warm_and_bright(outside_temp, sun_light)
        and check.not_protected("triggerAction")
    ):
        await check.start_after_close()

    def ended(hysteresis_light: float, hysteresis_outside: float) -> bool:
        return (
            check.range_plus < azimuth
            or hysteresis_outside > outside_temp
            or check.dark_after_delay(hysteresis_light, sun_light)
        )

    if check.may_drive("onlyDown"):
        hysteresis_outside = _hysteresis(row["hysteresisOutside"], row["tempOutside"])
        hysteresis_light = _hysteresis(row["hysteresisLight"], row["valueLight"])
        check.start_end_delay(5, hysteresis_light, sun_light)
        if ended(hysteresis_light, hysteresis_outside):
            await check.end(
                "Sunprotect #415",
                _outside_end_details(outside_temp, hysteresis_outside, sun_light, hysteresis_light),
                reset_delay=True,
                reset_delay_when_closed=False,
            )

    if check.after_close:
        hysteresis_outside = _hysteresis(row["hysteresisOutside"], row["tempOutside"])
        hysteresis_light = _hysteresis(row["hysteresisLight"], row["valueLight"])
        check.start_end_delay(6, hysteresis_light, sun_light)
        if ended(hysteresis_light, hysteresis_outside):
            await check.end_after_close(3, reset_delay_when_closed=True)


def _outside_end_details(
    outside_temp: float, hysteresis_outside: float, sun_light: float, hysteresis_light: float
) -> str:
    return (
        f"Temperature outside: {js_str(outside_temp)} < {js_str(hysteresis_outside)} OR Light: "
        f"{js_str(sun_light)} < {js_str(hysteresis_light)}"
    )


# ---- direction ------------------------------------------------------------------------------------------


async def _only_direction(check: _ShutterCheck, sensors: _SensorCache, azimuth: float) -> None:
    check.set_direction_range()
    await check.read_window()
    if not check.may_drive("off"):
        return

    if check.may_drive("onlyUp") and check.in_direction(azimuth) and check.not_protected("currentAction"):
        await check.start(
            "Sunprotect #416",
            f"RangeMinus: {js_str(check.range_minus)} < {js_str(azimuth)}"
            f"RangePlus: {js_str(check.range_plus)} > {js_str(azimuth)}",
        )

    if check.after_close and check.in_direction(azimuth) and check.not_protected("triggerAction"):
        await check.start_after_close()

    if check.may_drive("onlyDown") and check.range_plus < azimuth:
        await check.end(
            "Sunprotect #417",
            f"Range: {js_str(check.range_plus)} < {js_str(azimuth)}",
            reset_delay=False,
            reset_delay_when_closed=False,
        )

    if check.after_close and check.range_plus < azimuth:
        await check.end_after_close(4, reset_delay_when_closed=False)


# ---- outside temperature and light sensor ---------------------------------------------------------------


async def _only_outside_temperature(check: _ShutterCheck, sensors: _SensorCache, azimuth: float) -> None:
    row = check.row
    await check.read_window()
    if not check.may_drive("off"):
        return

    outside_temp = await sensors.read(row["outsideTempSensor"])
    heat_active = check.heat_protection(outside_temp)
    sun_light = await sensors.read(row["lightSensor"])
    check.reset_end_delay_when_bright(sun_light)

    if (
        check.may_drive("onlyUp")
        and check.outside_warm_and_bright(outside_temp, sun_light)
        and check.not_protected("currentAction", heat_active)
    ):
        await check.start(
            "Sunprotect #418",
            f"Temperature outside: {js_str(outside_temp)} > {js_str(row['tempOutside'])} AND Light: "
            f"{js_str(sun_light)} > {js_str(row['valueLight'])}",
            outside_temp=outside_temp,
        )

    if (
        check.after_close
        and check.outside_warm_and_bright(outside_temp, sun_light)
        and check.not_protected("triggerAction")
    ):
        await check.start_after_close()

    if check.may_drive("onlyDown"):
        hysteresis_outside = _hysteresis(row["hysteresisOutside"], row["tempOutside"])
        hysteresis_light = _hysteresis(row["hysteresisLight"], row["valueLight"])
        check.start_end_delay(7, hysteresis_light, sun_light)
        if check.dark_after_delay(hysteresis_light, sun_light) or hysteresis_outside > outside_temp:
            await check.end(
                "Sunprotect #419",
                _outside_end_details(outside_temp, hysteresis_outside, sun_light, hysteresis_light),
                reset_delay=True,
                reset_delay_when_closed=True,
            )

    if check.after_close:
        hysteresis_outside = _hysteresis(row["hysteresisOutside"], row["tempOutside"])
        hysteresis_light = _hysteresis(row["hysteresisLight"], row["valueLight"])
        check.start_end_delay(8, hysteresis_light, sun_light)
        if check.dark_after_delay(hysteresis_light, sun_light) or hysteresis_outside > outside_temp:
            await check.end_after_close(5, reset_delay=True, reset_delay_when_closed=True)


# ---- inside temperature ---------------------------------------------------------------------------------


async def _only_inside_temperature(check: _ShutterCheck, sensors: _SensorCache, azimuth: float) -> None:
    row = check.row
    await check.read_window()
    if row["tempSensor"] == "" or not check.may_drive("off"):
        return

    inside_temp = await sensors.read(row["tempSensor"])

    if check.may_drive("onlyUp") and check.inside_warm(inside_temp) and check.not_protected("currentAction"):
        await check.start("Sunprotect #420", None, log_basis=False)

    if check.after_close and check.inside_warm(inside_temp) and check.not_protected("triggerAction"):
        await check.start_after_close()

    if check.may_drive("onlyDown") and inside_temp < _hysteresis(row["hysteresisInside"], row["tempInside"]):
        await check.end("Sunprotect #421", None, reset_delay=False, reset_delay_when_closed=False)

    if check.after_close and inside_temp < _hysteresis(row["hysteresisInside"], row["tempInside"]):
        await check.end_after_close(6, reset_delay_when_closed=False)


_CHECKS: dict[str, Callable[[_ShutterCheck, _SensorCache, float], Awaitable[None]]] = {
    "in- & outside temperature": _in_and_outside_temperature,
    "in- & outside temperature and direction": _in_and_outside_temperature_and_direction,
    "outside temperature and direction": _outside_temperature_and_direction,
    "only direction": _only_direction,
    "only outside temperature": _only_outside_temperature,
    "only inside temperature": _only_inside_temperature,
}


async def sun_protect(
    adapter: Any,
    elevation: Any,
    azimuth: Any,
    shutter_settings: list[ShutterSettings] | None,
    sensor_id: str | None = None,
) -> list[ShutterSettings] | None:
    """Sun protection by temperature, light and direction (incl. heat protection, hysteresis and end delay).

    With sensor_id only the shutters that use this temperature or light sensor are checked; sun position
    changes check all shutters.
    """
    delay_up = adapter.config["driveDelayUpAstro"]
    drive_delay_ms = 20 if loose_eq(delay_up, 0) else to_number(delay_up) * 1000
    v_round = adapter.config["shutterStateRound"]
    sensors = _SensorCache(adapter)
    elevation = to_number(elevation)
    azimuth = to_number(azimuth)

    async def drive_delay(drives_before: int) -> None:
        # keeps several shutters from starting at the same time - only needed after a real drive
        if get_drive_count(adapter) != drives_before:
            await adapter.delay(drive_delay_ms)
            sensors.clear()  # read the sensors again after waiting

    await adapter.delay(2000)

    if shutter_settings is None:
        return None

    result = [
        row
        for row in shutter_settings
        if is_enabled(row)
        and (not sensor_id or sensor_id in (row["tempSensor"], row["outsideTempSensor"], row["lightSensor"]))
    ]
    end_elevation = adapter.config["sunProtEndElevation"]

    if elevation > to_number(end_elevation):
        for selected in result:
            for row in shutter_settings:
                if row["shutterName"] != selected["shutterName"]:
                    continue
                drives_before = get_drive_count(adapter)
                check = _ShutterCheck(adapter, shutter_settings, row, v_round)
                check.pending_alarm = await check_pending_alarm(adapter, row)
                auto_sun = await adapter.get_state(f"shutters.autoSun.{check.name_device}")
                if auto_sun is not None and auto_sun.val is True and row["type"] in _CHECKS:
                    await _CHECKS[row["type"]](check, sensors, azimuth)
                    await drive_delay(drives_before)
        return shutter_settings

    # end of the sun protection with the elevation limit
    end_start = parse_int(end_elevation)
    end_stop = to_number(end_elevation) - 1
    for selected in result:
        for row in shutter_settings:
            if row["shutterName"] != selected["shutterName"]:
                continue
            drives_before = get_drive_count(adapter)
            # the sun may pass the range between two checks, but an awning must not stay extended at night
            passed = is_awning(row) and elevation < end_stop and row["currentAction"] == "sunProtect"
            if not passed and not (end_stop <= elevation <= end_start and row["currentAction"] in ("sunProtect", "manu_sunProtect")):
                continue
            check = _ShutterCheck(adapter, shutter_settings, row, v_round)
            if check.convert_shutter:
                adapter.log.debug(f"{check.name} level conversion is enabled")
            elif parse_float(row["heightDown"]) < parse_float(row["heightUp"]):
                adapter.log.debug(f"{check.name} level conversion is disabled ...")
            check.pending_alarm = await check_pending_alarm(adapter, row)
            auto_sun = await adapter.get_state(f"shutters.autoSun.{check.name_device}")
            if auto_sun is not None and auto_sun.val is True:
                await check.read_window()
                await check.end_by_elevation()
                await drive_delay(drives_before)
    return shutter_settings
