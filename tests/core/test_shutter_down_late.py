"""Port of test/lib/shutterDownLate.test.js."""

from __future__ import annotations

from custom_components.shuttercontrol.core.shutter_down_late import shutter_down_late
from custom_components.shuttercontrol.core.types import State

from .fakes import FakeHost, row

SHUTTER_ID = "cover.shutter"
WINDOW_ID = "binary_sensor.window"

BASE = {
    "enabled": True,
    "shutterName": "S1",
    "name": SHUTTER_ID,
    "LateDown": True,
    "heightUp": "100",
    "heightDown": "0",
    "triggerID": WINDOW_ID,
    "triggerState": "false",
    "triggerStateTilted": "none",
    "autoDrive": "off",
    "driveAfterClose": False,
    "useOpenWindowLevel": False,
    "enableAlarmFrost": False,
    "currentAction": "up",
    "currentHeight": 100,
    "triggerAction": "up",
    "triggerHeight": 100,
}


def _host(window: object = False) -> FakeHost:
    config = {
        "LateAllDown": True,
        "LateAllDownTime": "22:15",
        "driveDelayUpLiving": 0,
        "shutterStateRound": 1,
        "alarmWind1": "",
        "alarmWind2": "",
        "alarmRain": "",
        "alarmFrost": "",
        "alarmFire": "",
        "alarmFrostLevel": 80,
    }

    def foreign(state_id: str) -> State | None:
        if state_id == WINDOW_ID:
            return State(window, True)
        if state_id == SHUTTER_ID:
            return State(host.level(SHUTTER_ID, 100), True)
        return None

    host = FakeHost(config, foreign=foreign)
    return host


async def _run(host: FakeHost, settings: list) -> None:
    await shutter_down_late(host, settings)
    assert host.jobs["shutterDownLate"][0] == "15 22 * * *"
    await host.run_job("shutterDownLate")
    assert not host.errors


async def test_closes_the_shutter_when_the_window_is_closed() -> None:
    host, settings = _host(False), [row(BASE)]
    await _run(host, settings)
    assert host.written(SHUTTER_ID) == [0]
    assert settings[0]["lastAutoAction"] == "Down_Late"


async def test_closes_the_shutter_without_a_window_contact() -> None:
    host = _host()
    await _run(host, [row(BASE, triggerID="")])
    assert host.written(SHUTTER_ID) == [0]


async def test_lockout_protection_blocks_the_drive() -> None:
    host, settings = _host(True), [row(BASE)]
    await _run(host, settings)
    assert host.written(SHUTTER_ID) == []
    assert settings[0]["currentAction"] == "up"


async def test_remembers_the_drive_for_after_the_window_was_closed() -> None:
    host, settings = _host(True), [row(BASE, driveAfterClose=True)]
    await _run(host, settings)
    assert host.written(SHUTTER_ID) == []
    assert settings[0]["triggerHeight"] == 0
    assert settings[0]["triggerAction"] == "down"


async def test_closes_with_open_window_when_auto_drive_allows_down() -> None:
    host = _host(True)
    await _run(host, [row(BASE, autoDrive="onlyDown")])
    assert host.written(SHUTTER_ID) == [0]


async def test_closes_the_shutter_when_the_window_is_tilted() -> None:
    host = _host("tilted")
    await _run(host, [row(BASE, triggerStateTilted="tilted")])
    assert host.written(SHUTTER_ID) == [0]
