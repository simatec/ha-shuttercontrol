"""Port of src/lib/shutterDownChildren.ts: scheduled down drive of the children area."""

from __future__ import annotations

from typing import Any

from .js import to_number
from .schedule import Closing, close_area, cron, drive_delay


async def shutter_down_children(
    adapter: Any,
    down_time: str | None,
    delay_down: float,
    auto: str | bool,
    shutter_settings: list[Any],
) -> None:
    """Schedule the down drive of the children area."""
    plan = Closing(
        auto_action="Down_ChildrenTime",
        text="Children down #26",
        text_free="Children down #27",
        stored="#28",
        alarm="Down children",
        delay=drive_delay(adapter, "driveDelayUpChildren"),
        stored_action="down",
    )
    drive_delay_living = drive_delay(adapter, "driveDelayUpLiving")
    time = adapter.config["W_shutterDownChildren"] if down_time is None else down_time

    adapter.cancel_job("shutterDownChildren")

    async def job() -> None:
        nonlocal delay_down
        # as in the original the delay is multiplied again on every run of the job
        delay_down = to_number(delay_down) * drive_delay_living

        await adapter.delay(delay_down)
        await close_area(adapter, shutter_settings, "children", auto, plan)

    adapter.schedule_job("shutterDownChildren", cron(time.split(":")), job)
