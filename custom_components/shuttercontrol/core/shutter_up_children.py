"""Port of src/lib/shutterUpChildren.ts: scheduled up drive of the children area."""

from __future__ import annotations

from typing import Any

from .js import to_number
from .schedule import Opening, cron, drive_delay, open_area


async def shutter_up_children(
    adapter: Any,
    up_time: str | None,
    delay_up: float,
    auto: str | bool,
    shutter_settings: list[Any],
) -> None:
    """Schedule the up drive of the children area."""
    plan = Opening(
        auto_action="up_ChidrenTime",
        text="Children Up #21",
        text_free="Children Up #22",
        stored=("#23 ", "the window has been closed"),
        stored_there=("#24 ", "is the value for Children up"),
        alarm="Children up",
        delay=drive_delay(adapter, "driveDelayUpChildren"),
        no_go_delay=to_number(adapter.config["noGoTime"]) * 60000,
    )
    drive_delay_living = drive_delay(adapter, "driveDelayUpLiving")
    time = adapter.config["W_shutterUpChildrenMax"] if up_time is None else up_time

    adapter.cancel_job("shutterUpChildren")

    async def job() -> None:
        nonlocal delay_up
        # as in the original the delay is multiplied again on every run of the job
        delay_up = to_number(delay_up) * drive_delay_living

        await adapter.delay(delay_up)
        await open_area(adapter, shutter_settings, "children", auto, plan)

    adapter.schedule_job("shutterUpChildren", cron(time.split(":")), job)
