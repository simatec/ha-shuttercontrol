"""Areas without drive times ("SunProtect"): their shutters are grouped, the schedule does not drive them."""

from __future__ import annotations

from typing import Any

import pytest

from custom_components.shuttercontrol.const import DEFAULT_AREA
from custom_components.shuttercontrol.core.areas import area_of, expand_areas, has_times

from .virtual import Day, day, move, press, put, restart, shutter

SUN = {"type": "only direction", "direction": "180", "directionRange": "50", "heightDownSun": "30"}
AWNING = {**SUN, "deviceType": "awning", "awningRetracted": "0", "heightUp": "100", "heightDownSun": "60"}
AREAS = ["area1", "living"]
SUN_REASONS = {"sun_protection_start", "sun_protection_end"}


def config(area: str, **settings: Any) -> dict[str, Any]:
    """The area (own or base) only does the sun protection."""
    result: dict[str, Any] = {"driveDelayUpLiving": 2, **settings}
    if area == "area1":
        result["areas"] = [{**DEFAULT_AREA, "id": "area1", "name": "Terrace", "automatic": "SunProtect"}]
        expand_areas(result)
    else:
        result[f"{area}Automatic"] = f"{area}SunProtect"
    return result


def devices(value: str) -> list[dict[str, Any]]:
    both = {"typeUp": value, "typeDown": value}
    return [shutter("A", **both, **SUN), shutter("B", **both, **AWNING)]


def run(value: str, area: str, *events: Any, **more: Any) -> Day:
    more.setdefault("states", {"dev.A": 100, "dev.B": 0})
    more.setdefault("begin", "2:00")
    more.setdefault("end", "1 23:00")
    return day(devices(value), *events, config=config(area, **more.pop("config", {})), **more)


def test_values() -> None:
    settings = config("area1")
    assert not has_times(settings, "area1") and not has_times(settings, "area1-auto")
    assert all(has_times(settings, value) for value in ("living", "off", "manual-only", "sunset", "lightsensor"))


@pytest.mark.parametrize("area", AREAS)
@pytest.mark.parametrize("suffix", ["", "-auto"])
def test_same_as_off(area: str, suffix: str) -> None:
    """No drives of the schedule in two days, the sun protection starts and ends the same."""
    result = run(area + suffix, area)
    assert result.drives == run("off", area).drives
    assert result.drives
    assert {entry[3] for entry in result.drives} <= SUN_REASONS
    assert result.world.reasons == run("off", area).world.reasons
    token = area.capitalize()
    for name in ("upTime", "downTime"):
        assert result.result["states"][f"info.{name}{token}"][0] in (None, "")


@pytest.mark.parametrize("area", AREAS)
def test_buttons(area: str) -> None:
    token = area.capitalize()
    result = run(
        area,
        area,
        ("3:00", press(f"close{token}")),
        ("4:00", press(f"open{token}")),
        ("5:00", press(f"sunProtect{token}")),
        end="6:00",
        states={"dev.A": 100, "dev.B": 50},
    )
    moved = {(entry[0], entry[1]) for entry in result.drives}
    assert {entry[1] for entry in moved if entry[0] == "A"} == {"03:00", "04:00", "05:00"}
    assert {"03:00", "04:00"} <= {entry[1] for entry in moved if entry[0] == "B"}


@pytest.mark.parametrize("area", AREAS)
@pytest.mark.parametrize(
    "events",
    [
        [("5:00", put("control.pause", True)), ("12:00", put("control.pause", False))],
        [("3:00", move("A", 60))],
        [("5:00", restart(down=3 * 3600))],
        [("20:00", restart(down=13 * 3600))],
    ],
    ids=["pause", "manual", "restart", "restart over night"],
)
def test_nothing_is_made_up(area: str, events: list[Any]) -> None:
    more = {"config": {"catchUp": True, "pauseCatchUp": True}, "begin": "2:00"}
    rows = {value: run(value, area, *events, **dict(more)) for value in (area, "off")}
    assert rows[area].drives == rows["off"].drives
    assert not [entry for entry in rows[area].drives if entry[3] not in SUN_REASONS]


