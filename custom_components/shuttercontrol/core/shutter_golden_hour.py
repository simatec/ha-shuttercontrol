"""Port of src/lib/shutterGoldenHour.ts: golden hour end (up) and golden hour (down) jobs."""

from __future__ import annotations

from typing import Any

from .js import is_enabled, truthy
from .schedule import Closing, Opening, announce, close_row, cron, drive_delay, for_each, open_row
from .types import ShutterSettings
from .waits import start_wait


async def shutter_golden_hour(
    adapter: Any, golden_hour_end: str, golden_hour: str, shutter_settings: list[Any]
) -> None:
    """Schedule the golden hour end (up) and golden hour (down) jobs."""
    delay = drive_delay(adapter, "driveDelayUpAstro")

    if truthy(golden_hour_end):
        opening = Opening(
            auto_action="GoldenHour_up",
            text="Goldenhour end #5",
            text_free="Goldenhour end #6",
            stored=("#7 ", "the window has been closed"),
            stored_there=("#8 ", "is the value for Goldenhour up"),
            alarm="Goldenhour up",
            delay=delay,
        )

        adapter.cancel_job("shutterUpGoldenHourEnd")

        async def job_up() -> None:
            if shutter_settings is None:
                return
            wait = start_wait()
            await announce(adapter, shutter_settings, "typeUp", ("goldenhour End",), opening=True)

            async def drive(row: ShutterSettings) -> None:
                await open_row(adapter, shutter_settings, row, opening, wait)

            selected = [row for row in shutter_settings if row["typeUp"] == "goldenhour End" and is_enabled(row)]
            await for_each(shutter_settings, selected, drive)

        adapter.schedule_job("shutterUpGoldenHourEnd", cron(golden_hour_end.split(":")), job_up)

    if truthy(golden_hour):
        closing = Closing(
            auto_action="GoldenHour_down",
            text="Goldenhour #8",
            text_free="Goldenhour #9",
            stored="#7",
            alarm="Goldenhour down",
            delay=delay,
        )

        adapter.cancel_job("shutterDownGoldenHour")

        async def job_down() -> None:
            if shutter_settings is None:
                return
            wait = start_wait()
            await announce(adapter, shutter_settings, "typeDown", ("goldenhour",), opening=False)

            async def drive(row: ShutterSettings) -> None:
                await close_row(adapter, shutter_settings, row, closing, wait)

            selected = [row for row in shutter_settings if row["typeDown"] == "goldenhour" and is_enabled(row)]
            await for_each(shutter_settings, selected, drive)

        adapter.schedule_job("shutterDownGoldenHour", cron(golden_hour.split(":")), job_down)
