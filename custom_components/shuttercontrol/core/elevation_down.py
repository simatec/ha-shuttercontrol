"""Port of src/lib/elevationDown.ts: close shutters when the sun elevation falls below their value."""

from __future__ import annotations

from typing import Any

from .due import note_due
from .js import device_name, is_enabled, parse_float, to_number
from .reasons import ELEVATION
from .schedule import Closing, close_row, drive_delay, for_each
from .sun_protect import sun_protect
from .types import ShutterSettings
from .waits import start_wait


async def elevation_down(
    adapter: Any, elevation: float, azimuth: float, shutter_settings: list[Any]
) -> list[Any] | None:
    """Close the shutters of type elevation."""
    if shutter_settings is None:
        return None
    plan = Closing(
        auto_action="Elevation_down",
        text="Elevation Down #3",
        text_free="Elevation Down #4",
        stored="#5",
        alarm="Elevation down",
        delay=drive_delay(adapter, "driveDelayUpAstro"),
        reason=ELEVATION,
        blocked="Elevation down not moving now due to active alarm",
    )
    wait = start_wait()

    async def drive(row: ShutterSettings) -> None:
        limit = to_number(row["elevation"])
        if not (limit - 1 <= to_number(elevation) <= limit and to_number(azimuth) > 180):
            return
        if row["currentAction"] != "down":
            await close_row(adapter, shutter_settings, row, plan, wait)
            return
        # already closed, but from now on this is what the schedule wants
        switch = await adapter.get_state(f"shutters.autoDown.{device_name(row['shutterName'])}")
        if switch is not None and switch.val is True:
            note_due(adapter, row, "down", parse_float(row["heightDown"]), None)

    selected = [row for row in shutter_settings if row["typeDown"] == "elevation" and is_enabled(row)]
    await for_each(shutter_settings, selected, drive)

    def _after_drive() -> None:
        if to_number(elevation) <= to_number(adapter.config["sunProtEndElevation"]):
            adapter.create_task(sun_protect(adapter, elevation, azimuth, shutter_settings), "sunProtect")

    adapter.set_timeout(_after_drive, 120000)
    return shutter_settings
