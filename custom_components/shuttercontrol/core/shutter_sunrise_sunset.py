"""Port of src/lib/shutterSunriseSunset.ts: sunrise (up) and sunset (down) jobs."""

from __future__ import annotations

from typing import Any

from .js import is_enabled, truthy
from .schedule import Closing, Opening, announce, close_row, cron, drive_delay, for_each, open_row
from .types import ShutterSettings
from .waits import start_wait


async def shutter_sunrise_sunset(
    adapter: Any, sunrise_str: str, sunset_str: str, shutter_settings: list[Any]
) -> None:
    """Schedule the sunrise (up) and sunset (down) jobs."""
    delay = drive_delay(adapter, "driveDelayUpAstro")

    if truthy(sunrise_str):
        opening = Opening(
            auto_action="Sunrise_up",
            text="Sunrise #9",
            text_free="Sunrise #10",
            stored=("#11 ", "the window has been closed"),
            stored_there=("#22 ", "is the value for Sunrise up"),
            alarm="Sunrise/Sunset up",
            delay=delay,
        )

        adapter.cancel_job("shutterUpSunrise")

        async def job_up() -> None:
            if shutter_settings is None:
                return
            wait = start_wait()
            await announce(adapter, shutter_settings, "typeUp", ("sunrise",), opening=True)

            async def drive(row: ShutterSettings) -> None:
                await open_row(adapter, shutter_settings, row, opening, wait)

            selected = [row for row in shutter_settings if row["typeUp"] == "sunrise" and is_enabled(row)]
            await for_each(shutter_settings, selected, drive)

        adapter.schedule_job("shutterUpSunrise", cron(sunrise_str.split(":")), job_up)

    if truthy(sunset_str):
        closing = Closing(
            auto_action="Sunset_down",
            text="Sunset #12",
            text_free="Sunset #12",
            stored="#14",
            alarm="Sunrise/Sunset down",
            delay=delay,
        )

        adapter.cancel_job("shutterDownSunset")

        async def job_down() -> None:
            if shutter_settings is None:
                return
            wait = start_wait()
            await announce(adapter, shutter_settings, "typeDown", ("sunset",), opening=False)

            async def drive(row: ShutterSettings) -> None:
                await close_row(adapter, shutter_settings, row, closing, wait)

            selected = [row for row in shutter_settings if row["typeDown"] == "sunset" and is_enabled(row)]
            await for_each(shutter_settings, selected, drive)

        adapter.schedule_job("shutterDownSunset", cron(sunset_str.split(":")), job_down)
