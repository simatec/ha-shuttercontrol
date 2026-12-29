"""Port of src/lib/shutterDownLiving.ts: scheduled down drive of the living area."""

from __future__ import annotations

from typing import Any

from .schedule import Closing, close_area, cron, drive_delay


async def shutter_down_living(
    adapter: Any,
    down_time: str | None,
    auto: str | bool,
    shutter_settings: list[Any],
) -> None:
    """Schedule the down drive of the living area."""
    plan = Closing(
        auto_action="Down_LivingTime",
        text="Living down #17",
        text_free="Living down #18",
        stored="#19",
        alarm="Down living",
        delay=drive_delay(adapter, "driveDelayUpLiving"),
    )
    time = adapter.config["W_shutterDownLiving"] if down_time is None else down_time

    adapter.cancel_job("shutterDownLiving")

    async def job() -> None:
        await close_area(adapter, shutter_settings, "living", auto, plan)

    adapter.schedule_job("shutterDownLiving", cron(time.split(":")), job)
