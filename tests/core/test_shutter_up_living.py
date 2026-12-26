"""Port of test/lib/shutterUpLiving.test.js."""

from __future__ import annotations

from custom_components.shuttercontrol.core.shutter_up_living import shutter_up_living
from custom_components.shuttercontrol.core.types import State

from .fakes import FakeHost, row

SHUTTER_ID = "cover.shutter"
WINDOW_ID = "binary_sensor.window"

BASE = {
    "enabled": True,
    "shutterName": "S1",
    "name": SHUTTER_ID,
    "typeUp": "living",
    "heightUp": "100",
    "heightDown": "0",
    "heightDownSun": "30",
    "triggerID": WINDOW_ID,
    "triggerState": "false",
    "triggerStateTilted": "none",
    "autoDrive": "off",
    "driveAfterClose": True,
    "currentAction": "down",
    "currentHeight": 0,
    "triggerAction": "down",
    "triggerHeight": 0,
}


def _host(level: int) -> FakeHost:
    config = {
        "driveDelayUpLiving": 0,
        "noGoTime": 0,
        "shutterStateRound": 1,
        "W_shutterUpLivingMax": "07:00",
        "alarmWind1": "",
        "alarmWind2": "",
        "alarmRain": "",
        "alarmFrost": "",
        "alarmFire": "",
    }

    def foreign(state_id: str) -> State | None:
        if state_id == WINDOW_ID:
            return State(True, True)
        if state_id == SHUTTER_ID:
            return State(level, True, lc=0)
        return None

    return FakeHost(config, states={"shutters.autoUp.": True}, foreign=foreign)


async def _run(host: FakeHost, settings: list) -> None:
    await shutter_up_living(host, "07:00", False, settings)
    assert host.jobs["shutterUpLiving"][0] == "00 07 * * *"
    await host.run_job("shutterUpLiving")


async def test_remembers_the_up_drive_when_the_shutter_is_closed() -> None:
    host, settings = _host(0), [row(BASE)]
    await _run(host, settings)
    assert host.writes == []
    assert any("#15 Will open" in message for message in host.infos)
    assert settings[0]["triggerHeight"] == 100
    assert settings[0]["triggerAction"] == "up"


async def test_recognises_a_shutter_already_at_the_up_level() -> None:
    host = _host(100)
    await _run(host, [row(BASE, currentAction="up", currentHeight=100)])
    assert host.writes == []
    assert any("#16 Will open" in message for message in host.infos)
    assert not any("#15 Will open" in message for message in host.infos)
