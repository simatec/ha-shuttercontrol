"""Smoke tests of the scheduled jobs: every job is planned, run once and drives the expected level."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pytest

from custom_components.shuttercontrol.core.elevation_down import elevation_down
from custom_components.shuttercontrol.core.shutter_down_children import shutter_down_children
from custom_components.shuttercontrol.core.shutter_down_complete import shutter_down_complete
from custom_components.shuttercontrol.core.shutter_down_living import shutter_down_living
from custom_components.shuttercontrol.core.shutter_down_sleep import shutter_down_sleep
from custom_components.shuttercontrol.core.shutter_golden_hour import shutter_golden_hour
from custom_components.shuttercontrol.core.shutter_sunrise_sunset import shutter_sunrise_sunset
from custom_components.shuttercontrol.core.shutter_up_children import shutter_up_children
from custom_components.shuttercontrol.core.shutter_up_sleep import shutter_up_sleep
from custom_components.shuttercontrol.core.types import ShutterSettings, State

from .fakes import TZ, FakeHost

CONFIG = {
    "shutterStateRound": 1,
    "driveDelayUpLiving": 2,
    "driveDelayUpSleep": 3,
    "driveDelayUpChildren": 4,
    "driveDelayUpAstro": 5,
    "noGoTime": 0,
    "betweenPositionTime": "19:00",
    "sunProtEndElevation": -90,
    "alarmWind1": "",
    "alarmWind2": "",
    "alarmRain": "",
    "alarmFrost": "",
    "alarmFire": "",
    "SummerStart": "",
    "SummerEnd": "",
}


def _host(level: int, hour: int = 20) -> FakeHost:
    host = FakeHost(
        CONFIG,
        states={"shutters.autoUp.": True, "shutters.autoDown.": True},
        now=datetime(2026, 1, 15, hour, 0, tzinfo=TZ),
    )
    host.foreign = lambda state_id: State(host.level(state_id, level), True) if state_id == "cover.a" else None
    return host


def _row(type_up: str, type_down: str, **overrides: Any) -> ShutterSettings:
    values: dict[str, Any] = {
        "enabled": True, "shutterName": "a b", "name": "cover.a", "typeUp": type_up, "typeDown": type_down,
        "triggerID": "", "triggerState": "none", "triggerStateTilted": "none", "autoDrive": "off",
        "heightUp": "100", "heightDown": "0", "heightDownSun": "30", "betweenPosition": True,
        "betweenPositionLevel": "50", "currentAction": "none", "elevation": "0",
    }
    return ShutterSettings({**values, **overrides})


@pytest.mark.parametrize("kind", ["sleep", "children"])
async def test_up_areas(kind: str) -> None:
    host, settings = _host(0), [_row(f"{kind}-auto", "manual-only")]
    plan = shutter_up_sleep if kind == "sleep" else shutter_up_children
    await plan(host, "07:30", 2, True, settings)
    job = f"shutterUp{kind.title()}"
    assert host.jobs[job][0] == "30 07 * * *"
    await host.run_job(job)
    assert host.writes == [("cover.a", 100)]
    assert settings[0]["currentAction"] == "up"
    assert host.delays[0] == 4000


@pytest.mark.parametrize(("hour", "level", "action"), [(18, 50, "middle"), (20, 0, "down")])
async def test_down_living(hour: int, level: int, action: str) -> None:
    host, settings = _host(100, hour), [_row("manual-only", "living")]
    await shutter_down_living(host, "20:00", True, settings)
    await host.run_job("shutterDownLiving")
    assert host.writes == [("cover.a", level)]
    assert settings[0]["currentAction"] == action
    assert host.states["shutters.autoState.a_b"] == action


@pytest.mark.parametrize("kind", ["sleep", "children"])
async def test_down_areas(kind: str) -> None:
    host, settings = _host(100), [_row("manual-only", kind)]
    plan = shutter_down_sleep if kind == "sleep" else shutter_down_children
    await plan(host, "20:00", 1, False, settings)
    job = f"shutterDown{kind.title()}"
    await host.run_job(job)
    assert host.writes == [("cover.a", 0)]


async def test_down_complete() -> None:
    host, settings = _host(50), [_row("manual-only", "living", currentAction="middle")]
    await shutter_down_complete(host, 0, settings)
    assert host.jobs["shutterDownComplete"][0] == "00 19 * * *"
    await host.run_job("shutterDownComplete")
    assert host.writes == [("cover.a", 0)]
    assert settings[0]["currentAction"] == "down"


@pytest.mark.parametrize(
    ("plan", "up_job", "down_job", "up_type", "down_type"),
    [
        (shutter_golden_hour, "shutterUpGoldenHourEnd", "shutterDownGoldenHour", "goldenhour End", "goldenhour"),
        (shutter_sunrise_sunset, "shutterUpSunrise", "shutterDownSunset", "sunrise", "sunset"),
    ],
)
async def test_astro_jobs(plan: Any, up_job: str, down_job: str, up_type: str, down_type: str) -> None:
    host, settings = _host(0), [_row(up_type, down_type)]
    await plan(host, "08:15", "16:45", settings)
    await host.run_job(up_job)
    assert host.writes == [("cover.a", 100)]
    await host.run_job(down_job)
    assert host.writes == [("cover.a", 100), ("cover.a", 0)]
    assert settings[0]["currentAction"] == "down"


async def test_elevation_down() -> None:
    host, settings = _host(100), [_row("manual-only", "elevation")]
    await elevation_down(host, -0.5, 200, settings)
    await host.settle()
    assert host.writes == [("cover.a", 0)]
    assert settings[0]["lastAutoAction"] == "Elevation_down"
    assert host.timers_started == 1


async def test_golden_hour_end_during_an_alarm_is_saved() -> None:
    host, settings = _host(0), [_row("goldenhour End", "off", enableAlarmRain=True)]
    host.config["alarmRain"] = "rain"
    host.foreign = lambda state_id: State(True if state_id == "rain" else host.level(state_id, 0), True)
    await shutter_golden_hour(host, "08:15", "16:45", settings)
    await host.run_job("shutterUpGoldenHourEnd")
    assert host.writes == []
    # position after the alarm
    assert (settings[0]["alarmTriggerLevel"], settings[0]["alarmTriggerAction"]) == (100, "up")


@pytest.mark.parametrize(("frost_enabled", "level", "action"), [(True, 80, "frost"), (False, 20, "Xmas")])
@pytest.mark.parametrize(
    ("plan", "job", "down_type"),
    [(shutter_golden_hour, "shutterDownGoldenHour", "goldenhour"),
     (shutter_sunrise_sunset, "shutterDownSunset", "sunset")],
)
async def test_frost_position_at_christmas(
    plan: Any, job: str, down_type: str, frost_enabled: bool, level: int, action: str
) -> None:
    host = _host(100)
    settings = [_row("off", down_type, enableAlarmFrost=frost_enabled, useXmasLevel=True, XmasLevel="20")]
    host.config.update({"alarmFrost": "frost", "alarmFrostLevel": "80"})
    host.states["control.Xmas"] = True
    host.foreign = lambda state_id: State(True if state_id == "frost" else host.level(state_id, 100), True)
    await plan(host, "08:15", "16:45", settings)
    await host.run_job(job)
    assert host.writes == [("cover.a", level)]
    assert settings[0]["currentAction"] == action
    assert (settings[0]["alarmTriggerLevel"], settings[0]["alarmTriggerAction"]) == (20, "Xmas")
