"""Check of the current level of a shutter (shutterState.ts)."""

from __future__ import annotations

from .host import Host
from .js import device_name, js_str, loose_eq, parse_float, to_number, truthy
from .level import shutter_level
from .types import ShutterSettings


async def shutter_state(
    shutter_id: str,
    adapter: Host,
    shutter_settings: list[ShutterSettings],
    check_time_delay: bool,
) -> list[ShutterSettings]:
    """Read the level of the given shutter after a waiting time and store it as current height.

    Every row with the same shutter name is updated. With `check_time_delay` the configured check
    time is used instead of 1 s.
    """
    check_time: int | float = 1000

    if loose_eq(adapter.config["currentShutterState"], True) and check_time_delay:
        state_time = adapter.config["currentShutterStateTime"]
        check_time = to_number(state_time) * 1000 if truthy(state_time) else 60000

    if shutter_settings is not None:
        result = [d for d in shutter_settings if d["name"] == shutter_id]

        await adapter.delay(check_time)
        for row in result:
            for shutter in shutter_settings:
                if shutter["shutterName"] != row["shutterName"]:
                    continue
                state = await adapter.get_foreign_state(shutter["name"])
                if state is None or state.val is None:
                    continue
                level = shutter_level(adapter, shutter, state.val)
                if loose_eq(shutter["currentHeight"], level):
                    continue

                shutter["currentHeight"] = level
                name_device = device_name(shutter["shutterName"])
                await adapter.set_state(
                    f"shutters.autoLevel.{name_device}", parse_float(shutter["currentHeight"]), True
                )
                adapter.log.debug(
                    f"save current height after State Check: {js_str(shutter['currentHeight'])}%"
                    f" from {shutter['shutterName']}"
                )

                if shutter["triggerAction"] == "Manu_Mode":
                    shutter["triggerHeight"] = shutter["currentHeight"]
                    shutter["alarmTriggerAction"] = "Manu_Mode"
                    shutter["alarmTriggerLevel"] = level
                    adapter.log.debug(
                        f"Shutter {shutter['shutterName']} was moved manually to:"
                        f" {js_str(shutter['currentHeight'])}% - prevent trigger from driving back"
                    )
    return shutter_settings
