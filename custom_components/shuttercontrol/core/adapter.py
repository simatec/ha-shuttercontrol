"""The shuttercontrol adapter: start, events, calculation of the drive times (main.ts)."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine
from datetime import datetime
import json
import math
from typing import Any

from .acknowledge import (
    SHUTTER_SWITCH_CHANNELS,
    acknowledge_command,
    acknowledge_pending_commands,
    control_buttons,
    control_switches,
    is_own_acknowledge,
    set_control_from_trigger,
)
from .after_alarm import forget_decision, is_held
from .applies import forget_unused, lock_ended, manual_ended, pause_ended, sleep_ended
from .areas import BASE_AREAS, BASE_TOKENS, has_times, own_areas, own_tokens
from .awning import (
    AWNING_DEFAULTS,
    AWNING_RUNTIME_FIELDS,
    enabled_awnings,
    is_awning,
    publish_state,
    remember_retraction,
    restore_after_skip,
    take_retraction,
)
from .blind import action_at, after_reset, is_blind
from .button_action import button_action
from .catch_up import Times, catch_up
from .due import DUE_FIELDS, manual_minutes, needs_due, note_protection, person_moved
from .elevation_down import elevation_down
from .host import LEVEL_TOLERANCE, Host
from .is_summer_time import is_summer_time, to_bool
from .js import (
    device_name,
    is_enabled,
    is_finite,
    is_nan,
    js_round,
    js_str,
    loose_eq,
    norm,
    parse_float,
    parse_int,
    round_level,
    strict_eq,
    to_number,
    truthy,
)
from .level import is_same_after_start, shutter_level
from .permission import is_asleep, is_closing_locked, is_paused
from .reasons import CATCH_UP, MANUAL_END
from .set_shutter import set_shutter_state
from .shutter_alarm import (
    active_shutter_alarm,
    check_awning_alarms,
    check_frost_alarm,
    is_alarm_state_changed,
    shutter_alarm,
)
from .shutter_brightness_sensor import (
    add_brightness_values,
    brightness_state,
    count_missing_brightness_values,
    is_brightness_down_for_all,
    shutter_brightness_sensor,
    shutter_up_brightness_latest,
)
from .shutter_down_area import shutter_down_area
from .shutter_down_children import shutter_down_children
from .shutter_down_complete import shutter_down_complete
from .shutter_down_late import shutter_down_late
from .shutter_down_living import shutter_down_living
from .shutter_down_sleep import shutter_down_sleep
from .shutter_golden_hour import shutter_golden_hour
from .shutter_state import shutter_state
from .shutter_sunrise_sunset import shutter_sunrise_sunset
from .shutter_up_area import shutter_up_area
from .shutter_up_children import shutter_up_children
from .shutter_up_living import shutter_up_living
from .shutter_up_sleep import shutter_up_sleep
from .sun_protect import check_start_delays, note_sun, sun_protect
from .suncalc import get_position, get_times
from .trigger_change import return_from_window, trigger_change
from .types import AdapterConfig, ShutterSettings, State
from .waits import PAUSE, PERSON, cancel_sun_start, mark
from .window_level import STANDS_STILL, clear_window_level_timers

# fields of a shutter which are stored in shutters.currentStates
RUNTIME_FIELDS = (
    "currentAction",
    "currentHeight",
    "triggerAction",
    "triggerHeight",
    "oldHeight",
    "firstCompleteUp",
    "alarmTriggerLevel",
    "alarmTriggerAction",
    "lastAutoAction",
    # only while a function needs them, see due.py
    *DUE_FIELDS,
    # time (milliseconds) of the last manual movement, only with `manualEnd`
    "manualSince",
)

# a shutter may still move the old way for this time (milliseconds) after a new command
_TURNS_ROUND = 5000
# longest time (milliseconds) a shutter needs to its new position
_LONGEST_TRAVEL = 120000
# some devices stop up to this far beside their target
_MISSED_BY = 5
# the manual mode ends at the earliest this long (milliseconds) after the start
_START_MANUAL_END = 10000


def _uses_manual_mode(row: ShutterSettings) -> bool:
    """A function that depends on the manual mode is switched on."""
    return manual_minutes(row) > 0 or any(loose_eq(row[key], True) for key in ("manualHoldsUp", "manualHoldsDown"))


def _runtime_fields(shutter: ShutterSettings) -> tuple[str, ...]:
    return (*RUNTIME_FIELDS, *AWNING_RUNTIME_FIELDS) if is_awning(shutter) else RUNTIME_FIELDS


# all jobs of the adapter and its modules, cancelled on unload
JOB_NAMES = (
    "shutterUpGoldenHourEnd",
    "calcTimer",
    "xmasTimer",
    "shutterDownGoldenHour",
    "shutterUpSunrise",
    "shutterDownSunset",
    "shutterUpLiving",
    "shutterDownLiving",
    "shutterUpSleep",
    "shutterDownLate",
    "shutterDownComplete",
    "shutterDownSleep",
    "calcPosTimer",
    "shutterUpChildren",
    "shutterDownChildren",
    "shutterDownBrightness",
    "shutterUpBrightnessLatest",
)

ALARM_TYPES = {
    "alarmWind1": "Wind 1",
    "alarmWind2": "Wind 2",
    "alarmRain": "Rain",
    "alarmFrost": "Frost",
    "alarmFire": "Fire",
}

# defaults of shutterConfigCheck for falsy settings, in the original order (None: value of triggerDrive)
CONFIG_DEFAULTS: tuple[tuple[str, str | None], ...] = (
    ("triggerState", "none"),
    ("triggerStateTilted", "none"),
    ("typeUp", "sunrise"),
    ("typeDown", "sunset"),
    ("heightUp", "100"),
    ("heightDown", "0"),
    ("triggerDrive", "100"),
    ("triggerDriveTildet", None),
    ("triggerChange", "off"),
    ("elevation", "8"),
    ("type", "in- & outside temperature and direction"),
    ("heightDownSun", "30"),
    ("direction", "120"),
    ("directionRange", "50"),
    ("tempInside", "23"),
    ("tempOutside", "23"),
    ("valueLight", "15"),
    ("autoDrive", "off"),
    ("hysteresisOutside", "5"),
    ("hysteresisInside", "5"),
    ("hysteresisLight", "5"),
    ("XmasLevel", "0"),
    ("betweenPositionLevel", "50"),
    ("trigDelyUp", "0"),
    ("trigDelyDown", "0"),
    ("sunProtectEndDely", "0"),
)

# flags which are set to False when they are missing
CONFIG_FLAGS = (
    "LateDown",
    "inSummerNotDown",
    "KeepSunProtect",
    "driveAfterClose",
    "useXmasLevel",
    "betweenPosition",
    "useOpenWindowLevel",
    "enableAlarmWind1",
    "enableAlarmWind2",
    "enableAlarmRain",
    "enableAlarmFrost",
    "enableAlarmFire",
)


def parse_coordinate(value: Any) -> int | float | None:
    """Convert a latitude or longitude into a number. A decimal comma (e.g. "9,75") is accepted."""
    if value is None or js_str(value).strip() == "":
        return None
    num = to_number(js_str(value).strip().replace(",", ".", 1))
    return num if is_finite(num) else None


def is_valid_coordinate(value: Any, limit: int) -> bool:
    """Check a latitude (limit 90) or longitude (limit 180)."""
    num = parse_coordinate(value)
    return num is not None and abs(num) <= limit


def add_minutes(time: str, mins_to_add: Any) -> str:
    """Add minutes to a time string (hh:mm)."""

    def pad(number: int | float) -> str:
        return f"{'0' if number < 10 else ''}{js_str(number)}"

    piece = time.split(":")
    mins = to_number(piece[0]) * 60 + to_number(piece[1]) + to_number(mins_to_add)
    if not math.isfinite(mins):
        return f"00:{pad(math.nan)}"
    # the % operator keeps the sign of the dividend
    return f"{pad(int(math.fmod(mins, 24 * 60) / 60))}:{pad(norm(math.fmod(mins, 60)))}"


def _hh_mm(date: datetime | None) -> str:
    """Format a time of SunCalc as hh:mm. None (time does not occur) raises, as in the original."""
    if date is None:
        raise ValueError("time does not occur")
    return f"{date.hour:02d}:{date.minute:02d}"


def _is_time(value: Any) -> bool:
    return isinstance(value, str)


def _type_of(value: Any) -> str:
    """Typeof for the values a setting can have."""
    if value is None:
        return "undefined"
    if isinstance(value, bool):
        return "boolean"
    return "string" if isinstance(value, str) else "number"


def _less(left: Any, right: Any) -> bool:
    """The < operator for two times; a missing time is never smaller."""
    return isinstance(left, str) and isinstance(right, str) and left < right


def _stringify(value: Any) -> str:
    """JSON.stringify for the runtime states: undefined fields are left out, NaN becomes null."""

    def clean(item: Any) -> Any:
        if isinstance(item, dict):
            return {key: clean(val) for key, val in item.items() if val is not None}
        return None if is_nan(item) else item

    return json.dumps(clean(value), ensure_ascii=False, separators=(",", ":"))


class Shuttercontrol:
    """Central logic of the adapter. The runtime (js-controller, node-schedule) is the host."""

    def __init__(self, host: Host) -> None:
        """Create the adapter for the given host."""
        self.host = host
        self.log = host.log

        self.auto_living_str: Any = None
        self.auto_sleep_str: Any = None
        self.auto_children_str: Any = None
        # own areas of the user by token ("Area1"): switch control.auto<token> and number of shutters driving before
        self.own_tokens = own_tokens(host.config)
        self.auto_own: dict[str, Any] = dict.fromkeys(self.own_tokens)
        self.delay_up_own: dict[str, int] = dict.fromkeys(self.own_tokens, 0)
        self.delay_down_own: dict[str, int] = dict.fromkeys(self.own_tokens, 0)
        self.delay_up = 0
        self.delay_up_children = 0
        self.delay_down = 0
        self.delay_down_children = 0
        self.res_trigger_change = ""
        self.shutter_settings: list[ShutterSettings] = []
        # astro times and drive times by area ("Living", "Sleep", "Children", own areas)
        self.astro_time_up: dict[str, str | None] = {}
        self.astro_time_down: dict[str, str | None] = {}
        self.up_time: dict[str, Any] = dict.fromkeys(self.area_tokens)
        self.down_time: dict[str, Any] = dict.fromkeys(self.area_tokens)
        self._debug_cnt = 0

        self._timer: Any = None
        # pending (debounced) write of shutters.currentStates
        self._save_timer: Any = None
        # True once the stored runtime states were read on start - before that nothing may be written back
        self._states_loaded = False

        self.res_trigger: list[str] = []
        self.res_sun_inside_temp: list[str] = []
        self.res_sun_outside_temp: list[str] = []
        self.res_sun_light: list[str] = []
        self.res_shutter_state: list[str] = []
        self.res_sun_condition: list[str] = []
        # entities that pause the automatic or tell that somebody sleeps
        self.res_conditions: list[str] = []
        self.last_light_sensor_value: dict[str, int] = {}

        # existing state objects by channel, read on start to find the states of deleted shutters
        self.obj_auto: dict[str, list[str]] = {
            "autoUp": [],
            "autoDown": [],
            "autoSun": [],
            "autoState": [],
            "autoLevel": [],
        }

        self.wait_time_4_state_check: int | float = 10
        # per shutter name: brightness is below the value for closing of the shutter, the down drive is done
        self.brightness_down: dict[str, bool] = {}

        self.sunset_str: str | None = None
        self.sunrise_str: str | None = None
        self.golden_hour: str | None = None
        self.golden_hour_end: str | None = None
        self.day_str = 0
        # switches control.Holiday / control.schoolfree
        self.holiday_switch: Any = None
        self.schoolfree_switch: Any = None
        # holiday and schoolfree instances
        self.public_holiday_str: Any = None
        self.public_holiday_tomorrow_str: Any = None
        self.schoolfree_str: Any = None
        self.schoolfree_tomorrow_str: Any = None

        self.azimuth: int | float | None = None
        self.elevation: int | float | None = None

    @property
    def config(self) -> AdapterConfig:
        """The configuration of the host."""
        return self.host.config

    @property
    def namespace(self) -> str:
        """The namespace of the own states."""
        return self.host.namespace

    @property
    def area_tokens(self) -> list[str]:
        """Tokens of all areas: the base areas, then the own ones."""
        return [*BASE_TOKENS, *self.own_tokens]

    def _run_task(self, task: Coroutine[Any, Any, Any], name: str) -> None:
        """Start an asynchronous task without waiting for it. The host logs a failure as error."""
        self.host.create_task(task, name)

    def _set_info(self, name: str, val: Any) -> None:
        """Write a state below `info` without waiting for it."""
        self._run_task(self.host.set_state(f"info.{name}", val, True), f"setState info.{name}")

    # +++++++++++++++++++ main on start of Adapter ++++++++++++++++++++

    async def on_ready(self) -> None:
        """Start the adapter."""
        host = self.host
        config = self.config

        # per shutter brightness values for the light sensor: take over the global values on update (#832)
        await self._migrate_brightness_values()

        # reset current Action in the night at 02:30
        host.schedule_job("calcTimer", "30 2 * * *", self.calc_timer)

        # check the christmas period every day shortly after midnight
        host.schedule_job("xmasTimer", "5 0 0 * * *", self.sync_xmas_state)

        self._run_task(self._after_start(self.check_states), "checkStates")

        # christmas period: info.Xmas and switch control.Xmas
        self._run_task(self.sync_xmas_state(), "syncXmasState")

        # read shutter settings from config
        self.shutter_settings = config["events"]
        self._run_task(self.save_current_states(True), "saveCurrentStates")
        self._timer = host.set_timeout(self._on_start_timer, 2000)

        self._run_task(self.get_system_data(), "GetSystemData")

        host.subscribe_states("control.*")
        # only to acknowledge the commands, the values are read when they are needed
        for channel in SHUTTER_SWITCH_CHANNELS:
            host.subscribe_states(f"shutters.{channel}.*")
        host.subscribe_states("shutters.pause.*")
        host.subscribe_states("info.Elevation")
        host.subscribe_states("info.Azimut")

        if config["publicHolidays"] is True:
            host.subscribe_foreign_states(f"{js_str(config['publicHolInstance'])}.heute.*")
            host.subscribe_foreign_states(f"{js_str(config['publicHolInstance'])}.morgen.*")

        if config["schoolfree"] is True:
            host.subscribe_foreign_states(f"{js_str(config['schoolfreeInstance'])}.info.*")

        for key in ("HolidayDP", "schoolfreeDP"):
            if config[key]:
                host.subscribe_foreign_states(config[key])
                self.log.info(f"subscribe: {config[key]}")

        for area in self.area_tokens:
            if config[f"triggerAuto{area}"]:
                host.subscribe_foreign_states(config[f"triggerAuto{area}"])

        if config["lightsensorUpDown"]:
            host.subscribe_foreign_states(config["lightsensorUpDown"])
            self._run_task(self._after_start(self._read_brightness_down), "brightnessState")

        for key in ALARM_TYPES:
            if config[key]:
                host.subscribe_foreign_states(config[key])

        if config["pauseEntity"]:
            self.res_conditions.append(config["pauseEntity"])
            host.subscribe_foreign_states(config["pauseEntity"])

        if self.shutter_settings is not None:
            for key, target, text in (
                ("triggerID", self.res_trigger, "trigger for shuttercontrol"),
                ("tempSensor", self.res_sun_inside_temp, "trigger for inside temperature"),
                ("outsideTempSensor", self.res_sun_outside_temp, "trigger for outside temperature"),
                ("lightSensor", self.res_sun_light, "trigger for Light Sensor"),
                ("sunConditionEntity", self.res_sun_condition, "condition of the sun protection"),
                ("pauseEntity", self.res_conditions, "pause"),
                ("sleepEntity", self.res_conditions, "sleep"),
                ("closeLockEntity", self.res_conditions, "lock of the closing"),
                ("name", self.res_shutter_state, "Shutter State"),
            ):
                for shutter in self.shutter_settings:
                    if shutter[key] and shutter[key] not in target:
                        target.append(shutter[key])
                for element in target:
                    host.subscribe_foreign_states(element)
                    self.log.debug(f"{text}: {element}")
            self.last_light_sensor_value = dict.fromkeys(self.res_sun_light, 0)

    @staticmethod
    async def _after_start(func: Callable[[], Coroutine[Any, Any, None]]) -> None:
        """Run a function after on_ready: the original does it in the callback of a database request."""
        await asyncio.sleep(0)
        await func()

    def _on_start_timer(self) -> None:
        """Read the current states and start the calculation of the sun position."""
        self._run_task(self.check_actual_states(), "checkActualStates")
        self._run_task(self._resume_retractions(), "resumeRetractions")
        self._check_awning_alarms()
        self.host.schedule_job("calcPosTimer", "*/5 * * * *", self.sun_pos)

    async def _resume_retractions(self) -> None:
        """Make up for retractions that were requested but not sent before the integration ended."""
        rows = self.shutter_settings or []
        for row in enabled_awnings(rows):
            if (level := take_retraction(self.host, row)) is not None:
                name_device = device_name(row["shutterName"])
                await set_shutter_state(self.host, rows, row, level, name_device, "Retraction after the restart", reason=CATCH_UP)

    def _check_awning_alarms(self) -> None:
        if enabled_awnings(self.shutter_settings):
            self._run_task(check_awning_alarms(self.host, self.shutter_settings), "checkAwningAlarms")

    def on_drive_skipped(self, entity_id: str, value: Any, pending: tuple[int | float, Any] | None = None) -> None:
        """An awning could not travel, it is still at the given level. This is no manual drive.

        `pending` is a retraction (level and action) that has to be made up for after the next start.
        """
        for shutter in self.shutter_settings or []:
            if shutter["name"] == entity_id and is_awning(shutter):
                restore_after_skip(shutter, round_level(value, self.config["shutterStateRound"]))
                if pending is not None:
                    remember_retraction(self.host, shutter, *pending)
                self._run_task(publish_state(self.host, shutter), "publishState")

    async def _read_brightness_down(self) -> None:
        """Initialize the brightness state on start."""
        state = await self.host.get_foreign_state(self.config["lightsensorUpDown"])
        if state and truthy(state.val):
            self._update_brightness_down(state.val)

    def _update_brightness_down(self, value: Any) -> None:
        self.brightness_down = brightness_state(self.host, value, self.shutter_settings)
        self._log_brightness_down()

    def _log_brightness_down(self) -> None:
        self.log.debug(f"Brightness State Down is: {_stringify(self.brightness_down)}")

    # ++++++++++++++++++ is called if a subscribed state changes ++++++++++++++++++

    async def on_state_change(self, state_id: str, state: State | None) -> None:
        """Handle an event of a subscribed state."""
        if state is None:
            return
        host = self.host
        config = self.config
        val = state.val

        # own acknowledgement of a command: a button must not drive again, a switch needs no new calculation
        own_acknowledge = is_own_acknowledge(host, state)

        if config["HolidayDP"] and state_id == config["HolidayDP"]:
            self.log.debug(f"HolidayDP changed to: {js_str(val)}")
            await set_control_from_trigger(host, "Holiday", val)
        # the original checks id.includes(schoolfreeDP); entity ids need an exact match, otherwise
        # binary_sensor.school would also react to binary_sensor.school_2
        if config["schoolfreeDP"] and state_id == config["schoolfreeDP"]:
            self.log.debug(f"schoolfreeDP changed to: {js_str(val)}")
            await set_control_from_trigger(host, "schoolfree", val)

        control = f"{self.namespace}.control"
        if state_id == f"{control}.Holiday" and not (own_acknowledge and strict_eq(val, self.holiday_switch)):
            self.holiday_switch = val
            self.shutter_drive_calc()
        if state_id == f"{control}.schoolfree" and not (own_acknowledge and strict_eq(val, self.schoolfree_switch)):
            self.schoolfree_switch = val
            self.shutter_drive_calc()
        if state_id == f"{control}.Xmas" and not state.ack:
            # manual change of the christmas mode - valid until the christmas period starts or ends the next time
            xmas = to_bool(val)
            self.log.info(f"christmas mode switched {'on' if xmas else 'off'} manually")
            await host.set_state("control.Xmas", xmas, True)
        if state_id == f"{control}.autoLiving" and not (own_acknowledge and strict_eq(val, self.auto_living_str)):
            self.auto_living_str = val
            self.shutter_drive_calc()
        if state_id == f"{control}.autoSleep" and not (own_acknowledge and strict_eq(val, self.auto_sleep_str)):
            self.auto_sleep_str = val
            self.shutter_drive_calc()
        if state_id == f"{control}.autoChildren" and not (own_acknowledge and strict_eq(val, self.auto_children_str)):
            self.auto_children_str = val
            self.shutter_drive_calc()
        for area in self.own_tokens:
            if state_id == f"{control}.auto{area}" and not (own_acknowledge and strict_eq(val, self.auto_own[area])):
                self.auto_own[area] = val
                self.shutter_drive_calc()

        if config["publicHolidays"] is True:
            if state_id == f"{js_str(config['publicHolInstance'])}.heute.boolean":
                self.public_holiday_str = val
                self.shutter_drive_calc()
            if state_id == f"{js_str(config['publicHolInstance'])}.morgen.boolean":
                self.public_holiday_tomorrow_str = val
                self.shutter_drive_calc()
        if config["schoolfree"] is True:
            if state_id == f"{js_str(config['schoolfreeInstance'])}.info.today":
                self.schoolfree_str = val
                self.shutter_drive_calc()
            if state_id == f"{js_str(config['schoolfreeInstance'])}.info.tomorrow":
                self.schoolfree_tomorrow_str = val
                self.shutter_drive_calc()

        for area in self.area_tokens:
            if state_id == config[f"triggerAuto{area}"]:
                await set_control_from_trigger(host, f"auto{area}", val)
                self.log.debug(f"Auto {area} is: {js_str(val)}")

        if state_id == config["lightsensorUpDown"]:
            await self._on_brightness(val)

        # a refresh of an alarm state with the same value is no new alarm and no end of an alarm
        alarm_changed = is_alarm_state_changed(state)
        if not alarm_changed and state_id in [config[key] for key in ALARM_TYPES]:
            self.log.debug(f"Alarm state {state_id} refreshed without change ({js_str(val)}) - nothing to do")
        for alarm_type, text in ALARM_TYPES.items():
            if state_id == config[alarm_type] and alarm_changed:
                self.log.debug(f"Alarm {text} changed: {js_str(val)}")
                self._run_task(shutter_alarm(host, alarm_type, self.shutter_settings), "shutterAlarm")

        value_changed = state.ts == state.lc
        if state_id in self.res_trigger and value_changed:
            self.res_trigger_change = state_id
            self.log.debug(f"TriggerID changed: {state_id} | Value: {js_str(val)}")
            self._run_task(trigger_change(self.res_trigger_change, host, self.shutter_settings), "triggerChange")
        if value_changed:
            # the checks of the sun are up to 5 minutes apart
            await check_start_delays(host, self.shutter_settings, state_id)
        if state_id in self.res_sun_inside_temp and value_changed:
            self.log.debug(f"insidetemperature changed: {state_id} | Value: {js_str(val)}°C")
            self._run_sun_protect(state_id)
        if state_id in self.res_sun_outside_temp and value_changed and val is not None:
            self.log.debug(f"outsidetemperature changed: {state_id} | Value: {js_str(val)}°C")
            self._run_sun_protect(state_id)
        if (
            state_id in self.res_sun_light
            and value_changed
            and js_round((state.lc - self.last_light_sensor_value[state_id]) / 1000 / 60) > 2
        ):
            self.log.debug(f"Lightsensor changed: {state_id} | Value: {js_str(val)}lux")
            self._run_sun_protect(state_id)
            self.last_light_sensor_value[state_id] = state.lc
        if state_id in self.res_sun_condition and value_changed:
            self._run_sun_protect(state_id)
        if (state_id in self.res_conditions and value_changed) or state_id == f"{control}.pause" or (
            state_id.startswith(f"{self.namespace}.shutters.pause.")
        ):
            self._run_task(self._conditions_changed(), "conditionsChanged")
        if state_id in self.res_shutter_state:
            self._check_person(state_id, val)
        if state_id in self.res_shutter_state and value_changed:
            self._run_task(self._on_shutter_state(state_id), "shutterStateChange")

        if state_id == f"{self.namespace}.info.Azimut":
            self._run_task(sun_protect(host, self.elevation, self.azimuth, self.shutter_settings), "sunProtect")
        if state_id == f"{self.namespace}.info.Elevation":
            self._run_task(elevation_down(host, self.elevation, self.azimuth, self.shutter_settings), "elevationDown")

        button = next((name for name in control_buttons(config) if state_id == f"{control}.{name}"), None)
        if button and not own_acknowledge:
            self._run_task(button_action(host, button, self.shutter_settings), "buttonAction")

        await acknowledge_command(host, state_id, state)

    async def _conditions_changed(self) -> None:
        """A pause, the sleep or the lock of the closing has begun or ended."""
        host = self.host
        rows = self.shutter_settings or []
        no_pause: list[ShutterSettings] = []
        awake: list[ShutterSettings] = []
        unlocked: list[ShutterSettings] = []
        for row in rows:
            paused, asleep = await is_paused(host, row), await is_asleep(host, row)
            locked = await is_closing_locked(host, row)
            if paused and not row.paused:
                # drives that wait are void
                mark(row, PAUSE)
                cancel_sun_start(host, row)
            if row.paused and not paused:
                no_pause.append(row)
            if row.asleep and not asleep:
                awake.append(row)
            if row.locked and not locked:
                unlocked.append(row)
            row.paused, row.asleep, row.locked = paused, asleep, locked
        if not no_pause and not awake and not unlocked:
            return
        await sleep_ended(host, rows, [row for row in awake if is_enabled(row)])
        await lock_ended(host, rows, [row for row in unlocked if is_enabled(row)])
        await pause_ended(host, rows, [row for row in no_pause if is_enabled(row)])
        for row in no_pause:
            if row.return_after_pause and host.config["pauseCatchUp"] is True:
                self._run_task(return_from_window(host, rows, row), "returnFromWindow")
            row.return_after_pause = False
        self.request_save_current_states()
        await sun_protect(host, self.elevation, self.azimuth, rows)

    # ++++++++++++++++++ manual drives ++++++++++++++++++

    def on_person_drive(self, entity_id: str, level: float | None = None) -> None:
        """A person moves the shutter in the panel, `level` is the target. Called with the command.

        The device reports the movement later, but it counts from now on.
        """
        for row in self.shutter_settings or []:
            if row["name"] != entity_id:
                continue
            row.panel_drive = self.host.now_ms()
            row.person_target = level
            row.panel_done = False
            row.manual_pending = row.strayed = True
            self._person_decided(row)
            self._watch_rest(row, _LONGEST_TRAVEL)

    def _person_decided(self, row: ShutterSettings) -> None:
        """Whatever was decided before is void."""
        mark(row, PERSON)
        cancel_sun_start(self.host, row)
        row.stored_drive = None
        row.return_after_pause = False
        forget_decision(row)
        person_moved(row)

    def _check_person(self, entity_id: str, value: Any) -> None:
        """A shutter that moves away from its target was moved by somebody else.

        The check that sets the manual mode waits until the shutter has arrived, drives of the automatic that wait
        must not start before.
        """
        level = parse_float(value)
        if not is_finite(level):
            return
        for row in self.shutter_settings or []:
            if row["name"] != entity_id:
                continue
            last, row.last_level = row.last_level, level
            reported, row.last_report = row.last_report, self.host.now_ms()
            self._check_panel(row, last, level, reported)
            target = row.last_sent if self._travels(row) else parse_float(row["currentHeight"])
            if last is None or not is_finite(target) or abs(level - target) <= LEVEL_TOLERANCE:
                continue
            # Right after a command the shutter may still move the old way, and some devices report the new position
            # at once and the real ones afterwards
            turns = row.last_drive is not None and (
                reported is None or row.last_drive <= reported < row.last_drive + _TURNS_ROUND
                or self.host.now_ms() - row.last_drive < _TURNS_ROUND
            )
            # no travel of its own leads beyond the target
            beyond = (
                row.last_drive is not None and row.sent_at is not None
                and self.host.now_ms() - row.last_drive >= _TURNS_ROUND
                and (row.sent_at - target) * (level - target) < 0 and abs(level - target) > _MISSED_BY
            )
            if beyond or (not turns and abs(level - target) > abs(last - target)):
                mark(row, PERSON)
                cancel_sun_start(self.host, row)
                row.manual_pending = True
                row.strayed = True

    def _check_panel(self, row: ShutterSettings, last: float | None, level: float, reported: int | None) -> None:
        """The command in the panel is over: from now on the shutter moves because of something else."""
        if row.panel_drive is None:
            return
        now = self.host.now_ms()
        if (target := row.person_target) is None:
            # e.g. stopped: the reports until it stands still belong to the command
            over = reported is not None and reported >= row.panel_drive and now - reported >= STANDS_STILL
        else:
            away = last is not None and abs(level - target) > abs(last - target)
            there = abs(level - target) <= LEVEL_TOLERANCE
            # some devices report the target at once and the real positions afterwards
            begins = now - row.panel_drive < _TURNS_ROUND
            over = not there and not begins and (row.panel_done or away)
            row.panel_done = there or (row.panel_done and not begins)
        if over:
            row.panel_drive = row.person_target = None

    def _travels(self, row: ShutterSettings) -> bool:
        """The shutter can still be on its way to the level of the last command."""
        return row.last_drive is not None and self.host.now_ms() - row.last_drive < _LONGEST_TRAVEL

    def _moved_by_person(self, row: ShutterSettings) -> None:
        """The manual mode has begun, or the shutter was moved again."""
        row.own_travel = not row.strayed and self._travels(row)
        if row.own_travel:
            # a slow shutter that reports its positions gets here as well
            if self._is_at_target(row):
                row["manualSince"] = None
                self._stop_manual_timer(row)
            else:
                self._watch_rest(row)
            return
        self._person_decided(row)
        self._tell_host(row)
        if not is_enabled(row):
            return
        if manual_minutes(row) and row["currentAction"] == "Manu_Mode":
            row["manualSince"] = self.host.now_ms()
            self._start_manual_timer(row)

    def _tell_host(self, row: ShutterSettings) -> None:
        """Tell the host about a movement by a person, once and not for the ones in the panel."""
        now = self.host.now_ms()
        if row.panel_drive is not None and now - row.panel_drive < _LONGEST_TRAVEL:
            return
        last, row.person_moves = row.person_moves, now
        if last is None or now - last >= STANDS_STILL:
            self.host.on_person_moved(row)

    @staticmethod
    def _is_at_target(row: ShutterSettings) -> bool:
        """The shutter is where the last command sent it. Some devices stop a little beside it."""
        return (
            row.last_level is not None and row.last_sent is not None
            and abs(row.last_level - row.last_sent) <= _MISSED_BY
        )

    def _watch_rest(self, row: ShutterSettings, wait: float = STANDS_STILL) -> None:
        """Look again when the shutter has not reported a new position for this time (milliseconds)."""
        if row.rest_timer is not None:
            self.host.clear_timeout(row.rest_timer)

        def expired() -> None:
            row.rest_timer = None
            self._run_task(self._came_to_rest(row), "cameToRest")

        row.rest_timer = self.host.set_timeout(expired, wait)

    async def _came_to_rest(self, row: ShutterSettings) -> None:
        """The shutter stands still. Away from the target of the last command it was stopped by a person."""
        row.manual_pending = False
        if row.strayed or self._is_at_target(row) or row.last_level is None:
            return
        rest, row.rest_level = row.rest_level, row.last_level
        if row.last_reason == MANUAL_END and rest is not None and abs(rest - row.last_level) <= LEVEL_TOLERANCE:
            # it always ends there: without this the manual mode would begin and end for ever
            return
        row.strayed = True
        if row["currentAction"] == "Manu_Mode" or row["triggerAction"] == "Manu_Mode":
            self._moved_by_person(row)
        else:
            await self._on_shutter_state(row["name"])

    def _start_manual_timer(self, row: ShutterSettings, least: float = 0) -> None:
        """End the manual mode `manualEnd` minutes after the last manual drive."""
        self._stop_manual_timer(row)
        since = parse_float(row["manualSince"])
        if not is_enabled(row) or not manual_minutes(row) or not is_finite(since):
            return

        def expired() -> None:
            row.manual_timer = None
            self._run_task(self._end_manual_mode(row), "endManualMode")

        remaining = since + manual_minutes(row) * 60000 - self.host.now_ms()
        row.manual_timer = self.host.set_timeout(expired, max(remaining, least))

    def _stop_manual_timer(self, row: ShutterSettings) -> None:
        if row.manual_timer is not None:
            self.host.clear_timeout(row.manual_timer)
            row.manual_timer = None

    async def _end_manual_mode(self, row: ShutterSettings) -> None:
        if row["manualSince"] is None:
            return
        await manual_ended(self.host, self.shutter_settings, row)
        self.request_save_current_states()
        await sun_protect(self.host, self.elevation, self.azimuth, self.shutter_settings, only=row)

    def _run_sun_protect(self, sensor_id: str) -> None:
        self._run_task(
            sun_protect(self.host, self.elevation, self.azimuth, self.shutter_settings, sensor_id), "sunProtect"
        )

    def _run_brightness_sensor(self, val: Any) -> None:
        self._run_task(
            shutter_brightness_sensor(self.host, val, self.shutter_settings, self.brightness_down),
            "shutterBrightnessSensor",
        )

    async def _on_brightness(self, val: Any) -> None:
        """Handle a new value of the light sensor for opening and closing."""
        self._run_brightness_sensor(val)
        self.log.debug(f"Brightness sensor value: {js_str(val)}")

        if strict_eq(val, 0) and not is_brightness_down_for_all(self.brightness_down):
            # an incomplete time results in an invalid cron expression, nothing is scheduled then
            down_time = [*self.config["lightsensorDownTime"].split(":"), "undefined"]

            self.host.cancel_job("shutterDownBrightness")

            async def shutter_down_brightness() -> None:
                self._log_brightness_down()
                self.log.debug(f"Brightness sensor value: {js_str(val)}")
                self._run_brightness_sensor(val)

                await self.host.delay(10000)
                self._update_brightness_down(val)

            self.host.schedule_job(
                "shutterDownBrightness", f"{down_time[1]} {down_time[0]} * * *", shutter_down_brightness
            )
        elif to_number(val) > 0:
            self.host.cancel_job("shutterDownBrightness")

        await self.host.delay(10000)
        self._update_brightness_down(val)

    async def _on_shutter_state(self, shutter_id: str) -> None:
        """Check a new level of a shutter: automatic drive or moved manually."""
        host = self.host
        config = self.config
        log = self.log
        result = [d for d in self.shutter_settings if d["name"] == shutter_id]

        # the old admin stored the time as string ("0" = no waiting), the jsonConfig stores a number
        current_shutter_state_time = parse_float(config["currentShutterStateTime"])
        if config["currentShutterState"] is True and not is_nan(current_shutter_state_time):
            self.wait_time_4_state_check = current_shutter_state_time * 1000
        log.debug("#0 wait for shutter check started")
        await host.delay(self.wait_time_4_state_check)
        log.debug("#0 wait for shutter check end")

        for row in result:
            for s in range(len(self.shutter_settings)):
                shutter = self.shutter_settings[s]
                shutter_name = shutter["shutterName"]
                if shutter_name != row["shutterName"]:
                    continue

                name_device = device_name(shutter_name)
                state = await host.get_foreign_state(shutter["name"])
                has_value = state is not None and state.val is not None
                level = shutter_level(host, shutter, state.val) if state and has_value else math.nan
                if state and has_value and loose_eq(parse_float(state.val), shutter["oldHeight"]):
                    level = parse_float(state.val)
                if shutter.panel_drive is None or shutter.last_report is None or (
                    shutter.last_report >= shutter.panel_drive
                ):
                    shutter.manual_pending = False
                old_new = f"Old value = {js_str(shutter['oldHeight'])}% | New value = {js_str(level)}%"

                if has_value and not loose_eq(shutter["oldHeight"], level):
                    log.debug(
                        f"Shutter state changed: {shutter_name} old value = {js_str(shutter['oldHeight'])}%"
                        f" | new value = {js_str(level)}%"
                    )
                if has_value and not is_awning(shutter) and is_held(shutter) and not shutter.strayed and (
                    self._travels(shutter)
                ):
                    # on its way to the position of the alarm, the one before the alarm stays the one to return to
                    if not self._is_at_target(shutter):
                        self._watch_rest(shutter)
                elif has_value and shutter.catching_up and is_same_after_start(
                    shutter, level, parse_float(shutter["currentHeight"])
                ):
                    log.debug(f"{shutter_name} {old_new} | not moved since the last run")
                elif (
                    has_value
                    and not loose_eq(level, shutter["currentHeight"])
                    and (
                        not loose_eq(level, shutter["oldHeight"])
                        # turned round on its way
                        or (shutter.strayed and _uses_manual_mode(shutter))
                        or shutter.panel_drive is not None
                    )
                ):
                    note_protection(shutter)
                    if config["blockManuMode"] is True:
                        for height, action in (
                            ("heightUp", "up"),
                            ("heightDown", "down"),
                            ("heightDownSun", "sunProtect"),
                        ):
                            if level == parse_float(shutter[height]) and (
                                # several situations of a blind can have this position
                                not is_blind(shutter) or action == action_at(shutter, level, host.blind_tilt(shutter))
                            ):
                                shutter["currentAction"] = action
                                shutter["triggerAction"] = action
                                shutter["currentHeight"] = level
                                shutter["triggerHeight"] = shutter["currentHeight"]

                                log.debug(f"{shutter_name} {old_new} | automatic is active")
                                break
                        else:
                            shutter["currentAction"] = "Manu_Mode"
                            shutter["triggerAction"] = "Manu_Mode"
                            self._log_manual_drive(shutter, level, old_new)
                    else:
                        if (
                            not loose_eq(shutter["firstCompleteUp"], True)
                            and shutter["currentAction"] != "none"
                            and shutter["currentAction"] != "OpenInSunProtect"
                        ):
                            shutter["currentAction"] = "Manu_Mode"
                            shutter["triggerAction"] = "Manu_Mode"
                            log.debug(f"set Manu_Mode #1 {shutter_name}")
                        # Shutter is closed -> open manually to heightUp (should be 100% or 0%) before it has been
                        # opened automatically -> enable possibility to activate sunprotect height if required -->
                        # if sunprotect is required: shutter is set to sunProtect height
                        elif (
                            loose_eq(shutter["firstCompleteUp"], True)
                            and loose_eq(level, shutter["heightUp"])
                            and shutter["currentAction"] not in ("up", "triggered", "triggered_Tilted")
                        ):
                            shutter["currentHeight"] = level
                            shutter["triggerHeight"] = level
                            # reset mode. e.g. mode can be set to sunProtect later if window is closed
                            shutter["currentAction"] = "none"
                            shutter["triggerAction"] = "Manu_Mode"
                            shutter["firstCompleteUp"] = False
                            log.debug(f"Reset firstCompleteUp #1 for {shutter_name}")
                            log.debug(
                                f"{shutter_name} opened manually to {js_str(shutter['heightUp'])}% | {old_new}"
                                " | Possibility to activate sunprotect enabled"
                            )

                            await host.set_state(f"shutters.autoState.{name_device}", shutter["currentAction"], True)
                            await host.set_state(
                                f"shutters.autoLevel.{name_device}", parse_float(shutter["currentHeight"]), True
                            )
                        else:
                            shutter["currentAction"] = "Manu_Mode"
                            shutter["triggerAction"] = "Manu_Mode"
                            log.debug(f"set Manu_Mode #2 {shutter_name}")

                        self._log_manual_drive(shutter, level, old_new)
                    if shutter["currentAction"] != "Manu_Mode":
                        shutter.sun_return = None
                    self._moved_by_person(shutter)

                    log.debug(f"#1 shutterName: {shutter_name}")
                    log.debug(f"#1 shutterState: {js_str(level)}%")
                    log.debug(f"#1 currentAction: {shutter['currentAction']}")
                    log.debug(f"#1 triggerAction: {shutter['triggerAction']}")
                    log.debug(f"#1 currentHeight: {js_str(shutter['currentHeight'])}%")
                    log.debug(f"#1 oldHeight: {js_str(shutter['oldHeight'])}%")
                    check_state = "activated" if config["currentShutterState"] is True else "disabled"
                    log.debug(f"#1 currentShutterState: {check_state}")
                    log.debug(f"#1 currentShutterStateTime: {js_str(config['currentShutterStateTime'])} seconds")

                    await host.set_state(f"shutters.autoState.{name_device}", shutter["currentAction"], True)

                    await host.delay(2000)
                    self.shutter_settings = await shutter_state(shutter["name"], host, self.shutter_settings, False)
                elif has_value and strict_eq(level, shutter["currentHeight"]):
                    log.debug(f"{shutter_name} {old_new} | automatic is active")
                    await host.delay(2000)
                    self.shutter_settings = await shutter_state(shutter["name"], host, self.shutter_settings, False)

                # save old height
                await host.delay(2000)  # already waited wait_time_4_state_check
                self.request_save_current_states()

                # e.g. Shelly submits several positions and not only the last one (0% 1% ... 97% - 98% - 100%).
                # By this the value is set only after the final height state has been processed
                await host.delay(5000 + self.wait_time_4_state_check)

                shutter["oldHeight"] = shutter["currentHeight"]

                if shutter["firstCompleteUp"] is True:
                    shutter["firstCompleteUp"] = False
                    log.debug(f"Reset firstCompleteUp #2 for {shutter_name}")
                self.request_save_current_states()

                # an awning that was stopped and then went back, e.g. in an alarm: the second change was compared
                # with the height before the first one and ignored
                if is_awning(shutter):
                    state = await host.get_foreign_state(shutter["name"])
                    if (
                        state is not None
                        and is_finite(state.val)
                        and not loose_eq(shutter_level(host, shutter, state.val), shutter["currentHeight"])
                    ):
                        self._run_task(self._on_shutter_state(shutter_id), "shutterStateChange")

    def _log_manual_drive(self, shutter: ShutterSettings, level: int | float, old_new: str) -> None:
        self.log.debug(f"{shutter['shutterName']} drived manually to {js_str(level)}% | {old_new}")
        self.log.debug(
            f"{shutter['shutterName']} Updated trigger action to {shutter['triggerAction']}"
            " to prevent moving after window close"
        )

    # +++++++++++++++++++++++++ is called when adapter shuts down +++++++++++++++++++++++++

    async def on_unload(self) -> None:
        """Stop all timers and jobs and save the runtime states."""
        try:
            self.log.info("cleaned everything up...")
            self.host.clear_timeout(self._timer)
            self.host.clear_timeout(self._save_timer)
            self._save_timer = None
            clear_window_level_timers(self.host)
            for row in self.shutter_settings or []:
                self._stop_manual_timer(row)
                cancel_sun_start(self.host, row)
                self.host.clear_timeout(row.rest_timer)
            self.host.store_alive(self.host.now_ms())
            for name in [*JOB_NAMES, *(f"shutter{way}{area}" for area in self.own_tokens for way in ("Up", "Down"))]:
                self.host.cancel_job(name)

            # the runtime states are otherwise written only after the position check
            # (up to "currentShutterStateTime"); a restart in that time lost the last automatic action
            if self._states_loaded and self.shutter_settings:
                await self.host.set_state("shutters.currentStates", _stringify(self._build_current_states()), True)
        except Exception as err:  # noqa: BLE001 - an error must not block the unload, as in the original
            self.log.debug(f"unload: {err}")

    # ***** Check all shutter values and set default values if values are not available *****

    async def shutter_config_check(self) -> None:
        """Set the default values of missing (falsy) shutter settings."""
        num = 0

        if self.shutter_settings is None:
            return
        self.log.debug("shutter Config Check started")

        try:
            for s, shutter in enumerate(self.shutter_settings):
                if is_awning(shutter):
                    for key, value in AWNING_DEFAULTS.items():
                        if not truthy(shutter[key]):
                            shutter[key] = value
                for key, default in CONFIG_DEFAULTS:
                    if not truthy(shutter[key]):
                        shutter[key] = shutter["triggerDrive"] if default is None else default
                for key in CONFIG_FLAGS:
                    if shutter[key] is None:
                        shutter[key] = False

                if num == s:
                    self.log.debug("shutter Config Check successfully completed")
                else:
                    num += 1
        except Exception as err:  # noqa: BLE001 - as the original
            self.log.warning(f"It is not possible to check the shutter configuration: {err}")

    # +++++++++++++++++ per shutter brightness values of the light sensor (#832) +++++++++++++++++

    async def _migrate_brightness_values(self) -> None:
        """Give shutters of older configurations the global brightness values once.

        An empty value is kept: such a shutter uses the global value.
        """
        config = self.config
        events = config["events"]
        missing = count_missing_brightness_values(events)
        if not missing:
            return
        migrated = add_brightness_values(events, config["lightsensorDown"], config["lightsensorUp"])

        # the adapter goes on with the migrated values, the stored configuration is updated
        config["events"] = migrated
        self.log.info(
            f"Brightness values of the light sensor (down: {js_str(config['lightsensorDown'])} lux,"
            f" up: {js_str(config['lightsensorUp'])} lux) were taken over for {missing} shutter(s)"
            " - the configuration is saved, the instance restarts once"
        )
        try:
            # copies: the rows of the adapter get the runtime fields
            await self.host.update_config({"events": [ShutterSettings(row) for row in migrated]})
        except Exception as err:  # noqa: BLE001 - as the original
            self.log.warning(f"Cannot save the brightness values of the shutters: {err}")

    # +++++++++++++++++ save states on start and shutter change ++++++++++++++++++++++++++++

    async def save_current_states(self, on_start: bool) -> None:
        """Restore the runtime states on start, write them to shutters.currentStates otherwise."""
        if on_start:
            await self.shutter_config_check()

        current_states: dict[str, Any] = {}
        shutter_names: list[Any] = []

        state = await self.host.get_state("shutters.currentStates")
        if state and truthy(state.val):
            try:
                parsed = json.loads(str(state.val))
                current_states = parsed if isinstance(parsed, dict) else {}
            except ValueError:
                self.log.debug("settings cannot be read from the state")

        shutter_settings = self.shutter_settings or []
        for num, shutter in enumerate(shutter_settings, start=1):
            name_device = device_name(shutter["shutterName"])
            shutter_names.append(shutter["shutterName"])
            stored = current_states.get(name_device)

            if stored and not on_start:
                stored.clear()
                stored.update(self._runtime_state(shutter))
            elif stored and on_start:
                self.log.debug(f"{name_device}: save settings")
                for key in _runtime_fields(shutter):
                    shutter[key] = stored.get(key)
                shutter.stored_drive = stored.get("storedDrive")
                shutter.after_alarm = stored.get("afterAlarm")
                shutter.sun_return = stored.get("sunReturn")
                shutter.catching_up = self.config["catchUp"] is True and self.host.last_alive_ms() is not None
            elif on_start:
                self.log.debug(f"{name_device}: settings added")
                current_states[name_device] = self._runtime_state(shutter)

            if num == len(shutter_settings):
                if on_start:
                    for stored in list(current_states.values()):
                        if stored["shutterName"] not in shutter_names:
                            name = device_name(stored["shutterName"])
                            self.log.debug(f"{name}: settings deleted")
                            current_states.pop(name, None)
                await self.host.set_state("shutters.currentStates", _stringify(current_states), True)
                if on_start:
                    self._states_loaded = True

    def request_save_current_states(self) -> None:
        """Write shutters.currentStates at most once per second."""
        if self._save_timer:
            return

        def save() -> None:
            self._save_timer = None
            self._run_task(self.save_current_states(False), "saveCurrentStates")

        self._save_timer = self.host.set_timeout(save, 1000)

    @staticmethod
    def _runtime_state(shutter: ShutterSettings) -> dict[str, Any]:
        state = {"shutterName": shutter["shutterName"], **{key: shutter[key] for key in _runtime_fields(shutter)}}
        # only while a drive waits for the window or for the end of an alarm
        for key, value in (
            ("storedDrive", shutter.stored_drive), ("afterAlarm", shutter.after_alarm), ("sunReturn", shutter.sun_return)
        ):
            if value is not None:
                state[key] = value
        return state

    def _build_current_states(self) -> dict[str, dict[str, Any]]:
        """Runtime states of all shutters by device name, as stored in shutters.currentStates."""
        return {device_name(d["shutterName"]): self._runtime_state(d) for d in self.shutter_settings or []}

    # +++++++++++++++++ Check States of Trigger after start ++++++++++++++++++++++++++++

    async def check_states(self) -> None:
        """Set the switches without a value to False."""
        for name in control_switches(self.config):
            state = await self.host.get_state(f"control.{name}")
            if state and state.val is None:
                await self.host.set_state(f"control.{name}", False, True)

    # +++++++++++++++++ christmas period: info.Xmas and switch control.Xmas ++++++++++++++++++++++++++++

    async def sync_xmas_state(self) -> None:
        """Write info.Xmas (configured christmas period is active) and keep the switch control.Xmas in sync.

        The switch is only set when the period starts or ends (or when it has no value yet), so a manual
        change of control.Xmas stays valid until the next start or end of the period - also over a restart.
        """
        host = self.host
        try:
            in_period = await is_summer_time(host, self.config["XMasStart"] or "", self.config["XMasEnd"] or "")
            # a failed read must not be taken as "no value" - this would overwrite a manual change
            info_xmas = await host.get_state("info.Xmas")
            control_xmas = await host.get_state("control.Xmas")
        except Exception as err:  # noqa: BLE001 - as the original
            self.log.warning(f"christmas period cannot be checked: {err}")
            return

        period_changed = info_xmas is None or info_xmas.val is None or to_bool(info_xmas.val) != in_period
        period = "active" if in_period else "not active"

        try:
            if period_changed or control_xmas is None or control_xmas.val is None:
                self.log.info(f"christmas period {period} - christmas mode {'on' if in_period else 'off'}")
                await host.set_state("control.Xmas", in_period, True)
            else:
                self.log.debug(f"christmas period {period}, christmas mode: {js_str(control_xmas.val)}")
                # switched while the adapter was not running
                if not control_xmas.ack:
                    await host.set_state("control.Xmas", to_bool(control_xmas.val), True)
            # info.Xmas is the reference for the next check, so it is written last: if control.Xmas could
            # not be written, the change of the period is detected again at the next check
            if period_changed:
                await host.set_state("info.Xmas", in_period, True)
        except Exception as err:  # noqa: BLE001 - as the original
            self.log.warning(f"christmas states cannot be written: {err}")

    # +++++++++++++++++++ check all current States an changes +++++++++++++++++++++++++

    async def _foreign_value(self, state_id: str) -> Any:
        """Value of a foreign state or None."""
        state = await self.host.get_foreign_state(state_id)
        return state.val if state else None

    async def check_actual_states(self) -> None:
        """Read the switches and holidays, then calculate the drive times and create the states."""
        host = self.host
        config = self.config

        for name, attribute in (
            ("Holiday", "holiday_switch"),
            ("schoolfree", "schoolfree_switch"),
            ("autoLiving", "auto_living_str"),
            ("autoSleep", "auto_sleep_str"),
            ("autoChildren", "auto_children_str"),
        ):
            state = await host.get_state(f"control.{name}")
            if state and state.val is not None:
                setattr(self, attribute, state.val)
        for area in self.own_tokens:
            state = await host.get_state(f"control.auto{area}")
            if state and state.val is not None:
                self.auto_own[area] = state.val

        instance = config["publicHolInstance"]
        if config["publicHolidays"] is True and instance and instance != "none":
            if (val := await self._foreign_value(f"{instance}.heute.boolean")) is not None:
                self.public_holiday_str = val
            if (val := await self._foreign_value(f"{instance}.morgen.boolean")) is not None:
                self.public_holiday_tomorrow_str = val

        if config["schoolfree"] is True:
            instance = js_str(config["schoolfreeInstance"])
            if (val := await self._foreign_value(f"{instance}.info.today")) is not None:
                self.schoolfree_str = val
            if (val := await self._foreign_value(f"{instance}.info.tomorrow")) is not None:
                self.schoolfree_tomorrow_str = val

        for key, name in (("HolidayDP", "Holiday"), ("schoolfreeDP", "schoolfree")):
            if config[key]:
                self.log.debug(f"checking {key}")
                if (val := await self._foreign_value(config[key])) is not None:
                    self.log.debug(f"got {key}: {js_str(val)}")
                    await host.set_state(f"control.{name}", val, True)

        for channel in self.obj_auto:
            self.obj_auto[channel] = await host.get_state_objects(f"shutters.{channel}.*")

        await host.delay(1000)
        self.shutter_drive_calc()
        self._run_task(self.create_shutter(), "createShutter")
        self._run_task(self._restore_functions(), "restoreFunctions")

        # after the values were read above, so the acknowledgement does not start a calculation with missing values
        names = [device_name(d["shutterName"] or d["name"] or "") for d in self.shutter_settings or []]
        self._run_task(
            acknowledge_pending_commands(host, [name for name in names if name != ""]), "acknowledgePendingCommands"
        )

    async def _restore_functions(self) -> None:
        """Continue with pause, sleep and manual mode after the start and make up for missed drives."""
        host = self.host
        rows = self.shutter_settings or []
        for row in rows:
            row.paused, row.asleep = await is_paused(host, row), await is_asleep(host, row)
            row.locked = await is_closing_locked(host, row)
            state = await host.get_foreign_state(row["name"])
            if row.last_level is None and state is not None and is_finite(level := parse_float(state.val)):
                row.last_level = level
            forget_unused(row, needs_due(host, row))
            self._start_manual_timer(row, _START_MANUAL_END)
        if any(needs_due(host, row) for row in rows):
            try:
                await catch_up(host, rows, self._drive_times())
            finally:
                for row in rows:
                    row.catching_up = False
            for row in rows:
                if row["manualSince"] is not None and row.manual_timer is None:
                    self._start_manual_timer(row)
            self.request_save_current_states()
        for row in rows:
            if row.stored_drive is not None:
                self._run_task(return_from_window(host, rows, row), "returnFromWindow")

    def _drive_times(self) -> Times:
        """Times of today by typeUp and typeDown."""
        up = {"sunrise": self.sunrise_str, "goldenhour End": self.golden_hour_end}
        down = {"sunset": self.sunset_str, "goldenhour": self.golden_hour}
        autos = {
            "Living": self.auto_living_str,
            "Sleep": self.auto_sleep_str,
            "Children": self.auto_children_str,
            **self.auto_own,
        }
        for area, token in zip([*BASE_AREAS, *own_areas(self.config)], self.area_tokens, strict=True):
            up[area], down[area] = self.up_time[token], self.down_time[token]
            if autos[token] is True:
                up[f"{area}-auto"], down[f"{area}-auto"] = up[area], down[area]
        return Times(up, down)

    # ++++++++++++++++++ reset current Action in the night at 02:30 +++++++++++++++++++++++

    async def calc_timer(self) -> None:
        """Calculate the drive times of the day and reset the actions of all shutters."""
        host = self.host
        self.shutter_drive_calc()

        for shutter in self.shutter_settings or []:
            shutter_name = shutter["shutterName"]
            name_device = device_name(shutter_name)
            state = await host.get_foreign_state(shutter["name"])
            if state is None or state.val is None:
                continue

            # Reset Actions every night. An alarm does not end at this time
            held = (
                not is_awning(shutter)
                and is_held(shutter)
                and (
                    await active_shutter_alarm(host, shutter) is not None
                    or (loose_eq(shutter["enableAlarmFrost"], True) and loose_eq(await check_frost_alarm(host, shutter), True))
                )
            )
            if not held:
                for key in ("currentAction", "triggerAction"):
                    shutter[key] = after_reset(shutter, shutter[key])
            shutter["firstCompleteUp"] = True
            shutter["lastAutoAction"] = "none"
            if not held or shutter["alarmTriggerAction"] == "Manu_Mode":
                shutter["alarmTriggerAction"] = after_reset(shutter, shutter["alarmTriggerAction"])
            cancel_sun_start(host, shutter)

            await host.set_state(f"shutters.autoState.{name_device}", shutter["currentAction"], True)
            level = shutter_level(host, shutter, state.val)
            self.log.debug(f"{shutter_name} set currentHeight to {js_str(level)}%")

            shutter["currentHeight"] = level
            shutter["oldHeight"] = shutter["currentHeight"]

            await host.set_state(f"shutters.autoLevel.{name_device}", parse_float(shutter["currentHeight"]), True)

            if parse_float(shutter["heightDown"]) < parse_float(shutter["heightUp"]):
                self.log.debug(f"{shutter_name} level conversion is disabled!")
            elif parse_float(shutter["heightDown"]) > parse_float(shutter["heightUp"]):
                self.log.debug(f"{shutter_name} level conversion is enabled!")
            self.request_save_current_states()

    def _has_valid_coordinates(self) -> bool:
        """Return True if latitude and longitude are configured."""
        return is_valid_coordinate(self.config["latitude"], 90) and is_valid_coordinate(self.config["longitude"], 180)

    async def get_system_data(self) -> None:
        """Take the coordinates of the configuration or of the system and calculate the sun position."""
        config = self.config
        if self._has_valid_coordinates():
            # use numbers for SunCalc, also if the coordinates were entered with a decimal comma
            config["latitude"] = parse_coordinate(config["latitude"])
            config["longitude"] = parse_coordinate(config["longitude"])
        else:
            try:
                coordinates = await self.host.get_system_coordinates()

                if coordinates and is_valid_coordinate(coordinates[0], 90) and is_valid_coordinate(coordinates[1], 180):
                    config["latitude"], config["longitude"] = coordinates

                    self.log.debug(f"longitude: {js_str(config['longitude'])} | latitude: {js_str(config['latitude'])}")
                else:
                    self.log.error("system settings cannot be called up. Please check configuration!")
            except Exception:  # noqa: BLE001 - as the original
                self.log.warning("system settings cannot be called up. Please check configuration!")

        # The sun position is otherwise only calculated by the 5-minute job, so sensor changes right after a start
        # would be ignored. Only the values in memory are set here - the states and their drives follow with the job.
        if self._has_valid_coordinates():
            self._calc_sun_pos()

    # +++++++++++++++ calc the shutter time for all function ++++++++++++++++++

    def shutter_drive_calc(self) -> None:
        """Calculate the drive times of today and plan all jobs."""
        host = self.host
        config = self.config
        log = self.log
        log.debug("Travel times of the shutters are calculated")

        # areas without drive times have none to show, also not the ones of an earlier setting
        for area in self.area_tokens:
            if not has_times(config, area.lower()):
                self._set_info(f"upTime{area}", None)
                self._set_info(f"downTime{area}", None)

        if not self._has_valid_coordinates():
            log.warning("cannot calculate astrodata ... please check your config for latitude und longitude!!")
            return

        try:
            times = get_times(host.now(), to_number(config["latitude"]), to_number(config["longitude"]))
            log.debug("calculate astrodata ...")

            # a time that does not occur (polar day/night) is None and ends in the except below
            self.sunset_str = _hh_mm(times["sunset"])
            self.sunrise_str = _hh_mm(times["sunrise"])
            sunrise = times["sunrise"]
            self.day_str = sunrise.isoweekday() % 7 if sunrise else 0  # getDay(): Sunday = 0
            self.golden_hour = _hh_mm(times["goldenHour"])
            self.golden_hour_end = _hh_mm(times["goldenHourEnd"])
        except Exception:  # noqa: BLE001 - as the original
            log.warning("cannot calculate astrodata ... please check your config for latitude und longitude!!")
            # without astro times the travel times can not be calculated
            return

        log.debug(f"this.goldenHourEnd today: {self.golden_hour_end}")
        self._set_info("GoldenHourEnd", self.golden_hour_end)
        log.debug(f"this.goldenHour today: {self.golden_hour}")
        self._set_info("GoldenHour", self.golden_hour)

        log.debug(f"current day: {self.day_str}")
        log.debug(f"Sunrise today: {self.sunrise_str}")
        self._set_info("Sunrise", self.sunrise_str)
        log.debug(f"Sunset today: {self.sunset_str}")
        self._set_info("Sunset", self.sunset_str)

        self.sunrise_str = add_minutes(self.sunrise_str, config["astroDelayUp"])
        self.sunset_str = add_minutes(self.sunset_str, config["astroDelayDown"])
        self.golden_hour = add_minutes(self.golden_hour, config["astroDelayDown"])
        self.golden_hour_end = add_minutes(self.golden_hour_end, config["astroDelayUp"])

        log.debug(f"Starting up shutters GoldenHour area: {self.golden_hour_end}")
        log.debug(f"Shutdown shutters GoldenHour area: {self.golden_hour}")
        log.debug(f"Starting up shutters Sunrise area: {self.sunrise_str}")
        log.debug(f"Shutdown shutters Sunset area: {self.sunset_str}")

        rows = self.shutter_settings
        self._run_task(shutter_golden_hour(host, self.golden_hour_end, self.golden_hour, rows), "shutterGoldenHour")
        self._run_task(shutter_sunrise_sunset(host, self.sunrise_str, self.sunset_str, rows), "shutterSunriseSunset")

        for area in self.area_tokens:
            automatic = config[f"{area.lower()}Automatic"]
            if automatic == f"{area.lower()}SunriseSunset":
                self.astro_time_up[area] = self.sunrise_str
                self.astro_time_down[area] = self.sunset_str
            elif automatic == f"{area.lower()}GoldenHour":
                self.astro_time_up[area] = self.golden_hour_end
                self.astro_time_down[area] = self.golden_hour

        self._debug_cnt = 0  # shared by all areas: without a matching case the last number is logged again
        self._set_up_time("Living")
        self._set_up_time("Sleep")
        self._set_up_time("Children")
        self._set_down_time("Living")
        self._set_down_time("Children")
        self._set_down_time("Sleep")
        for area in self.own_tokens:
            self._set_up_time(area)
            self._set_down_time(area)
        self._delay_calc()

        # the area jobs get the delays as values - plan them only after _delay_calc()
        up, down = self.up_time, self.down_time
        living, sleep, children = self.auto_living_str, self.auto_sleep_str, self.auto_children_str
        if has_times(config, "living"):
            self._run_task(shutter_up_living(host, up["Living"], living, rows), "shutterUpLiving")
        if has_times(config, "sleep"):
            self._run_task(shutter_up_sleep(host, up["Sleep"], self.delay_up, sleep, rows), "shutterUpSleep")
        if has_times(config, "children"):
            self._run_task(
                shutter_up_children(host, up["Children"], self.delay_up_children, children, rows), "shutterUpChildren"
            )
        if has_times(config, "living"):
            self._run_task(shutter_down_living(host, down["Living"], living, rows), "shutterDownLiving")
        if has_times(config, "children"):
            self._run_task(
                shutter_down_children(host, down["Children"], self.delay_down_children, children, rows),
                "shutterDownChildren",
            )
        if has_times(config, "sleep"):
            self._run_task(shutter_down_sleep(host, down["Sleep"], self.delay_down, sleep, rows), "shutterDownSleep")
        self._run_task(shutter_down_late(host, rows), "shutterDownLate")
        shutter_up_brightness_latest(host, rows)
        self._run_task(shutter_down_complete(host, self.delay_down, rows), "shutterDownComplete")
        for area_id, area in zip(own_areas(config), self.own_tokens, strict=True):
            if not has_times(config, area_id):
                continue
            auto = self.auto_own[area]
            self._run_task(
                shutter_up_area(host, area_id, up[area], self.delay_up_own[area], auto, rows), f"shutterUp{area}"
            )
            self._run_task(
                shutter_down_area(host, area_id, down[area], self.delay_down_own[area], auto, rows),
                f"shutterDown{area}",
            )

    def _set_up_time(self, area: str) -> None:
        """Set the up time of an area.

        Without a matching case the time of the previous calculation is kept. The case 9 (astro time is equal
        to the earliest time) only exists for the living area on working days and for the own areas.
        """
        config = self.config
        if not has_times(config, area.lower()):
            return
        day = self.day_str
        schoolfree = config[f"schoolfree{area}Area"] is True
        weekend = (
            (day == 6 and config["satIsWeek"] is False)
            or day == 0
            or self.holiday_switch is True
            or (self.schoolfree_switch is True and schoolfree)
            or self.public_holiday_str is True
            or (self.schoolfree_str is True and schoolfree)
        )
        prefix = "WE" if weekend else "W"
        latest = config[f"{prefix}_shutterUp{area}Max"]

        if config[f"{area.lower()}Automatic"] == f"{area.lower()}Time":
            self.up_time[area] = latest
            self._debug_cnt = 1 if weekend else 2
        elif weekend or (0 < day < 6 and config["satIsWeek"] is False) or (day > 0 and config["satIsWeek"] is True):
            earliest = config[f"{prefix}_shutterUp{area}Min"]
            astro = self.astro_time_up.get(area)
            first = 10 if weekend else 4

            if self.is_later(astro, latest):
                self.up_time[area] = latest
                self._debug_cnt = first
            elif self.is_later(astro, earliest) and self.is_earlier(astro, latest):
                self.up_time[area] = astro
                self._debug_cnt = first + 1
            elif self.is_equal(earliest, latest):
                self.up_time[area] = latest
                self._debug_cnt = first + 2
            elif self.is_equal(astro, latest):
                self.up_time[area] = astro
                self._debug_cnt = first + 3
            elif self.is_earlier(astro, earliest):
                self.up_time[area] = earliest
                self._debug_cnt = first + 4
            elif (area in self.own_tokens or (area == "Living" and not weekend)) and self.is_equal(astro, earliest):
                self.up_time[area] = astro
                self._debug_cnt = 9

        self._set_info(f"upTime{area}", self.up_time[area])
        separator = ":" if area == "Living" else ""
        self.log.debug(
            f"Starting up shutters {area.lower()} area: {js_str(self.up_time[area])}"
            f" | debug{separator} {self._debug_cnt}"
        )

    def _set_down_time(self, area: str) -> None:
        """Set the down time of an area.

        The living area and the own areas compare the times as numbers, the sleep and children area as strings.
        """
        config = self.config
        if not has_times(config, area.lower()):
            return
        day = self.day_str
        schoolfree = config[f"schoolfree{area}Area"] is True
        weekend = (
            (day == 5 and config["satIsWeek"] is False)
            or day == 6
            or self.holiday_switch is True
            or (self.schoolfree_switch is True and schoolfree)
            or self.public_holiday_tomorrow_str is True
            or (self.schoolfree_tomorrow_str is True and schoolfree)
        )
        time_weekend = config[f"WE_shutterDown{area}"]
        time_week = config[f"W_shutterDown{area}"]

        if config[f"{area.lower()}Automatic"] == f"{area.lower()}Time":
            self.down_time[area] = time_weekend if weekend else time_week
            self._debug_cnt = 1 if weekend else 2
        else:
            earlier: Callable[[Any, Any], bool]
            later: Callable[[Any, Any], bool]
            equal: Callable[[Any, Any], bool]
            if area == "Living" or area in self.own_tokens:
                earlier, later, equal = self.is_earlier, self.is_later, self.is_equal
            else:
                earlier, later, equal = _less, lambda left, right: _less(right, left), strict_eq

            week = (day < 5 and config["satIsWeek"] is False) or (day < 6 and config["satIsWeek"] is True) or day == 0
            astro = self.astro_time_down.get(area)

            if weekend and earlier(time_weekend, astro):
                self.down_time[area] = time_weekend
                self._debug_cnt = 3
            elif weekend and later(time_weekend, astro):
                self.down_time[area] = astro
                self._debug_cnt = 4
            elif weekend and equal(time_weekend, astro):
                self.down_time[area] = astro
                self._debug_cnt = 5
            elif week and later(astro, time_week):
                self.down_time[area] = time_week
                self._debug_cnt = 6
            elif week and earlier(astro, time_week):
                self.down_time[area] = astro
                self._debug_cnt = 7
            elif week and equal(astro, time_week):
                self.down_time[area] = astro
                self._debug_cnt = 8

            # not before the earliest time, but the latest time wins
            earliest = config[f"{'WE' if weekend else 'W'}_shutterDown{area}Min"]
            latest = time_weekend if weekend else time_week
            if _is_time(earliest) and earliest != "" and _is_time(self.down_time[area]) and _is_time(latest):
                if self.is_earlier(self.down_time[area], earliest):
                    self.down_time[area] = latest if self.is_later(earliest, latest) else earliest

        self._set_info(f"downTime{area}", self.down_time[area])
        self.log.debug(
            f"Shutdown shutters {area.lower()} area: {js_str(self.down_time[area])} | debug {self._debug_cnt}"
        )

    # ++++++++++++++++++ Calc current Sun position all 5 Min ++++++++++++++++++++++

    def sun_pos(self) -> None:
        """Calculate the sun position and write the states."""
        self._check_awning_alarms()
        if self.config["catchUp"] is True:
            self.host.store_alive(self.host.now_ms())
            if self._states_loaded:
                # what was decided until then, e.g. during an alarm, must not get lost either
                self.request_save_current_states()
        if not self._calc_sun_pos():
            return

        self.log.debug(f"Sun Azimut: {js_str(self.azimuth)}°")
        self._set_info("Azimut", self.azimuth)
        self.log.debug(f"Sun Elevation: {js_str(self.elevation)}°")
        self._set_info("Elevation", self.elevation)

    def _calc_sun_pos(self) -> bool:
        """Calculate the current sun position without writing the states, False without coordinates."""
        config = self.config
        message = "cannot calculate astrodata ... please check your config for latitude und longitude!!"
        if not self._has_valid_coordinates():
            self.log.error(message)
            return False
        try:
            position = get_position(self.host.now(), to_number(config["latitude"]), to_number(config["longitude"]))
            self.log.debug("calculate astrodata ...")
        except Exception:  # noqa: BLE001 - as the original
            self.log.error(message)
            return False

        self.azimuth = norm(js_round(10 * position["azimuth"]) / 10)
        self.elevation = norm(js_round(10 * position["altitude"]) / 10)
        note_sun(self.host, self.elevation, self.azimuth)
        return True

    # +++++++++++++++++ calc the shutter delay +++++++++++++++++++

    def _delay_calc(self) -> None:
        """Count the shutters which drive before the shutters of the next area at the same time."""
        self.delay_up = 0
        self.delay_down = 0
        self.delay_up_children = 0
        self.delay_down_children = 0

        rows = self.shutter_settings
        if rows is None:
            return

        def count(key: str, area: str, auto: Any) -> int:
            if not has_times(self.config, area):
                return 0
            types = (area, f"{area}-auto") if auto is True else (area,)
            return sum(1 for d in rows if d[key] in types and is_enabled(d))

        if self.up_time["Living"] == self.up_time["Sleep"]:
            self.delay_up = count("typeUp", "living", self.auto_living_str)
        if self.up_time["Sleep"] == self.up_time["Children"]:
            self.delay_up_children = self.delay_up + count("typeUp", "sleep", self.auto_sleep_str)
        if self.down_time["Living"] == self.down_time["Sleep"]:
            self.delay_down = count("typeDown", "living", self.auto_living_str)
        if self.down_time["Sleep"] == self.down_time["Children"]:
            self.delay_down_children = self.delay_down + count("typeDown", "sleep", self.auto_sleep_str)
        # without drive times the sleep area is not between the two others
        if not has_times(self.config, "sleep"):
            if self.up_time["Living"] == self.up_time["Children"]:
                self.delay_up_children = count("typeUp", "living", self.auto_living_str)
            if self.down_time["Living"] == self.down_time["Children"]:
                self.delay_down_children = count("typeDown", "living", self.auto_living_str)

        # an own area waits for all areas before it that drive at the same time
        auto_values = [self.auto_living_str, self.auto_sleep_str, self.auto_children_str, *self.auto_own.values()]
        areas = list(zip([*BASE_AREAS, *own_areas(self.config)], self.area_tokens, auto_values, strict=True))
        for index, (_, area, _) in enumerate(areas[len(BASE_AREAS) :], start=len(BASE_AREAS)):
            for times, key, delays in (
                (self.up_time, "typeUp", self.delay_up_own),
                (self.down_time, "typeDown", self.delay_down_own),
            ):
                delays[area] = sum(
                    count(key, area_id, auto) for area_id, token, auto in areas[:index] if times[token] == times[area]
                )

    # +++++++++++++++++ create states for all new shutter in the config +++++++++++++++++++

    async def create_shutter(self) -> None:
        """Create the states of all shutters and remove the states of deleted shutters."""
        host = self.host
        result = self.shutter_settings
        if result is None:
            return

        for shutter in result:
            object_name = device_name(shutter["shutterName"] or shutter["name"] or "")
            if object_name == "":
                self.log.warning("shutter cannot created ... Please check in your config the shutter Name")
                continue

            name = shutter["shutterName"]
            switch = {"role": "switch.enable", "name": name, "type": "boolean", "read": True, "write": True}
            text = {"role": "text", "name": name, "type": "string", "read": True, "write": False}
            value = {
                "role": "value.blind",
                "name": name,
                "type": "number",
                "unit": "%",
                "read": True,
                "write": False,
            }
            try:
                for channel, common in (
                    ("autoUp", switch),
                    ("autoDown", switch),
                    ("autoSun", switch),
                    ("autoState", text),
                    ("autoLevel", value),
                ):
                    state_id = f"shutters.{channel}.{object_name}"
                    await host.create_state_object(state_id, dict(common))

                    if not await host.get_state(state_id):
                        initial: Any = True
                        if channel == "autoState":
                            initial = "none"
                        elif channel == "autoLevel":
                            height = shutter["currentHeight"]
                            initial = parse_float(height) if truthy(height) else 0
                        await host.set_state(state_id, initial, True)
                        self.log.debug(f"Create Object: {state_id}")
            except Exception as err:  # noqa: BLE001 - as the original
                self.log.warning(f"shutter cannot created! Please check your shutter config: {err}")
        self._run_task(self._detected_old_shutter(result), "detectedOldShutter")

    # +++++++++++++++++++++ delete all states of deleted shutters ++++++++++++++++++

    def _delete_shutter(self, state_id: str) -> None:
        self.log.info(f"DELETE: {self.namespace}.{state_id}")
        try:
            self.host.del_object(state_id)
        except Exception as err:  # noqa: BLE001 - as the original
            self.log.warning(f"shutter cannot deleted: {err}")

    async def _detected_old_shutter(self, result: list[ShutterSettings]) -> None:
        """Delete the states of shutters which are no longer configured (states found on start)."""
        for state_ids in self.obj_auto.values():
            for state_id in state_ids:
                # shutters.<channel>.<name>
                name = [*state_id.split("."), "", ""][2]
                if name not in [device_name(d["shutterName"]) for d in result]:
                    await self.host.delay(1000)
                    self._delete_shutter(state_id)

    # +++++++++++++++++++ comparison of times (hh:mm) ++++++++++++++++++++++

    def _compare_times(
        self, name: str, time_val: Any, time_limit: Any, matches: Callable[[tuple[Any, Any], tuple[Any, Any]], bool]
    ) -> bool:
        """Compare hours and minutes as numbers. Anything but two times is logged as error and False."""
        self.log.debug(f'check this.{name}: {js_str(time_val)} " " {js_str(time_limit)}')

        if not (_is_time(time_val) and _is_time(time_limit)):
            quote = "'" if name == "IsLater" else ""
            self.log.error(f'not a string {quote}{_type_of(time_val)} " " {_type_of(time_limit)}')
            return False
        value = time_val.split(":")
        limit = time_limit.split(":")
        if len(value) < 2 or len(limit) < 2:
            self.log.error(f'string does not contain: {time_val} " " {time_limit}')
            return False
        if matches((parse_int(value[0]), parse_int(value[1])), (parse_int(limit[0]), parse_int(limit[1]))):
            self.log.debug(f'yes, this.{name}: {time_val} " " {time_limit}')
            return True
        return False

    def is_later(self, time_val: Any, time_limit: Any) -> bool:
        """Return True if time_val is later than time_limit."""
        return self._compare_times(
            "IsLater", time_val, time_limit, lambda a, b: a[0] > b[0] or (a[0] == b[0] and a[1] > b[1])
        )

    def is_earlier(self, time_val: Any, time_limit: Any) -> bool:
        """Return True if time_val is earlier than time_limit."""
        return self._compare_times(
            "IsEarlier", time_val, time_limit, lambda a, b: a[0] < b[0] or (a[0] == b[0] and a[1] < b[1])
        )

    def is_equal(self, time_val: Any, time_limit: Any) -> bool:
        """Return True if both times are equal."""
        return self._compare_times("IsEqual", time_val, time_limit, lambda a, b: a[0] == b[0] and a[1] == b[1])
