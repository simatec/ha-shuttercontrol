"""Scheduled up drive of an own area. Not part of the original, it does the same as shutter_up_sleep.py."""

from __future__ import annotations

from typing import Any

from .areas import area_name, area_token
from .js import to_number
from .schedule import Opening, cron, drive_delay, open_area


async def shutter_up_area(
    adapter: Any,
    area: str,
    up_time: str | None,
    delay_up: float,
    auto: str | bool,
    shutter_settings: list[Any],
) -> None:
    """Schedule the up drive of an own area. delay_up: number of shutters that drive before."""
    token = area_token(area)
    name = area_name(adapter.config, token)
    job_name = f"shutterUp{token}"
    plan = Opening(
        auto_action=f"up_{token}Time",
        text=f"{name} up #21",
        text_free=f"{name} up #22",
        stored=("#23 ", "the window has been closed"),
        stored_there=("#24 ", f"is the value for {name} up"),
        alarm=f"{name} up",
        delay=drive_delay(adapter, f"driveDelayUp{token}"),
        no_go_delay=to_number(adapter.config["noGoTime"]) * 60000,
    )
    drive_delay_living = drive_delay(adapter, "driveDelayUpLiving")
    time = adapter.config[f"W_shutterUp{token}Max"] if up_time is None else up_time

    adapter.cancel_job(job_name)

    async def job() -> None:
        await adapter.delay(to_number(delay_up) * drive_delay_living)
        await open_area(adapter, shutter_settings, area, auto, plan)

    adapter.schedule_job(job_name, cron(time.split(":")), job)
