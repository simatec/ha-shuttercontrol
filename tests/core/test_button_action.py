"""Port of test/lib/buttonAction.test.js."""

from __future__ import annotations

import pytest

from custom_components.shuttercontrol.core.button_action import button_action
from custom_components.shuttercontrol.core.types import ShutterSettings, State

from .fakes import FakeHost


def _host() -> FakeHost:
    config = {"shutterStateRound": 1, "driveDelayUpLiving": 0, "alarmFrost": ""}
    host = FakeHost(config, foreign=lambda state_id: State(host.level(state_id, 100), True))
    return host


def _shutter(name: str, type_up: str, type_down: str) -> ShutterSettings:
    return ShutterSettings(
        enabled=True, shutterName=name, name=name, typeUp=type_up, typeDown=type_down, triggerID="",
        heightUp="100", heightDown="0", heightDownSun="30", currentHeight=100, currentAction="up",
        triggerAction="up",
    )


@pytest.mark.parametrize("area", ["Living", "Sleep", "Children"])
@pytest.mark.parametrize("prefix", ["close", "sunProtect"])
async def test_area_buttons_use_the_down_area(area: str, prefix: str) -> None:
    kind = area.lower()
    other = "living" if kind == "sleep" else "sleep"
    host = _host()
    settings = [
        _shutter("downAuto", other, f"{kind}-auto"),
        _shutter("upAutoOnly", f"{kind}-auto", other),
        _shutter("down", other, kind),
    ]
    await button_action(host, f"{prefix}{area}", settings)
    assert sorted(entity for entity, _ in host.writes) == ["down", "downAuto"]


@pytest.mark.parametrize(
    ("button", "level", "value", "action"),
    [("openAll", 0, 100, "up"), ("closeAll", 100, 0, "down"), ("sunProtect", 100, 30, "manu_sunProtect"),
     ("autoAll", 55, 100, "up")],
)
async def test_buttons_drive_and_set_the_action(button: str, level: int, value: int, action: str) -> None:
    host = _host()
    host.foreign = lambda state_id: State(host.level(state_id, level), True)
    settings = [_shutter("s", "living", "living")]
    await button_action(host, button, settings)
    assert host.writes == [("s", value)]
    assert settings[0]["currentAction"] == action
    assert host.states["shutters.autoState.s"] == action
    assert host.states["shutters.autoLevel.s"] == value


@pytest.mark.parametrize(("level", "action"), [(30, "sunProtect"), (100, "up"), (0, "down")])
async def test_auto_all_keeps_a_known_position(level: int, action: str) -> None:
    host = _host()
    host.foreign = lambda state_id: State(level, True)
    settings = [_shutter("s", "living", "living")]
    await button_action(host, "autoAll", settings)
    assert host.writes == []
    assert settings[0]["currentAction"] == action


@pytest.mark.parametrize("fire_enabled", [True, False])
@pytest.mark.parametrize(
    ("button", "writes"),
    [("closeAll", []), ("closeLiving", []), ("closeArea1", []), ("sunProtect", []), ("sunProtectLiving", []),
     ("openAll", [("s", 100)]), ("openLiving", [("s", 100)])],
)
async def test_no_button_closes_during_a_fire_alarm(button: str, writes: list, fire_enabled: bool) -> None:
    host = _host()
    host.config.update({"alarmFire": "fire", "areas": [{"id": "area1", "name": "Office"}]})
    fire = [True]
    host.foreign = lambda state_id: State(fire[0] if state_id == "fire" else host.level(state_id, 50), True)
    row = _shutter("s", "living", "living")
    row["enableAlarmFire"] = fire_enabled
    await button_action(host, button, [row])
    assert host.writes == writes

    # after the alarm the buttons work again
    fire[0] = False
    host.writes.clear()
    await button_action(host, "closeAll", [row])
    assert host.writes == [("s", 0)]
