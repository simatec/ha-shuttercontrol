"""Port of test/lib/windowLevel.test.js."""

from __future__ import annotations

import asyncio
import time
from typing import Any

import pytest

from custom_components.shuttercontrol.core.types import ShutterSettings, State
from custom_components.shuttercontrol.core.window_level import (
    WindowDownLevel,
    clear_window_level_timers,
    drive_window_level,
    get_window_down_level,
)

from .fakes import FakeHost

SHUTTER_ID = "cover.shutter"
WINDOW_ID = "sensor.window"
WAITED = 0.15


def _host(window_values: tuple = ("true",), shutter_level: int = 0, shutter_ack: bool = True) -> FakeHost:
    reads = 0

    def foreign(state_id: str) -> State:
        nonlocal reads
        if state_id == WINDOW_ID:
            value = window_values[min(reads, len(window_values) - 1)]
            reads += 1
            return State(value, True)
        return State(host.level(SHUTTER_ID, shutter_level), shutter_ack)

    host = FakeHost({"shutterStateRound": 1, "currentShutterStateTime": 0.2}, foreign=foreign, real_timers=True)
    return host


def _settings(**overrides: Any) -> ShutterSettings:
    values: dict[str, Any] = {
        "shutterName": "test shutter",
        "name": SHUTTER_ID,
        "triggerID": WINDOW_ID,
        "triggerState": "false",
        "triggerStateTilted": "none",
        "useOpenWindowLevel": True,
        "triggerDrive": "30",
        "triggerDriveTildet": "15",
    }
    return ShutterSettings({**values, **overrides})


TILT = {"triggerState": "0", "triggerStateTilted": "1"}


@pytest.mark.parametrize(
    ("overrides", "value", "action", "expected"),
    [
        ({"useOpenWindowLevel": False}, "true", "down", None),
        ({"useOpenWindowLevel": None}, "true", "down", None),
        ({}, "true", "frost", None),
        ({"triggerID": ""}, "true", "down", None),
        ({}, "", "down", None),
        ({"triggerState": "none"}, "true", "down", None),
        ({}, "false", "down", None),
        ({}, "true", "down", (30, False)),
        (TILT, "2", "down", (30, False)),
        (TILT, "1", "down", (15, True)),
        (TILT, 1, "down", (15, True)),
        (TILT, 0, "down", None),
        ({}, True, "down", (30, False)),
        ({}, False, "down", None),
        ({"triggerDrive": "0"}, "true", "down", (0, False)),
        ({"triggerDrive": 45}, "true", "down", (45, False)),
        ({"triggerDrive": ""}, "true", "down", None),
        ({"triggerDrive": "abc"}, "true", "down", None),
        ({}, "true", "middle", (30, False)),
        ({}, "true", "Xmas", (30, False)),
    ],
)
def test_get_window_down_level(overrides: dict, value: Any, action: str, expected: tuple | None) -> None:
    result = get_window_down_level(_settings(**overrides), value, action)
    assert result == (None if expected is None else WindowDownLevel(*expected))


def test_get_window_down_level_without_settings() -> None:
    assert get_window_down_level(None, "true", "down") is None


async def _drive(host: FakeHost, settings: ShutterSettings, action: str = "down") -> None:
    await drive_window_level(host, [settings], settings, 0, action, "test_shutter")
    assert not host.errors


async def test_drives_to_the_ventilation_height() -> None:
    host, settings = _host(), _settings(oldHeight=100)
    start = time.monotonic()
    await _drive(host, settings)
    assert time.monotonic() - start >= WAITED
    assert host.writes == [(SHUTTER_ID, 30)]
    assert settings["currentHeight"] == 30
    assert settings["currentAction"] == "triggered"
    assert settings["oldHeight"] == 0
    assert host.timers_started >= 1


async def test_drives_to_the_tilted_height() -> None:
    host = _host(("1",))
    await _drive(host, _settings(**TILT))
    assert host.writes == [(SHUTTER_ID, 15)]


async def test_drives_after_the_fallback_time_when_never_confirmed() -> None:
    host = _host(shutter_ack=False)
    await _drive(host, _settings())
    assert host.writes == [(SHUTTER_ID, 30)]


@pytest.mark.parametrize(
    ("host_args", "overrides", "action"),
    [
        ({"window_values": ("false",)}, {}, "down"),
        ({}, {"useOpenWindowLevel": False}, "down"),
        ({}, {}, "frost"),
        ({}, {"triggerDrive": "0"}, "down"),
        ({"shutter_level": 30}, {}, "down"),
        ({"window_values": ("true", "false")}, {}, "down"),
    ],
)
async def test_does_not_drive(host_args: dict, overrides: dict, action: str) -> None:
    host = _host(**host_args)
    await _drive(host, _settings(**overrides), action)
    assert host.writes == []


async def test_does_not_drive_without_timers() -> None:
    host = _host()
    host.real_timers = False
    await _drive(host, _settings())
    assert host.writes == []


async def test_clear_stops_a_pending_drive_and_the_timer() -> None:
    host, settings = _host(), _settings()
    drive = asyncio.create_task(_drive(host, settings))
    while host.timers_started == 0:
        await asyncio.sleep(0.005)
    clear_window_level_timers(host)
    await drive
    assert host.timers_cleared >= 1
    assert host.writes == []