@pytest.mark.parametrize("area", AREAS)
def test_closing_of_another_kind(area: str) -> None:
    """Without a time only for the opening: the closing at sunset stays."""
    row = shutter(typeUp=area, typeDown="sunset")
    result = day(row, begin="2:00", end="1 23:00", config=config(area))
    off = day(shutter(typeUp="off", typeDown="sunset"), begin="2:00", end="1 23:00", config=config(area))
    assert result.drives == off.drives
    assert [entry[2] for entry in result.drives] == ["schedule"]


@pytest.mark.parametrize("without", ["area1", "sleep"])
def test_delays_of_the_other_areas(without: str) -> None:
    """Areas that drive at the same time wait for each other, the area without times is not one of them."""
    own = [
        {**DEFAULT_AREA, "id": f"area{n}", "name": f"Room {n}", "automatic": "Time", "W_shutterUpMax": "07:00"}
        for n in (1, 2)
    ]
    if without == "area1":
        own[0]["automatic"] = "SunProtect"
    settings: dict[str, Any] = {"areas": own, "driveDelayUpLiving": 30}
    if without == "sleep":
        settings["sleepAutomatic"] = "sleepSunProtect"
    expand_areas(settings)

    def rows(value: str) -> list[dict[str, Any]]:
        names = ["living", without, "children", "area2"]
        kinds = [value if name == without else name for name in names]
        return [shutter(f"{n}", typeUp=kind, typeDown="off") for n, kind in enumerate(kinds)]

    result = day(rows(without), end="8:00", config=settings, states={f"dev.{n}": 0 for n in range(4)})
    off = day(rows("off"), end="8:00", config=settings, states={f"dev.{n}": 0 for n in range(4)})
    assert result.world.reasons == off.world.reasons
    times = [ms for ms, *_ in result.world.reasons]
    assert len(times) == 3 and len(set(times)) == 3


@pytest.mark.parametrize(
    ("up", "down", "expected"),
    [
        ("lightsensor", "elevation", ("area1", "area1")),
        ("off", "manual-only", ("area1", "")),
        ("living-auto", "lightsensor", ("living", "area1")),
        ("area12", "sleep", ("area12", "sleep")),
    ],
)
def test_area_of(up: str, down: str, expected: tuple[str, str]) -> None:
    row = {"typeUp": up, "typeDown": down, "area": "area1"}
    assert (area_of(row, "typeUp"), area_of(row, "typeDown")) == expected
    assert area_of({"typeUp": "off"}, "typeUp") == ""


@pytest.mark.parametrize("area", AREAS)
def test_assigned_device(area: str) -> None:
    """A device that does not follow the times of its area: the buttons of the area drive it, nothing else changes."""
    token = area.capitalize()

    def simulate(assigned: str, *events: Any, end: str) -> list[Any]:
        rows = [
            shutter("A", typeUp="lightsensor", typeDown="elevation", elevation="20", area=assigned),
            shutter("B", typeUp="off", typeDown="manual-only", area=assigned),
        ]
        states = {"dev.A": 100, "dev.B": 50}
        settings = {"driveDelayUpLiving": 2}
        if area == "area1":
            settings["areas"] = [{**DEFAULT_AREA, "id": "area1", "name": "Terrace"}]
            expand_areas(settings)
        return day(rows, *events, config=settings, states=states, begin="2:00", end=end).drives

    assert simulate(area, end="1 23:00") == simulate("", end="1 23:00")
    buttons = (("3:00", press(f"close{token}")), ("4:00", press(f"open{token}")))
    assert not simulate("", *buttons, end="5:00")
    drives = {(entry[0], entry[1]) for entry in simulate(area, *buttons, end="5:00")}
    assert drives == {("A", "03:00"), ("A", "04:00"), ("B", "04:00")}
