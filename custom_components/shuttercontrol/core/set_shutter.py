"""Drive command and state update of a shutter (setShutter.ts)."""

from __future__ import annotations

from typing import Any
from weakref import WeakKeyDictionary

from .host import Host
from .js import is_finite, js_str, parse_float
from .types import ShutterSettings

# number of drive commands sent - lets callers see whether a shutter was really driven
_drive_count: WeakKeyDictionary[Host, int] = WeakKeyDictionary()


def get_drive_count(adapter: Host) -> int:
    """Return the number of drive commands sent since the start of this instance.

    Callers compare two values to find out whether a shutter was driven in between.
    """
    return _drive_count.get(adapter, 0)


async def set_shutter_state(
    adapter: Host,
    shutter_settings: list[ShutterSettings],
    current_shutter_settings: ShutterSettings,
    shutter_height: Any,
    name_device: str,
    log_info: str,
) -> None:
    """Send the target level to the shutter and store the auto level and auto state."""
    shutter_name = current_shutter_settings["shutterName"]

    # never send an invalid level (NaN, undefined, empty) to the shutter
    if not is_finite(parse_float(shutter_height)):
        adapter.log.warning(
            f'{log_info} {shutter_name}: invalid target level "{js_str(shutter_height)}" - nothing sent'
        )
        return

    adapter.log.info(f"{log_info} Set ID: {shutter_name} value: {js_str(shutter_height)}%")

    _drive_count[adapter] = _drive_count.get(adapter, 0) + 1
    try:
        await adapter.set_foreign_state(current_shutter_settings["name"], shutter_height, False)
    except Exception as err:  # noqa: BLE001 - as the original
        adapter.log.warning(f"The value for {shutter_name} could not be set: {err}")

    await set_shutter_info(adapter, shutter_settings, current_shutter_settings, name_device)


async def set_shutter_info(
    adapter: Host,
    shutter_settings: list[ShutterSettings],
    current_shutter_settings: ShutterSettings,
    name_device: str,
) -> None:
    """Store the auto level and auto state of the shutter."""
    try:
        await adapter.set_state(
            f"shutters.autoLevel.{name_device}", parse_float(current_shutter_settings["currentHeight"]), True
        )
        await adapter.set_state(f"shutters.autoState.{name_device}", current_shutter_settings["currentAction"], True)
    except Exception as err:  # noqa: BLE001 - as the original
        adapter.log.warning(f"autoState and/or Level for Shutter {name_device} could not be set: {err}")
