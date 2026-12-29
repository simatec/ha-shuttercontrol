"""Scheduled down drive of an own area. Not part of the original, it does the same as shutter_down_sleep.py."""

from __future__ import annotations

from typing import Any

from .areas import area_name, area_token
from .js import to_number
from .schedule import Closing, close_area, cron, drive_delay


async def shutter_down_area(
    adapter: Any,
    area: str,
    down_time: str | None,
    delay_down: float,
    auto: str | bool,
    shutter_settings: list[Any],
) -> None:
    """Schedule the down drive of an own area. delay_down: number of shutters that drive before."""
    token = area_token(area)
    name = area_name(adapter.config, token)
    job_name = f"shutterDown{token}"
    plan = Closing(
        auto_action=f"Down_{token}Time",
        text=f"{name} down #26",
        text_free=f"{name} down #27",
        stored="#28",
        alarm=f"Down {name}",
        delay=drive_delay(adapter, f"driveDelayUp{token}"),
        reset_there=True,
    )
    drive_delay_living = drive_delay(adapter, "driveDelayUpLiving")
    time = adapter.config[f"W_shutterDown{token}"] if down_time is None else down_time

    adapter.cancel_job(job_name)

    async def job() -> None:
        await adapter.delay(to_number(delay_down) * drive_delay_living)
        await close_area(adapter, shutter_settings, area, auto, plan)

    adapter.schedule_job(job_name, cron(time.split(":")), job)
