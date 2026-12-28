"""Port of src/lib/shutterUpLiving.ts: scheduled up drive of the living area."""

from __future__ import annotations

from typing import Any

from .js import to_number
from .schedule import Opening, cron, drive_delay, open_area


async def shutter_up_living(
    adapter: Any,
    up_time: str | None,
    auto: str | bool,
    shutter_settings: list[Any],
) -> None:
    """Schedule the up drive of the living area."""
    plan = Opening(
        auto_action="up_LivingTime",
        text="Living up #13",
        text_free="Living up #13",
        stored=("#15 ", "the window has been closed"),
        stored_there=("#16 ", "is the value for living up"),
        alarm="Living up",
        delay=drive_delay(adapter, "driveDelayUpLiving"),
        no_go_delay=to_number(adapter.config["noGoTime"]) * 60000,
    )
    time = adapter.config["W_shutterUpLivingMax"] if up_time is None else up_time

    adapter.cancel_job("shutterUpLiving")

    async def job() -> None:
        await open_area(adapter, shutter_settings, "living", auto, plan)

    adapter.schedule_job("shutterUpLiving", cron(time.split(":")), job)
