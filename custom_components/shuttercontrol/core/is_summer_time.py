"""Summer and christmas period (isSummerTime.ts)."""

from __future__ import annotations

from typing import Any

from .awning import is_awning
from .host import Host
from .js import is_nan, js_str, parse_float, parse_int, strict_eq, truthy
from .types import ShutterSettings


def _to_month_day(value: Any) -> int | None:
    """Convert a date of the configuration (dd.mm or dd.mm.) into month * 100 + day, None if invalid."""
    parts = js_str("" if value is None else value).split(".")
    if len(parts) < 2:
        return None
    day = parse_int(parts[0])
    month = parse_int(parts[1])
    if is_nan(day) or is_nan(month) or day < 1 or day > 31 or month < 1 or month > 12:
        return None
    return int(month * 100 + day)


async def is_summer_time(adapter: Host, start_date: Any, end_date: Any) -> bool:
    """Check whether today is within the given period (day.month), start and end day included.

    A period over the turn of the year (e.g. 01.12. - 06.01.) is supported.
    """
    ret = False
    try:
        adapter.log.debug(f"check in time {js_str(start_date)} {js_str(end_date)}")

        start = _to_month_day(start_date)
        end = _to_month_day(end_date)

        if start is not None and end is not None:
            now = adapter.now()
            today = now.month * 100 + now.day

            # start <= end: period within one year, otherwise over the turn of the year
            ret = start <= today <= end if start <= end else today >= start or today <= end

            if ret:
                adapter.log.debug("we are in period")
            else:
                adapter.log.debug(f"we are not in period {start_date} - {end_date}")
    except Exception as err:  # noqa: BLE001 - as the original
        adapter.log.error(f"exception catch in IsSummerTime [{err}]")
    return ret


async def check_in_summer_not_down(adapter: Host, shutter: ShutterSettings) -> Any:
    """Return the inSummerNotDown flag of the shutter during summer time, otherwise False."""
    in_summer_not_down: Any = False

    if is_awning(shutter):  # it would stay extended at night
        return False

    if await is_summer_time(adapter, adapter.config["SummerStart"], adapter.config["SummerEnd"]):
        in_summer_not_down = shutter["inSummerNotDown"]

        if truthy(in_summer_not_down):
            adapter.log.debug(f"{shutter['shutterName']} in summer time not down {js_str(in_summer_not_down)}")
        else:
            adapter.log.debug(f"{shutter['shutterName']} in summer time down {js_str(in_summer_not_down)}")
    return in_summer_not_down


def to_bool(val: Any) -> bool:
    """Convert a state value into a boolean ('true', '1', 1 and True are True)."""
    return val is True or val == "true" or strict_eq(val, 1) or val == "1"


async def is_xmas_active(adapter: Host) -> bool:
    """Check whether the christmas mode is active.

    The switch control.Xmas is used; without a value of the switch the configured period is used.
    """
    try:
        state = await adapter.get_state("control.Xmas")
        if state and state.val is not None:
            adapter.log.debug(f"xmas mode by control.Xmas: {js_str(state.val)}")
            return to_bool(state.val)
    except Exception as err:  # noqa: BLE001 - as the original
        adapter.log.debug(f"control.Xmas cannot be read: {err}")
    return await is_summer_time(adapter, adapter.config["XMasStart"] or "", adapter.config["XMasEnd"] or "")


async def get_xmas_level(adapter: Host, shutter: ShutterSettings) -> int | float:
    """Return the xmas level of the shutter during the xmas period or -1 when it is not to be used."""
    xmas_level: int | float = -1

    if is_awning(shutter):  # nothing to decorate, but it would be extended at night
        return xmas_level

    adapter.log.debug(f"check xmas for {shutter['shutterName']}")
    if to_bool(shutter["useXmasLevel"]) and await is_xmas_active(adapter):
        xmas_level = parse_float(shutter["XmasLevel"])
        adapter.log.debug(f"{shutter['shutterName']} in xmas time down {js_str(xmas_level)}")
    return xmas_level
