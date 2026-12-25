"""Tests of the reaction to a window trigger."""

from __future__ import annotations

from typing import Any

import pytest

from custom_components.shuttercontrol.core.trigger_change import trigger_change
from custom_components.shuttercontrol.core.types import ShutterSettings, State

from .fakes import FakeHost

WINDOW = "binary_sensor.window"


def _setup(window: object, level: int, **overrides: Any) -> tuple[FakeHost, list[ShutterSettings]]:
    host = FakeHost(
        {"shutterStateRound": 1, "currentShutterState": False},
        states={"shutters.autoUp.": True, "shutters.autoDown.": True},
    )
    host.foreign = lambda state_id: State(
        window if state_id == WINDOW else host.level("cover.a", level), True
    )
    values: dict[str, Any] = {
        "enabled": True, "shutterName": "a", "name": "cover.a", "triggerID": WINDOW, "triggerState": "false",
        "triggerStateTilted": "tilted", "triggerDrive": "50", "triggerDriveTildet": "20", "triggerChange": "upDown",
        "heightUp": "100", "heightDown": "0", "currentHeight": 0, "currentAction": "down",
    }
    return host, [ShutterSettings({**values, **overrides})]


@pytest.mark.parametrize(("window", "level"), [(True, 50), ("tilted", 20)])
async def test_opens_to_the_trigger_height_and_saves_the_position(window: object, level: int) -> None:
    host, settings = _setup(window, 0)
    await trigger_change(WINDOW, host, settings)
    assert host.writes == [("cover.a", level)]
    assert settings[0]["currentAction"] == "triggered"
    assert settings[0]["triggerHeight"] == 0
    assert settings[0]["triggerAction"] == "down"
    assert host.delays == [10, 1000]


async def test_closed_window_drives_back() -> None:
    host, settings = _setup(False, 50, currentAction="triggered", currentHeight=50, triggerHeight=0,
                            triggerAction="down", trigDelyDown="2")
    await trigger_change(WINDOW, host, settings)
    assert host.writes == [("cover.a", 0)]
    assert settings[0]["currentAction"] == "down"
    assert host.delays == [2000, 1000]


async def test_drive_after_close_without_trigger_drive() -> None:
    host, settings = _setup(False, 100, triggerChange="off", driveAfterClose=True, triggerHeight=30,
                            triggerAction="sunProtect")
    await trigger_change(WINDOW, host, settings)
    assert host.writes == [("cover.a", 30)]
    assert settings[0]["currentAction"] == "sunProtect"
